"""Runs a plugin's transform.js with Node, as LaraPaper does (run(input)), for the tests."""

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
# "now" fixes the time. "falcon" makes tests/fake_fetch.mjs answer the transform's own requests, only the first few of them if
# it is a number; "asked" is what the transform sent.
RUNNER = """
const { folder, input, now, falcon } = JSON.parse(process.argv[1]), asked = [];
if (falcon !== undefined) {
  const { fetch: answer } = await import(`${folder}/tests/fake_fetch.mjs`);
  globalThis.fetch = (url, init) => {
    asked.push({ url, method: init.method ?? 'GET', token: init.headers.Authorization, body: init.body });
    if (falcon === null || asked.length <= falcon) return answer(url, init);
    return new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason)));
  };
}
const code = (await import('node:fs')).readFileSync(`${folder}/src/transform.js`, 'utf8');
const waiting = setTimeout(() => {}, 10000);
const output = await new Function(`${code}\\nreturn run;`)()(input, now ? new Date(now) : undefined);
clearTimeout(waiting);
console.log(JSON.stringify({ output, asked }));
"""


def run(plugin, values, data, now=None, **options):
    """What the plugin's transform makes of polled data, with the plugin's settings (values), and what it asked for."""
    trmnl = {"user": {"time_zone_iana": "America/New_York"}, "plugin_settings": {"custom_fields_values": values}}
    given = {"folder": str(ROOT / plugin), "input": {**data, "trmnl": trmnl}, "now": now, **options}
    result = subprocess.run([NODE, "--input-type=module", "-e", RUNNER, json.dumps(given)], check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def sample(plugin, name="default"):
    """A sample's settings and polled data (its own, or the default sample's)."""
    samples = ROOT / plugin / "tests" / "samples"
    data = samples / name / "data.json"
    return (json.loads((samples / name / "settings.json").read_text(encoding="utf-8")),
            json.loads((data if data.is_file() else samples / "default" / "data.json").read_text(encoding="utf-8")))
