"""Which newly drawn previews replace the committed ones (scripts/check/update_previews.py)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "check"))
import update_previews  # noqa: E402

KEPT = "kept, the plugin has not changed"


class PreviewsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "plugins"
        self.new, self.pictures, self.time = self.root.parent / "new", self.root / "previews", 1_700_000_000
        for name in ("tessie", "weather"):
            self.write(self.root / name / "src" / "full.liquid", "one")
            self.write(self.root / name / "tests" / "data.json", "{}")
        self.write(self.root / "scripts" / "check" / "previews.mjs", "draw")
        (self.root / "weather-webhook" / "src").mkdir(parents=True)
        (self.root / "weather-webhook" / "src" / "full.liquid").symlink_to("../../weather/src/full.liquid")
        for name in ("tessie", "weather", "weather-webhook"):
            self.write(self.pictures / f"{name}.webp", "old")
            self.write(self.new / f"{name}.webp", "new")
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.commit()

    def write(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.time += 60
        git = ["git", "-C", str(self.root), "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "test"], check=True,
                       env={**os.environ, "GIT_COMMITTER_DATE": f"{self.time} +0000", "GIT_AUTHOR_DATE": f"{self.time} +0000"})

    def update(self, *names, **options):
        return update_previews.update(self.new, self.pictures, names, root=self.root, **options)

    def test_a_different_picture_of_an_unchanged_plugin_is_kept(self):
        self.assertEqual({"tessie": KEPT, "weather": KEPT, "weather-webhook": KEPT}, self.update())
        self.assertEqual("old", (self.pictures / "tessie.webp").read_text())

    def test_a_changed_plugin_gets_its_new_picture_once(self):
        self.write(self.root / "tessie" / "src" / "full.liquid", "two")
        self.assertEqual("updated", self.update()["tessie"])  # before the commit
        self.write(self.pictures / "tessie.webp", "old")
        self.commit()
        self.write(self.root / "tessie" / "src" / "full.liquid", "three")
        self.commit()
        self.assertEqual({"tessie": "updated", "weather": KEPT, "weather-webhook": KEPT}, self.update())  # and after it
        self.commit()
        self.write(self.new / "tessie.webp", "another car")
        self.assertEqual(KEPT, self.update()["tessie"])

    def test_the_webhook_plugin_follows_the_layouts_it_links_to(self):
        self.write(self.root / "weather" / "src" / "full.liquid", "two")
        self.assertEqual({"tessie": KEPT, "weather": "updated", "weather-webhook": "updated"}, self.update())

    def test_the_same_picture_is_left_alone_and_all_replaces_the_others(self):
        self.write(self.new / "weather.webp", "old")
        self.assertEqual({"tessie": "updated", "weather": "same", "weather-webhook": "updated"}, self.update(everything=True))

    def test_a_sample_belongs_to_its_plugin_and_a_new_picture_is_added_by_name(self):
        self.write(self.new / "weather-metric.webp", "new")
        self.assertNotIn("weather-metric", self.update())
        self.assertEqual("updated", self.update("weather-metric")["weather-metric"])
        self.commit()
        self.write(self.new / "weather-metric.webp", "newer")
        self.assertEqual(KEPT, self.update()["weather-metric"])


if __name__ == "__main__":
    unittest.main()
