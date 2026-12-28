"""Checks on the plugins' settings and layouts:  python3 -m unittest discover -s tests -v"""

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ("calendar", "crowdstrike", "tessie", "text")
LAYOUTS = ("full", "half_horizontal", "half_vertical", "quadrant", "shared")


def settings(name):
    return (ROOT / name / "src" / "settings.yml").read_text(encoding="utf-8")


class PluginsTest(unittest.TestCase):
    def test_every_plugin_has_every_layout_and_no_plugin_id(self):
        for name in PLUGINS:
            for layout in LAYOUTS:
                self.assertTrue((ROOT / name / "src" / f"{layout}.liquid").is_file(), f"{name}/{layout}")
            self.assertNotRegex(settings(name), r"(?m)^id:")  # an id would tie the import to someone's own plugin
            self.assertTrue((ROOT / "previews" / f"{name}.png").is_file(), name)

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

    def test_text_is_markdown_from_its_settings(self):
        shared = (ROOT / "text" / "src" / "shared.liquid").read_text(encoding="utf-8")
        self.assertIn("trmnl.plugin_settings.custom_fields_values", shared)
        self.assertIn("{{ tx_source | markdown_to_html }}", shared)


if __name__ == "__main__":
    unittest.main()
