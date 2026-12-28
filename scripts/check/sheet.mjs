// Run inside the check container: one contact sheet per plugin, devices down, views across, each render scaled to 420 px wide.
import puppeteer from '/var/www/html/node_modules/puppeteer/lib/puppeteer/puppeteer.js';
import fs from 'node:fs';
const out = '/tmp/lpcheck/out', devices = ['og_png', 'og_plus', 'v2', 'v2_default', 'frame'], sizes = ['full', 'half_horizontal', 'half_vertical', 'quadrant'];
const plugins = [...new Set(fs.readdirSync(out).filter((f) => f.endsWith('.png') && f.includes('__')).map((f) => f.split('__')[0]))];
const browser = await puppeteer.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox', '--disable-dev-shm-usage'] });
const page = await browser.newPage();
await page.setViewport({ width: 1760, height: 1300 });
for (const p of plugins) {
  const cells = devices.filter((d) => fs.existsSync(`${out}/${p}__${d}__full.png`)).map((d) => `<tr><th>${d}</th>${sizes.map((s) => `<td><img src="file://${out}/${p}__${d}__${s}.png"></td>`).join('')}</tr>`).join('');
  fs.writeFileSync(`${out}/sheet.html`, `<style>body{margin:4px;font:12px sans-serif}img{width:420px;border:1px solid #888;display:block}th{writing-mode:vertical-rl}td{padding:2px}</style><table><tr><th></th>${sizes.map((s) => `<th style="writing-mode:horizontal-tb">${s}</th>`).join('')}</tr>${cells}</table>`);
  await page.goto(`file://${out}/sheet.html`, { waitUntil: 'load' });
  await page.screenshot({ path: `${out}/sheet_${p}.png`, fullPage: true });
}
await browser.close();
