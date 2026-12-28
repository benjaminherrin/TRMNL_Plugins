// Run inside the check container: one preview per plugin, every screen in landscape and portrait, drawn to one scale by the
// screens' physical size (62 CSS px an inch at twice the pixels: the OG at its own 800 by 480). WebP at quality 100 is lossless, a
// third of a PNG's size.
import puppeteer from '/var/www/html/node_modules/puppeteer/lib/puppeteer/puppeteer.js';
import fs from 'node:fs';

const out = '/tmp/lpcheck/out', INCH = 62;
const SCREENS = { og_png: ['TRMNL OG', 7.5, 800, 480], v2: ['TRMNL X', 10.3, 1872, 1404], frame: ['TRMNL Frame', 31.5, 2560, 1440] };
const TITLES = { calendar: 'Calendar', 'calendar-fill': 'Calendar, "Show days" on Fill screen', 'calendar-two-days': 'Calendar, "Show days" on 2 days', 'calendar-family': 'Calendar: Family and school',
  'calendar-work': 'Calendar: Work', 'calendar-split': 'Calendar, "Split start and end times" on', 'calendar-past': 'Calendar, "Show past events" on Last 24h',
  'calendar-details': 'Calendar, "Show details" on All lines', 'calendar-details-one': 'Calendar, "Show details" on 1 line',
  'calendar-details-two': 'Calendar, "Show details" on 2 lines',
  weather: 'Weather', 'weather-metric': 'Weather, outside the United States', 'weather-webhook': 'Weather (WeatherKit)', text: 'Text', crowdstrike: 'CrowdStrike',
  tessie: 'Tessie Car Status', 'tessie-battery': 'Tessie: Battery focus', 'tessie-list': 'Tessie: Status list', 'tessie-trip': 'Tessie: Trip and location' };
const plugins = [...new Set(fs.readdirSync(out).filter((f) => f.endsWith('__og_png__full.png')).map((f) => f.split('__')[0]))];
const figure = (plugin, screen, turned) => {
  const [name, inches, w, h] = SCREENS[screen], k = inches / Math.hypot(w, h) * INCH;
  const [a, b] = turned ? [h, w] : [w, h], file = `${plugin}__${screen}${turned ? '_portrait__full_portrait' : '__full'}.png`;
  return `<figure><img style="width:${Math.round(a * k)}px;height:${Math.round(b * k)}px" src="file://${out}/${file}"><figcaption><b>${name}</b>, ${turned ? 'portrait' : 'landscape'}<br>${inches}", ${a} × ${b}</figcaption></figure>`;
};
const browser = await puppeteer.launch({ executablePath: '/usr/bin/chromium', args: ['--no-sandbox', '--disable-dev-shm-usage', '--allow-file-access-from-files'] });
const page = await browser.newPage();
await page.setViewport({ width: 2750, height: 1850, deviceScaleFactor: 2 });
fs.mkdirSync(`${out}/previews`, { recursive: true });
for (const plugin of plugins) {
  const small = [false, true].flatMap((turned) => ['og_png', 'v2'].map((s) => figure(plugin, s, turned))).join('');
  fs.writeFileSync(`${out}/preview.html`, `<!DOCTYPE html><meta charset="utf-8"><style>body{margin:24px;font:19px/1.35 "Inter Variable",Inter,Helvetica,Arial,sans-serif;background:#d8d8d8}h1{margin:0 0 14px;font-size:34px}h1 small{font-size:19px;font-weight:400;margin-left:14px}.r{display:flex;gap:26px;align-items:flex-start}figure{margin:0;flex:none}img{display:block;border:1px solid #555;background:#fff}figcaption{margin-top:6px}.s{margin-top:26px}</style><h1>${TITLES[plugin] ?? plugin}<small>All screens drawn to one scale, by physical size</small></h1><div class="r"><div>${figure(plugin, 'frame', false)}<div class="r s">${small}</div></div>${figure(plugin, 'frame', true)}</div>`);
  await page.goto(`file://${out}/preview.html`, { waitUntil: 'load' });
  await page.screenshot({ path: `${out}/previews/${plugin}.webp`, type: 'webp', quality: 100, fullPage: true });
}
fs.unlinkSync(`${out}/preview.html`);
await browser.close();
