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
        data = self.agenda(time_format="12-hour", include_past="no", detail_lines="none", show_mode="no", show_location="no", show_title_bar="no")
        first = data["events"][0]
        self.assertEqual(("Monthly all-hands", "11:00a", "12:00p", "Work"), tuple(first[key] for key in ("t", "ps", "pe", "n")))  # the past left out
        self.assertEqual((True, "11:20 am"), (data["hide_title_bar"], data["updated"]))
        data = self.agenda(show_time="no", split_times="yes")
        self.assertEqual((False, True, {("", "")}), (data["show_time"], data["split_times"], {(e["ps"], e["pe"]) for e in data["events"]}))

    def test_details_on_one_two_or_all_lines(self):
        def details(value, sample="details"):
            data = self.agenda(sample, detail_lines=value)
            return data["two_lines"], {e["t"]: (e["n"], e.get("d")) for e in data["events"]}
        hands, review = "Monthly all-hands", "Review with the west coast"
        for value in ("none", "", None):  # none is the default
            self.assertEqual((False, ("Work · Online", None)), (details(value)[0], details(value)[1][hands]))
        self.assertEqual((False, ("Work · Online · Quarter review and questions", None)), (details("1")[0], details("1")[1][hands]))  # beside the title
        two, shown = details("2")
        self.assertEqual((True, ("Work · Online", "Quarter review and questions\nNumbers, product, hiring")), (two, shown[hands]))
        two, shown = details("all")
        self.assertEqual((False, "Quarter review and questions\nNumbers, product, hiring\nSend questions before noon"), (two, shown[hands][1]))
        self.assertEqual("Read the draft first\nDecide on the launch date", shown[review][1])  # without the Teams block and HTML
        long = self.one(event("Trip", "2026-12-22T15:00:00-05:00", DESCRIPTION="word " * 400), detail_lines="all")["events"][0]["d"]
        self.assertEqual((True, "…"), (len(long) <= 1000, long[-1]))

    def test_invitations_are_left_out_of_the_details(self):
        rule = "-::~:~::~:~:~:~:~::~:~::-"
        for text in (f"Bring cake\n\n{rule}\nJoin with Google Meet: https://meet.example.invalid/a\nLearn more about Meet\n{rule}\nJoin us early",
                     "Bring cake\nJoin us early\n\nSam is inviting you to a scheduled Zoom meeting.\nOne tap mobile\n+15550100,,1# US",
                     "<p>Bring <b>cake</b></p><p>Join us early</p>https://example.invalid/page",
                     "Bring cake<https://example.invalid/cake>\nJoin us early",
                     "Bring cake\n__________\nJoin us early"):  # a rule of one's own cuts nothing off
            shown = self.one(event("Party", "2026-12-22T15:00:00-05:00", DESCRIPTION=text), detail_lines="all")["events"][0]
            self.assertEqual("Bring cake\nJoin us early", shown["d"], text)
        plain = "If 2 < 3 and 4 > 1, write to Sam <sam@example.invalid>"  # not HTML
        self.assertEqual(plain, self.one(event("Party", "2026-12-22T15:00:00-05:00", DESCRIPTION=plain), detail_lines="all")["events"][0]["d"])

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
