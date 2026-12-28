// Run inside the local check container (check_layouts.sh): open each LaraPaper render in the container's Chromium and
// measure it. A render fails on leaked template text, text cut off by the view or by a box that hides overflow (an
// ellipsis is allowed), or less than 4 px under the lowest text.
import puppeteer from '/var/www/html/node_modules/puppeteer/lib/puppeteer/puppeteer.js';
import fs from 'node:fs';

const out = '/tmp/lpcheck/out';
const index = JSON.parse(fs.readFileSync(`${out}/index.json`, 'utf8'));
const browser = await puppeteer.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox', '--disable-dev-shm-usage'] });
const page = await browser.newPage();
const results = [];

function measure() {
  const view = document.querySelector('.view');
  if (!view) return { error: 'no .view element' };
  const scale = view.getBoundingClientRect().width / view.offsetWidth || 1;
  const vb = view.getBoundingClientRect();
  const bar = view.querySelector('.title_bar');
  const floor = bar && bar.offsetHeight ? bar.getBoundingClientRect().top : vb.bottom;
  const leaked = /\{\{|\{%|Liquid (error|syntax)/.test(document.body.innerText);
  const texts = [];
  const walker = document.createTreeWalker(view, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const el = node.parentElement;
    if (!node.textContent.trim() || !el || el.closest('.title_bar, svg')) continue;
    const style = getComputedStyle(el);
    if (style.visibility === 'hidden' || style.display === 'none' || el.offsetParent === null) continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    for (const r of range.getClientRects()) if (r.width > 0 && r.height > 0) texts.push({ r, el, t: node.textContent.trim().slice(0, 30) });
  }
  const cut = [];
  for (const { r, el, t } of texts) {
    // The nearest box that hides overflow; text past it shows only up to its edge, which an ellipsis marks.
    let ellipsis = false, clip = null;
    for (let a = el; a && a !== view; a = a.parentElement) {
      const style = getComputedStyle(a);
      if (style.textOverflow === 'ellipsis' || style.webkitLineClamp !== 'none') ellipsis = true;
      if (style.overflowX !== 'visible' || style.overflowY !== 'visible') { clip = a.getBoundingClientRect(); break; }
    }
    const box = clip ?? vb, where = clip ? 'cut' : 'outside the view';
    const past = r.bottom > Math.min(box.bottom, vb.bottom) + 2 || r.right > Math.min(box.right, vb.right) + 2 || r.left < vb.left - 2 || r.top < vb.top - 2;
    const sideOnly = r.bottom <= Math.min(box.bottom, vb.bottom) + 2 && clip && clip.right <= vb.right + 2;
    if (past && !(ellipsis && sideOnly)) cut.push(`${where}: ${t}`);
  }
  const above = texts.map((x) => x.r).filter((r) => r.bottom <= floor + 2).sort((a, b) => a.top - b.top);
  let rows = 0, band = -Infinity;
  for (const r of above) {
    if (r.top >= band - 2) { rows += 1; band = r.bottom; } else band = Math.max(band, r.bottom);
  }
  const low = Math.max(vb.top, ...above.map((r) => r.bottom));
  const spare = Math.round((floor - low) / scale);
  return { spare, rows, need: 4, leaked, cut: cut.slice(0, 3), cuts: cut.length };
}

for (const item of index) {
  if (!item.ok) { results.push({ key: item.key, error: item.error }); continue; }
  await page.setViewport({ width: parseInt(item.vars['--screen-w']), height: parseInt(item.vars['--screen-h']) });
  await page.goto(`file://${out}/${item.key}.html`, { waitUntil: 'networkidle0', timeout: 60000 });
  await new Promise((resolve) => setTimeout(resolve, 300));
  // The Frame's split views (and the full view of a plugin without a Frame design) draw the full layout in an iframe
  // (shared.liquid, lp_frame_split): measure inside it.
  const split = await page.$('.lp-fs iframe');
  const frame = split ? await split.contentFrame() : page.mainFrame();
  results.push({ key: item.key, ...(split ? { iframe: true } : {}), ...(await frame.evaluate(measure)) });
}
await browser.close();

// What must fit: every plugin's full view, every view on the Frame (each shows the full layout), and the half and quadrant
// views of these plugins; the rest is only reported.
const ALL_VIEWS = ['calendar', 'tessie', 'weather', 'weather-webhook'];
const inScope = (r) => r.key.endsWith('__full') || r.key.includes('__frame__') || ALL_VIEWS.includes(r.key.split('__')[0]);
const failed = (r) => inScope(r) && (r.error || r.leaked || r.cuts || r.spare < r.need);
fs.writeFileSync(`${out}/measure.json`, JSON.stringify(results, null, 1));
for (const r of results.filter((x) => failed(x) || (!inScope(x) && (x.leaked || x.cuts)))) {
  const why = r.error ? r.error : [r.leaked && 'template text shows', r.cuts && `${r.cuts} cut: ${r.cut.join('; ')}`,
    r.spare < r.need && `${r.spare} px under the last row, ${r.need} needed`].filter(Boolean).join(' · ');
  console.log(`${failed(r) ? 'FAIL' : 'note (out of scope)'} ${r.key}: ${why}`);
}
console.log(`${results.length} renders measured, ${results.filter(failed).length} failed`);
process.exitCode = results.some(failed) ? 1 : 0;
