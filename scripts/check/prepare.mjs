// Run inside the check container: puts each bundled plugin's polled data through its transform.js, as LaraPaper does after a
// poll. A sample's settings may fix the time ("now"), and tests/fake_fetch.mjs answers a transform's own requests.
import fs from 'node:fs';

for (const name of fs.readdirSync('/tmp/lpcheck/bundle')) {
  const dir = `/tmp/lpcheck/bundle/${name}`;
  if (!fs.existsSync(`${dir}/transform.js`)) continue;
  const settings = JSON.parse(fs.readFileSync(`${dir}/config.json`, 'utf8'));
  const input = { ...JSON.parse(fs.readFileSync(`${dir}/data.json`, 'utf8')),
    trmnl: { user: { time_zone_iana: 'America/New_York' }, plugin_settings: { custom_fields_values: settings } } };
  if (fs.existsSync(`${dir}/fake_fetch.mjs`)) globalThis.fetch = (await import(`${dir}/fake_fetch.mjs`)).fetch;
  const run = new Function(`${fs.readFileSync(`${dir}/transform.js`, 'utf8')}\nreturn run;`)();
  const now = settings.now ? new Date(settings.now) : undefined;
  fs.writeFileSync(`${dir}/data.json`, JSON.stringify(await run(input, now)));
}
