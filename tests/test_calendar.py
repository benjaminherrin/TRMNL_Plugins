"""The Calendar's transform (calendar/src/transform.js) on made-up calendars, run with Node as LaraPaper runs it:
    python3 -m unittest discover -s tests -v
"""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "calendar"
NODE = shutil.which("node")

# Runs src/transform.js as LaraPaper does (run(input)), with a fixed "now" for the tests.
RUNNER = """
const { run } = require(process.argv[1]);
let text = '';
process.stdin.on('data', (chunk) => { text += chunk; });
process.stdin.on('end', () => {
  const { input, now } = JSON.parse(text);
  process.stdout.write(JSON.stringify(run(input, new Date(now))));
});
"""


def fixture(sample="default"):
    """A sample's data and settings as LaraPaper hands them to run(input)."""
    folder = PLUGIN / "tests" / "samples" / sample
    values = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    values.pop("now", None)
    data = json.loads((folder / "data.json").read_text(encoding="utf-8"))
    return {**data, "trmnl": {"user": {"time_zone_iana": "America/New_York"},
                              "plugin_settings": {"custom_fields_values": values}}}


@unittest.skipUnless(NODE, "Node.js is needed to run the Calendar's transform (LaraPaper runs it with Node)")
class CalendarTransformTest(unittest.TestCase):
    def transform(self, input_data, now="2026-12-22T11:20:00-05:00"):
        result = subprocess.run([NODE, "-e", RUNNER, str(PLUGIN / "src" / "transform.js")], check=True,
                                input=json.dumps({"input": input_data, "now": now}), capture_output=True, text=True)
        return json.loads(result.stdout)

    def test_merges_two_calendars_and_marks_past_now_next_and_spans(self):
        data = self.transform(fixture())
        self.assertEqual((data["title"], data["date"], data["short_date"], data["updated"]),
                         ("Home and Work", "Tuesday, December 22", "Tue Dec 22", "11:20"))
        self.assertEqual(data["heading"], "Tue, Dec 22")
        self.assertEqual([e["t"] for e in data["all_day"]], ["Library book due"])
        by_title = {e["t"]: e for e in data["events"]}
        self.assertNotIn("Lunch that was called off", by_title)  # STATUS:CANCELLED
        self.assertNotIn("Yesterday's thing that should not appear", by_title)
        self.assertEqual({t: e["st"] for t, e in by_title.items()}, {
            "Overnight on-call": "past", "Team stand-up, daily": "past", "Monthly all-hands": "now",
            "Review with the west coast": "now", "Planning (moved)": "next", "Late deploy": "later"})
        self.assertEqual([by_title[t]["r"] for t in ("Team stand-up, daily", "Monthly all-hands", "Overnight on-call",
                                                     "Late deploy")],
                         ["9:00–9:30 am", "11:00 am–12:00 pm", "until 6:00 am", "from 11:00 pm"])
        self.assertEqual((by_title["Overnight on-call"]["span"], by_title["Late deploy"]["span"]), ("until", "from"))
        self.assertEqual((by_title["Planning (moved)"]["c"], by_title["Late deploy"]["c"]), ("Home", "Work"))
        self.assertEqual(by_title["Team stand-up, daily"]["l"], "Room 4")
        # TRMNL's agenda pills, 24-hour by default, … for the side past midnight; the notes line.
        self.assertEqual([(e["ps"], e["pe"]) for e in data["events"]],
                         [("…", "06:00"), ("09:00", "09:30"), ("11:00", "12:00"), ("11:00", "12:00"), ("16:00", "16:30"),
                          ("23:00", "…")])
        self.assertEqual(by_title["Team stand-up, daily"]["n"], "Home · In person · Daily sync with the team · Room 4")
        self.assertEqual(by_title["Monthly all-hands"]["n"], "Work · Online · Quarter review and questions")  # its URL
        self.assertEqual(by_title["Review with the west coast"]["n"], "Work · Online · Microsoft Teams Meeting")  # Teams
        self.assertNotIn("d", by_title["Review with the west coast"])  # Teams boilerplate is not a description
        self.assertEqual((data["count"], data["left"], data["upcoming"]["t"]), (7, 4, "Monthly all-hands"))
        self.assertEqual((data["calendars"], data["failed"]), (["Home", "Work"], []))

    def test_one_link_is_read_without_idx_and_names_default(self):
        source = fixture()
        values = {"ics_urls": "\n  webcal://example.invalid/home.ics  \n\n"}
        data = self.transform({"ical": source["IDX_0"]["ical"],
                               "trmnl": {**source["trmnl"], "plugin_settings": {"custom_fields_values": values}}})
        self.assertEqual((data["title"], data["calendars"]), ("Calendar", ["Calendar 1"]))
        self.assertEqual([e["t"] for e in data["events"]], ["Team stand-up, daily", "Planning (moved)"])

    def test_the_detail_settings(self):
        source = fixture()
        values = source["trmnl"]["plugin_settings"]["custom_fields_values"]
        values.update(time_format="12-hour", include_past="no", show_description="no", show_mode="no",
                      show_location="no", show_title_bar="no")
        data = self.transform(source)
        by_title = {e["t"]: e for e in data["events"]}
        self.assertNotIn("Team stand-up, daily", by_title)  # past, left out
        self.assertEqual((by_title["Monthly all-hands"]["ps"], by_title["Monthly all-hands"]["pe"]), ("11:00a", "12:00p"))
        self.assertEqual(by_title["Monthly all-hands"]["n"], "Work")  # the calendar's name only
        self.assertTrue(data["hide_title_bar"])
        self.assertEqual(data["updated"], "11:20 am")
        values.update(show_time="no")
        data = self.transform(source)
        self.assertFalse(data["show_time"])
        self.assertEqual({(e["ps"], e["pe"]) for e in data["events"]}, {("", "")})

    def test_the_times_are_split_only_when_asked(self):
        self.assertIs(self.transform(fixture())["split_times"], False)
        source = fixture()
        source["trmnl"]["plugin_settings"]["custom_fields_values"]["split_times"] = "yes"
        self.assertIs(self.transform(source)["split_times"], True)

    def test_a_failed_link_is_named_and_the_others_shown(self):
        source = fixture()
        source["IDX_1"] = {"error": "Failed to fetch data"}
        data = self.transform(source)
        self.assertEqual(data["failed"], ["Work"])
        self.assertEqual({e["c"] for e in data["events"]}, {"Home"})

    def test_an_empty_day_and_no_links(self):
        source = fixture()
        self.assertEqual(self.transform(source, now="2026-12-30T09:00:00-05:00")["count"], 0)
        empty = self.transform({"trmnl": {"plugin_settings": {"custom_fields_values": {}}}})
        self.assertEqual((empty["count"], empty["calendars"], empty["failed"]), (0, [], []))

    def test_fill_the_screen_adds_the_coming_days_with_events(self):
        self.assertFalse(self.transform(fixture()).get("fill"))  # off by default
        self.assertFalse(self.transform(fixture()).get("days"))
        data = self.transform(fixture("fill"))
        self.assertTrue(data["fill"])
        headings = [day["heading"] for day in data["days"]]
        self.assertEqual(headings[:3], ["Wed, Dec 23", "Thu, Dec 24", "Fri, Dec 25"])
        self.assertEqual(len(headings), len(set(headings)))
        self.assertLessEqual(len(headings), 45)
        for day in data["days"]:
            self.assertTrue(day["all_day"] or day["events"], day["heading"])  # days without events are left out
        self.assertEqual([e["t"] for e in data["days"][0]["all_day"]], ["Winter break"])
        self.assertEqual([e["t"] for e in data["days"][0]["events"]], ["Groceries delivered", "Grandparents arrive"])


