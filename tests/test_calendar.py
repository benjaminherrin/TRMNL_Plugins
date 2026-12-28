"""The Calendar's transform (calendar/src/transform.js) on made-up calendars:  python3 -m unittest discover -s tests -v"""

import json
import unittest

import transforms

NOW = "2026-12-22T11:20:00-05:00"


def event(title, start, end=None, **more):
    return {"SUMMARY": title, "DTSTART": start, **({"DTEND": end} if end else {}), **more}


@unittest.skipUnless(transforms.NODE, "Node.js is needed to run the Calendar's transform")
class CalendarTransformTest(unittest.TestCase):
    def agenda(self, sample="default", now=NOW, data=None, **settings):
        values, polled = transforms.sample("calendar", sample)
        return transforms.run("calendar", {**values, **settings}, polled if data is None else data, now)["output"]

    def one(self, *events, now=NOW, **settings):
        """A single calendar, whose link's answer comes without IDX_0."""
        return self.agenda(data={"ical": list(events)}, now=now, ics_urls="\n  webcal://example.invalid/home.ics  \n\n", calendar_names="", **settings)

    def test_merges_two_calendars_and_marks_past_now_next_and_later(self):
        data = self.agenda()
        self.assertEqual(("Home and Work", "Tue, Dec 22", "Tue Dec 22", "11:20", ["Home", "Work"], []),
                         tuple(data[key] for key in ("title", "heading", "short_date", "updated", "calendars", "failed")))
        self.assertEqual(["Library book due"], [e["t"] for e in data["all_day"]])
        # In order, without the cancelled one and yesterday's; … for the side past midnight.
        self.assertEqual([("Overnight on-call", "…", "06:00", "past"), ("Team stand-up, daily", "09:00", "09:30", "past"),
                          ("Monthly all-hands", "11:00", "12:00", "now"), ("Review with the west coast", "11:00", "12:00", "now"),
                          ("Planning (moved)", "16:00", "16:30", "next"), ("Late deploy", "23:00", "…", "later")],
                         [(e["t"], e["ps"], e["pe"], e["st"]) for e in data["events"]])
        notes = {e["t"]: e["n"] for e in data["events"]}
        self.assertEqual("Home · In person · Daily sync with the team · Room 4", notes["Team stand-up, daily"])
        self.assertEqual("Work · Online · Quarter review and questions", notes["Monthly all-hands"])  # online by its URL
        self.assertEqual("Work · Online · Microsoft Teams Meeting", notes["Review with the west coast"])  # by its place; Teams' lines left out
        self.assertEqual(("", False, False), (data["done"], data["fill"], data["split_times"]))

    def test_one_link_is_read_without_idx_and_a_calendar_without_a_name_has_a_number(self):
        data = self.one(event("Dentist", "2026-12-22T15:00:00-05:00", "2026-12-22T16:00:00-05:00"), title="")
        self.assertEqual(("Calendar", ["Calendar 1"], ["Dentist"], ""),
                         (data["title"], data["calendars"], [e["t"] for e in data["events"]], data["events"][0]["n"]))

    def test_an_event_that_ends_at_midnight_ends_on_its_own_day(self):
        party = event("Party", "2026-12-22T20:00:00-05:00", "2026-12-23T00:00:00-05:00")
        night = event("Night train", "2026-12-23T22:00:00-05:00", "2026-12-24T07:00:00-05:00")
        call = event("Call", "2026-12-23T09:00:00-05:00")
        data = self.one(party, night, call, fill_screen="yes")
        self.assertEqual([("20:00", "00:00")], [(e["ps"], e["pe"]) for e in data["events"]])
        self.assertEqual([("09:00", ""), ("22:00", "…")], [(e["ps"], e["pe"]) for e in data["days"][0]["events"]])
        self.assertEqual(1, len(data["days"]))  # a timed event is listed once, on its first day
        after = self.one(party, now="2026-12-23T00:00:00-05:00")
        self.assertEqual(([], "No events today"), (after["events"], after["done"]))

    def test_the_detail_settings(self):
        data = self.agenda(time_format="12-hour", include_past="no", show_description="no", show_mode="no", show_location="no", show_title_bar="no")
        first = data["events"][0]
        self.assertEqual(("Monthly all-hands", "11:00a", "12:00p", "Work"), tuple(first[key] for key in ("t", "ps", "pe", "n")))  # the past left out
        self.assertEqual((True, "11:20 am"), (data["hide_title_bar"], data["updated"]))
        data = self.agenda(show_time="no", split_times="yes")
        self.assertEqual((False, True, {("", "")}), (data["show_time"], data["split_times"], {(e["ps"], e["pe"]) for e in data["events"]}))

    def test_says_when_nothing_is_left(self):
        late = "2026-12-22T23:59:30-05:00"
        meeting = event("Meeting", "2026-12-22T10:00:00-05:00", "2026-12-22T11:00:00-05:00")
        self.assertEqual("Nothing else today", self.one(meeting, now=late)["done"])
        self.assertEqual("Nothing else today", self.one(meeting, now=late, include_past="no")["done"])
        self.assertEqual("No events today", self.one(now=late)["done"])
        self.assertEqual("", self.one(event("Holiday", "2026-12-22T00:00:00-05:00", "2026-12-23T00:00:00-05:00", all_day=True))["done"])

    def test_a_failed_link_is_named_and_the_others_shown(self):
        _, polled = transforms.sample("calendar")
        data = self.agenda(data={**polled, "IDX_1": {"error": "Failed to fetch data"}})
        self.assertEqual((["Work"], {"Home"}), (data["failed"], {e["n"].split(" · ")[0] for e in data["events"]}))
        refused = {"error": "Failed to fetch data"}
        none = self.agenda(data={"IDX_0": refused, "IDX_1": refused})
        self.assertEqual((["Home", "Work"], "No calendar could be read"), (none["failed"], none["done"]))
        empty = self.agenda(data={}, ics_urls="")
        self.assertEqual(([], [], []), (empty["calendars"], empty["failed"], empty["events"]))

    def test_fill_the_screen_adds_the_coming_days_with_events(self):
        self.assertEqual([], self.agenda()["days"])  # off by default
        data = self.agenda("fill")
        headings = [day["heading"] for day in data["days"]]
        self.assertEqual(["Wed, Dec 23", "Thu, Dec 24", "Fri, Dec 25"], headings[:3])
        self.assertEqual(len(headings), len(set(headings)))
        self.assertTrue(all(day["all_day"] or day["events"] for day in data["days"]))  # days without events are left out
        self.assertEqual((["Winter break"], ["Groceries delivered", "Grandparents arrive"]),
                         tuple([e["t"] for e in data["days"][0][kind]] for kind in ("all_day", "events")))
        year = event("A long one", "2026-12-20T00:00:00-05:00", "2027-12-20T00:00:00-05:00", all_day=True)
        self.assertEqual(45, len(self.one(year, fill_screen="yes")["days"]))


class CalendarSamplesTest(unittest.TestCase):
    def test_the_samples_hold_no_real_links(self):
        for path in (transforms.ROOT / "calendar" / "tests" / "samples").glob("*/settings.json"):
            for line in json.loads(path.read_text(encoding="utf-8"))["ics_urls"].split():
                self.assertIn(".invalid/", line, path)


if __name__ == "__main__":
    unittest.main()
