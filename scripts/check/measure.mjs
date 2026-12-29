// Run inside the check container: opens each render in the container's Chromium, as many at a time as JOBS says, and measures it. A render fails on leaked template
// text, on text cut off by the view or by a box that hides overflow (an ellipsis is allowed), with too little room under it, or
// on a picture fetched but not shown.
import puppeteer from '/var/www/html/node_modules/puppeteer/lib/puppeteer/puppeteer.js';
import fs from 'node:fs';

const out = '/tmp/lpcheck/out', NEED = 4; // px under the lowest text
// Each run of render.php lists what it rendered.
const index = fs.readdirSync(out).filter((file) => /^index\d+\.json$/.test(file))
  .flatMap((file) => JSON.parse(fs.readFileSync(`${out}/${file}`, 'utf8'))).sort((a, b) => (a.key < b.key ? -1 : 1));
const results = [], waiting = [...index.keys()];

function measure() {
  const view = document.querySelector('.view');
  if (!view) return { error: 'no .view element' };
  const scale = view.getBoundingClientRect().width / view.offsetWidth || 1;
  const vb = view.getBoundingClientRect();
  const screen = view.closest('.screen').getBoundingClientRect();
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
  const cut = [], bottoms = [];
  for (const { r, el, t } of texts) {
    // The nearest box that hides overflow; text past it shows only up to its edge, which an ellipsis marks.
    let ellipsis = false, clip = null, dropped = false, edge = vb;  // dropped: past the last line of a box that shows only so many
    for (let a = el; a && a !== view; a = a.parentElement) {
      const style = getComputedStyle(a);
      if (style.textOverflow === 'ellipsis' || style.webkitLineClamp !== 'none') ellipsis = true;
      if (style.overflowX !== 'visible' || style.overflowY !== 'visible') {
        clip = a.getBoundingClientRect();
        dropped = style.webkitLineClamp !== 'none' && r.top + r.height / 2 > clip.bottom;
        // A full view's box with a negative margin is taken past the screen's padding on purpose (Weather's radar on the OG).
        if (view.classList.contains('view--full') && /-/.test(style.margin)) edge = screen;
        break;
      }
    }
    if (dropped) continue;
    bottoms.push(r.bottom);
    const box = clip ?? vb, where = clip ? 'cut' : 'outside the view';
    const past = r.bottom > Math.min(box.bottom, edge.bottom) + 2 || r.right > Math.min(box.right, edge.right) + 2 || r.left < edge.left - 2
      || r.top + r.height / 10 < edge.top - 2; // a font's line is empty above its letters
    const sideOnly = r.bottom <= Math.min(box.bottom, edge.bottom) + 2 && clip && clip.right <= edge.right + 2;
    if (past && !(ellipsis && sideOnly)) cut.push(`${where}: ${t}`);
  }
  const low = Math.max(vb.top, ...bottoms.filter((bottom) => bottom <= floor + 2));
  // Browsers also fetch hidden pictures: a smaller screen's page must leave out what only the Frame shows.
  const unseen = document.querySelector('.screen--frame') ? 0 : [...document.images].filter((img) => img.currentSrc && !img.offsetWidth).length;
  return { spare: Math.round((floor - low) / scale), unseen, leaked, cut: cut.slice(0, 3), cuts: cut.length };
}

async function measureOne(page, item) {
  if (!item.ok) return { key: item.key, error: item.error };
  await page.setViewport({ width: parseInt(item.vars['--screen-w']), height: parseInt(item.vars['--screen-h']) });
  await page.goto(`file://${out}/${item.key}.html`, { waitUntil: 'networkidle0', timeout: 60000 });
  await new Promise((resolve) => setTimeout(resolve, 300));
  // The Frame's split views (and the full view of a plugin without a Frame design) draw the full layout in an iframe
  // (shared.liquid, lp_frame_split): measure inside it.
  const split = await page.$('.lp-fs iframe');
  const frame = split ? await split.contentFrame() : page.mainFrame();
  return { key: item.key, ...(split ? { iframe: true } : {}), ...(await frame.evaluate(measure)) };
}

// A browser for each: one browser's pages in the background are slowed down.
await Promise.all(Array.from({ length: +process.env.JOBS || 1 }, async () => {
  const browser = await puppeteer.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox', '--disable-dev-shm-usage'] });
  const page = await browser.newPage();
  while (waiting.length) { const at = waiting.shift(); results[at] = await measureOne(page, index[at]); }
  await browser.close();
}));

// What must fit: every plugin's full view, every view on the Frame (each shows the full layout), and the half and quadrant
// views of these plugins; the rest is only reported.
const ALL_VIEWS = ['calendar', 'tessie', 'weather', 'weather-webhook'];
const inScope = (r) => r.key.endsWith('__full') || r.key.includes('__frame__') || ALL_VIEWS.includes(r.key.split('__')[0]);
const failed = (r) => inScope(r) && (r.error || r.leaked || r.unseen || r.cuts || r.spare < NEED);
fs.writeFileSync(`${out}/measure.json`, JSON.stringify(results, null, 1));
for (const r of results.filter((x) => failed(x) || (!inScope(x) && (x.leaked || x.cuts)))) {
  const why = r.error ? r.error : [r.leaked && 'template text shows', r.unseen && `${r.unseen} pictures fetched but not shown`, r.cuts && `${r.cuts} cut: ${r.cut.join('; ')}`,
    r.spare < NEED && `${r.spare} px under the last row, ${NEED} needed`].filter(Boolean).join(' · ');
  console.log(`${failed(r) ? 'FAIL' : 'note (out of scope)'} ${r.key}: ${why}`);
}
console.log(`${results.length} renders measured, ${results.filter(failed).length} failed`);
process.exitCode = results.some(failed) ? 1 : 0;