class CalendarSettingsTest(unittest.TestCase):
    def test_the_links_live_in_the_plugin_settings_and_are_polled(self):
        settings = (PLUGIN / "src" / "settings.yml").read_text(encoding="utf-8")
        self.assertIn("strategy: polling\n", settings)
        self.assertIn("polling_url: '{{ ics_urls | replace: \"webcal://\", \"https://\"", settings)
        for key, kind in (("ics_urls", "text"), ("calendar_names", "text"), ("title", "string"), ("time_format", "select"),
                          ("include_past", "select"), ("show_title_bar", "select"), ("show_time", "select"),
                          ("show_description", "select"), ("show_mode", "select"), ("show_location", "select"),
                          ("fill_screen", "select"), ("split_times", "select")):
            self.assertIn(f"- keyname: {key}\n  field_type: {kind}\n", settings)
        self.assertNotIn("example.invalid", settings)
        self.assertTrue((PLUGIN / "src" / "transform.js").is_file())

    def test_the_samples_hold_no_real_links(self):
        for path in (PLUGIN / "tests" / "samples").glob("*/settings.json"):
            for line in json.loads(path.read_text(encoding="utf-8"))["ics_urls"].split():
                self.assertIn(".invalid/", line, path)


if __name__ == "__main__":
    unittest.main()
