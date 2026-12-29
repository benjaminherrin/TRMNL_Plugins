"""Checks on the plugins' settings and layouts:  python3 -m unittest discover -s tests -v"""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ("calendar", "crowdstrike", "tessie", "text", "weather", "weather-webhook")
LAYOUTS = ("full", "half_horizontal", "half_vertical", "quadrant", "shared")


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
            self.assertTrue((ROOT / "previews" / f"{name}.webp").is_file(), name)
        self.assertEqual(len(PLUGINS), len(ids))

    def test_every_setting_is_used_and_every_setting_used_exists(self):
        for name in PLUGINS:
            fields = {key for key, kind in re.findall(r"(?m)^- keyname: (\w+)\n(?:  name: .*\n)?  field_type: (\w+)$", settings(name)) if kind != "author_bio"}
            self.assertEqual(settings(name).count("- keyname:"), len(fields) + 1, name)
            code = settings(name).split("custom_fields:", 1)[0] + "".join(
                file.read_text(encoding="utf-8") for file in (ROOT / name / "src").iterdir() if file.name != "settings.yml")
            if name == "weather":  # its layouts also serve weather-webhook, which has a Place and a Temperature setting
                code = re.sub(r"custom_fields_values\.(place|temperature) ", "", code)
            used = set(re.findall(r"(?:custom_fields_values|values|fields|tx_fields)\.(\w+)", code))
            self.assertLessEqual(used, fields, name)
            for field in fields:
                self.assertRegex(code, rf"\b{field}\b", name)

    def test_the_parts_every_plugin_carries_are_the_same(self):
        # A recipe is a zip of its own, so what they share is copied into each shared.liquid.
        shared = {name: (ROOT / name / "src" / "shared.liquid").read_text(encoding="utf-8") for name in PLUGINS}
        for start, end, plugins in (("{%- comment -%}\nThe X under LaraPaper", "</script>\n", PLUGINS),
                                    ("{%- comment -%}\nA 1-bit screen's pixel font", "{%- endcapture -%}\n", ("calendar", "crowdstrike", "tessie")),
                                    ("{%- comment -%}\nThe Frame's split views", "{%- endcapture -%}\n", PLUGINS)):
            self.assertEqual(1, len({shared[name].split(start, 1)[1].split(end, 1)[0] for name in plugins}), start)

    def test_calendar_polls_the_links_in_its_settings(self):
        self.assertIn("polling_url: '{{ ics_urls | replace: \"webcal://\", \"https://\"", settings("calendar"))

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
        urls = [re.sub(r"{%.*?%}", "", line).strip() for line in polling.splitlines() if line.strip()]
        self.assertEqual(urls, ["https://api.tessie.com/{{ vin | strip | upcase }}/state",
                                "https://api.tessie.com/{{ vin | strip | upcase }}/drives?limit=1&distance_format=mi",
                                "https://api.tessie.com/battery_health?only_active=true",
                                "https://api.tessie.com/{{ vin | strip | upcase }}/location"])
        location = polling.strip().splitlines()[-1]  # every layout has a view that shows it
        self.assertTrue("show_location" in location and "layout_style" not in location, location)
        for live in ("use_cache=false", "wake", "command"):  # a refresh never wakes the car or tells it anything
            self.assertNotIn(live, " ".join(urls))
        self.assertIn("polling_headers: authorization=bearer {{ tessie_token | strip | url_encode }}", text)
        self.assertIn("field_type: password", text.split("keyname: tessie_token", 1)[1].split("keyname:", 1)[0])
        state = json.loads((ROOT / "tessie" / "tests" / "fixtures" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["vin"], "5YJ3E1EA1KF000000")  # made up

    def test_crowdstrike_polls_falcons_sign_in_with_the_api_client(self):
        text = settings("crowdstrike")
        for line in ("strategy: polling", "polling_verb: post", "polling_headers: 'Content-Type=application/x-www-form-urlencoded'",
                     "polling_body: 'client_id={{ client_id | strip | url_encode }}&client_secret={{ client_secret | strip | url_encode }}'"):
            self.assertIn(f"\n{line}\n", text)
        self.assertNotIn("client_", text.split("polling_url:", 1)[1].split("\n", 1)[0])  # addresses are logged, bodies are not
        self.assertIn("field_type: password", text.split("keyname: client_secret", 1)[1].split("keyname:", 1)[0])

    def test_text_is_markdown_from_its_settings(self):
        shared = (ROOT / "text" / "src" / "shared.liquid").read_text(encoding="utf-8")
        self.assertIn("trmnl.plugin_settings.custom_fields_values", shared)
        self.assertIn("{{ tx_source | markdown_to_html }}", shared)


if __name__ == "__main__":
    unittest.main()
