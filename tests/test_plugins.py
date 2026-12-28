"""Checks on the plugins' settings and layouts:  python3 -m unittest discover -s tests -v"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ("calendar", "crowdstrike", "tessie", "text", "weather", "weather-webhook")
LAYOUTS = ("full", "half_horizontal", "half_vertical", "quadrant", "shared")
NODE = shutil.which("node")
# Runs CrowdStrike's transform.js on a polled answer, with tests/fake_fetch.mjs (or one that never answers) as Falcon.
CROWDSTRIKE_RUNNER = """
const folder = process.argv[1], { polled, silent, secret } = JSON.parse(process.argv[2]);
const asked = [], answer = (await import(`${folder}/tests/fake_fetch.mjs`)).fetch;
globalThis.fetch = (url, init) => {
  asked.push(`${init.headers.Authorization || init.method + ' ' + new URL(url).pathname} ${new URL(url).host}`);
  if (!silent || asked.length < 4) return answer(url, init);
  return new Promise((_, reject) => init.signal.addEventListener('abort', () => reject(init.signal.reason)));
};
const code = (await import('node:fs')).readFileSync(`${folder}/src/transform.js`, 'utf8');
const run = new Function(`${code}\\nreturn run;`)();
const custom_fields_values = { client_id: 'made-up', client_secret: secret, cloud: 'us-2' };
const waiting = setTimeout(() => {}, 10000);
const output = await run({ ...polled, trmnl: { plugin_settings: { custom_fields_values } } });
clearTimeout(waiting);
console.log(JSON.stringify({ output, asked }));
"""


def settings(name):
    return (ROOT / name / "src" / "settings.yml").read_text(encoding="utf-8")


class PluginsTest(unittest.TestCase):
    def test_every_plugin_has_every_layout_and_its_own_fixed_id(self):
        ids = set()
        for name in PLUGINS:
            for layout in LAYOUTS:
                self.assertTrue((ROOT / name / "src" / f"{layout}.liquid").is_file(), f"{name}/{layout}")
            self.assertRegex(settings(name), r"(?m)^id: [0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
            ids.add(settings(name).split("\nid: ", 1)[1].split("\n", 1)[0])
            self.assertTrue((ROOT / "previews" / f"{name}.png").is_file(), name)
        self.assertEqual(len(PLUGINS), len(ids))

    def test_readme_names_each_plugins_data_strategy(self):
        rows = (ROOT / "README.md").read_text(encoding="utf-8").splitlines()
        for name in PLUGINS:
            strategy = settings(name).split("\nstrategy: ", 1)[1].split("\n", 1)[0].capitalize()
            if (ROOT / name / "src" / "transform.js").is_file():
                strategy += ", with a transform"
            row = next(row for row in rows if row.lower().startswith(f"| [{name}]"))
            self.assertEqual(row.split(" | ")[2], strategy, name)

    def test_tessie_polls_cached_data_only_with_the_users_own_token(self):
        text = settings("tessie")
        self.assertIn("strategy: polling", text)
        polling = text.split("polling_url: ", 1)[1].split("\npolling_headers:", 1)[0]
        polling = json.loads(polling) if polling.startswith('"') else polling.removeprefix("|-\n")
        urls = [line.strip() for line in polling.splitlines() if line.strip()]
        self.assertEqual(urls, ["https://api.tessie.com/{{ vin | strip | upcase }}/state",
                                "https://api.tessie.com/{{ vin | strip | upcase }}/location",
                                "https://api.tessie.com/{{ vin | strip | upcase }}/drives?limit=1&distance_format=mi",
                                "https://api.tessie.com/battery_health?only_active=true"])
        for live in ("use_cache=false", "wake", "command"):  # a refresh never wakes the car or tells it anything
            self.assertNotIn(live, " ".join(urls))
        self.assertIn("polling_headers: authorization=bearer {{ tessie_token | strip | url_encode }}", text)
        self.assertIn("field_type: password", text.split("keyname: tessie_token", 1)[1].split("keyname:", 1)[0])
        state = json.loads((ROOT / "tessie" / "tests" / "fixtures" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["vin"], "5YJ3E1EA1KF000000")  # made up

    def test_crowdstrike_keeps_its_secret_in_a_password_field_and_only_reads(self):
        self.assertIn("field_type: password", settings("crowdstrike").split("keyname: client_secret", 1)[1].split("keyname:", 1)[0])
        code = (ROOT / "crowdstrike" / "src" / "transform.js").read_text(encoding="utf-8")
        for method in ("'PATCH'", "'PUT'", "'DELETE'"):
            self.assertNotIn(method, code)

    def test_crowdstrike_polls_falcons_sign_in_with_the_api_client(self):
        text = settings("crowdstrike")
        for line in ("strategy: polling", "polling_verb: post", "polling_headers: 'Content-Type=application/x-www-form-urlencoded'",
                     "polling_body: 'client_id={{ client_id | strip | url_encode }}&client_secret={{ client_secret | strip | url_encode }}'"):
            self.assertIn(f"\n{line}\n", text)
        self.assertNotIn("client_", text.split("polling_url:", 1)[1].split("\n", 1)[0])  # addresses are logged, bodies are not

    def crowdstrike(self, polled, silent=False, secret="made-up"):
        result = subprocess.run([NODE, "--input-type=module", "-e", CROWDSTRIKE_RUNNER, str(ROOT / "crowdstrike"),
                                 json.dumps({"polled": polled, "silent": silent, "secret": secret})], check=True, capture_output=True, text=True)
        return json.loads(result.stdout)

    @unittest.skipUnless(NODE, "Node.js is needed to run CrowdStrike's transform")
    def test_crowdstrike_reads_falcon_with_the_polled_token_and_never_keeps_it(self):
        found = self.crowdstrike({"access_token": "polled-token"})
        self.assertEqual({"Bearer polled-token api.us-2.crowdstrike.com"}, set(found["asked"]))
        self.assertEqual((3, 2, ""), tuple(found["output"][key] for key in ("hosts_total", "hosts_online", "api_errors")))
        # A column per host in Falcon and no other: none for a platform that only has a policy (the made-up Windows one).
        self.assertEqual(["notebook", "server", "studio"], [host["name"] for host in found["output"]["hosts"]])
        self.assertNotIn("polled-token", json.dumps(found["output"]))

    @unittest.skipUnless(NODE, "Node.js is needed to run CrowdStrike's transform")
    def test_crowdstrike_signs_in_itself_when_the_poll_brought_no_token(self):
        # What LaraPaper hands over when its Polling Verb was switched to GET, which Falcon's sign-in refuses.
        polled = {"error": "Failed to fetch data"}
        found = self.crowdstrike(polled)
        self.assertEqual("POST /oauth2/token api.us-2.crowdstrike.com", found["asked"][0])
        self.assertEqual({"Bearer own-token api.us-2.crowdstrike.com"}, set(found["asked"][1:]))
        self.assertEqual((3, ""), (found["output"]["hosts_total"], found["output"]["api_errors"]))
        self.assertNotIn("own-token", json.dumps(found["output"]))
        refused = self.crowdstrike(polled, secret="wrong")
        self.assertEqual((1, True, False), (len(refused["asked"]), refused["output"]["sign_in_failed"], refused["output"]["needs_setup"]))
        empty = self.crowdstrike(polled, secret="")
        self.assertEqual(([], True), (empty["asked"], empty["output"]["needs_setup"]))

    @unittest.skipUnless(NODE, "Node.js is needed to run CrowdStrike's transform")
    def test_crowdstrike_shows_the_hosts_when_falcon_is_too_slow_for_the_rest(self):
        found = self.crowdstrike({"access_token": "polled-token"}, silent=True)
        self.assertEqual((3, 4), (found["output"]["hosts_total"], len(found["asked"])))
        self.assertEqual("alerts, builds, prevention, scans, sensor update", found["output"]["api_errors"])

    def test_text_is_markdown_from_its_settings(self):
        shared = (ROOT / "text" / "src" / "shared.liquid").read_text(encoding="utf-8")
        self.assertIn("trmnl.plugin_settings.custom_fields_values", shared)
        self.assertIn("{{ tx_source | markdown_to_html }}", shared)


if __name__ == "__main__":
    unittest.main()
