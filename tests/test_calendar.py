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
        data = self.agenda(past_events="today")
        self.assertEqual(("Home and Work", "Tue, Dec 22", "Tue Dec 22", "11:20", ["Home", "Work"], []),
                         tuple(data[key] for key in ("title", "heading", "short_date", "updated", "calendars", "failed")))
        self.assertEqual(["Library book due"], [e["t"] for e in data["all_day"]])
        # In order, without the cancelled one and yesterday's; … for the side past midnight.
        self.assertEqual([("Overnight on-call", "…", "06:00", "past"), ("Team stand-up, daily", "09:00", "09:30", "past"),
                          ("Monthly all-hands", "11:00", "12:00", "now"), ("Review with the west coast", "11:00", "12:00", "now"),
                          ("Planning (moved)", "16:00", "16:30", "next"), ("Late deploy", "23:00", "…", "later")],
                         [(e["t"], e["ps"], e["pe"], e["st"]) for e in data["events"]])
        notes = {e["t"]: (e["n"], e["p"], e["d"]) for e in data["events"]}
        self.assertEqual(("Home · In person", "Room 4", ""), notes["Team stand-up, daily"])  # no details by default
        self.assertEqual(("Work · Online", "", ""), notes["Monthly all-hands"])  # online by its URL
        self.assertEqual(("Work · Online", "Microsoft Teams Meeting", ""), notes["Review with the west coast"])  # by its place
        self.assertEqual(("", [], False, False), (data["done"], data["days"], data["more_days"], data["split_times"]))

    def test_one_link_is_read_without_idx_and_a_calendar_without_a_name_has_a_number(self):
        data = self.one(event("Dentist", "2026-12-22T15:00:00-05:00", "2026-12-22T16:00:00-05:00"), title="")
        self.assertEqual(("Calendar", ["Calendar 1"], ["Dentist"], ""),
                         (data["title"], data["calendars"], [e["t"] for e in data["events"]], data["events"][0]["n"]))

    def test_an_event_that_ends_at_midnight_ends_on_its_own_day(self):
        party = event("Party", "2026-12-22T20:00:00-05:00", "2026-12-23T00:00:00-05:00")
        night = event("Night train", "2026-12-23T22:00:00-05:00", "2026-12-24T07:00:00-05:00")
        call = event("Call", "2026-12-23T09:00:00-05:00")
        data = self.one(party, night, call, show_days="fill")
        self.assertEqual([("20:00", "00:00")], [(e["ps"], e["pe"]) for e in data["events"]])
        self.assertEqual([("09:00", ""), ("22:00", "…")], [(e["ps"], e["pe"]) for e in data["days"][0]["events"]])
        self.assertEqual(1, len(data["days"]))  # a timed event is listed once, on its first day
        after = self.one(party, now="2026-12-23T00:00:00-05:00")
        self.assertEqual(([], "No events today"), (after["events"], after["done"]))

    def test_the_detail_settings(self):
        data = self.agenda(time_format="12-hour", detail_lines="none", show_mode="no", show_location="no", show_title_bar="no")
        first = data["events"][0]
        self.assertEqual(("Monthly all-hands", "11:00a", "12:00p", "Work"), tuple(first[key] for key in ("t", "ps", "pe", "n")))  # the past left out by default
        self.assertEqual((True, "11:20 am"), (data["hide_title_bar"], data["updated"]))
        data = self.agenda(show_time="no", split_times="yes")
        self.assertEqual((False, True, {("", "")}), (data["show_time"], data["split_times"], {(e["ps"], e["pe"]) for e in data["events"]}))

    def test_details_on_one_two_or_all_lines(self):
        def details(value):
            data = self.agenda("details", detail_lines=value)
            return data["detail_lines"], {e["t"]: e["d"] for e in data["events"]}
        hands, notes = "Monthly all-hands", ["Quarter review and questions", "Numbers, product, hiring", "Send questions before noon"]
        for value, given, lines in (("none", 0, 0), ("", 0, 0), (None, 0, 0), ("1", 1, 1), ("2", 2, 2), ("all", "all", 3)):
            self.assertEqual((given, "\n".join(notes[:lines])), (details(value)[0], details(value)[1][hands]))
        self.assertEqual("Read the draft first\nDecide on the launch date", details("all")[1]["Review with the west coast"])  # no Teams block, no HTML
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

    def test_shows_as_many_past_events_as_chosen_the_last_to_end(self):
        day = "2026-12-22T{}:00-05:00".format
        events = [event("Workshop", day("07:00"), day("11:10")), event("Call", day("08:00"), day("08:30")), event("Stand-up", day("09:00"), day("09:15")),
                  event("Review", day("10:00"), day("11:00")), event("Lunch", day("12:00"), day("13:00")), event("Yesterday", "2026-12-21T09:00:00-05:00")]
        for choice, shown in {"today": ["Workshop", "Call", "Stand-up", "Review"], "3": ["Workshop", "Stand-up", "Review"], "2": ["Workshop", "Review"],
                              "1": ["Workshop"], "none": [], "": [], None: []}.items():
            self.assertEqual([*shown, "Lunch"], [e["t"] for e in self.one(*events, past_events=choice)["events"]], choice)

    def test_the_last_24_hours_add_yesterdays_events_from_this_time_on(self):
        events = [event("Too early", "2026-12-21T10:00:00-05:00", "2026-12-21T11:20:00-05:00"), event("Lunch", "2026-12-21T11:00:00-05:00", "2026-12-21T12:00:00-05:00"),
                  event("Night train", "2026-12-20T22:00:00-05:00", "2026-12-21T13:00:00-05:00"), event("Party", "2026-12-21T20:00:00-05:00", "2026-12-22T00:00:00-05:00"),
                  event("Overnight", "2026-12-21T22:00:00-05:00", "2026-12-22T06:00:00-05:00"), event("Dentist", "2026-12-22T15:00:00-05:00"),
                  event("Holiday", "2026-12-21T00:00:00-05:00", "2026-12-22T00:00:00-05:00", all_day=True)]
        data = self.one(*events, past_events="24h")
        self.assertEqual([("Night train", "…", "13:00", "Yesterday", "past"), ("Lunch", "11:00", "12:00", "Yesterday", "past"),
                          ("Party", "20:00", "00:00", "Yesterday", "past"), ("Overnight", "…", "06:00", "", "past"), ("Dentist", "15:00", "", "", "next")],
                         [tuple(e[key] for key in ("t", "ps", "pe", "n", "st")) for e in data["events"]])
        self.assertEqual([], data["all_day"])
        self.assertEqual(["Overnight", "Dentist"], [e["t"] for e in self.one(*events, past_events="today")["events"]])

    def test_says_when_nothing_is_left(self):
        late = "2026-12-22T23:59:30-05:00"
        meeting = event("Meeting", "2026-12-22T10:00:00-05:00", "2026-12-22T11:00:00-05:00")
        self.assertEqual("Nothing else today", self.one(meeting, now=late)["done"])
        self.assertEqual("Nothing else today", self.one(meeting, now=late, past_events="today")["done"])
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

    def test_fill_screen_adds_the_coming_days_with_events(self):
        data = self.agenda("fill")
        self.assertEqual((True, False), (data["more_days"], data["two_days"]))
        headings = [day["heading"] for day in data["days"]]
        self.assertEqual(["Wed, Dec 23", "Thu, Dec 24", "Fri, Dec 25"], headings[:3])
        self.assertEqual(len(headings), len(set(headings)))
        self.assertTrue(all(day["all_day"] or day["events"] for day in data["days"]))  # days without events are left out
        self.assertEqual((["Winter break"], ["Groceries delivered", "Grandparents arrive"]),
                         tuple([e["t"] for e in data["days"][0][kind]] for kind in ("all_day", "events")))
        year = event("A long one", "2026-12-20T00:00:00-05:00", "2027-12-20T00:00:00-05:00", all_day=True)
        self.assertEqual(45, len(self.one(year, show_days="fill")["days"]))

    def test_two_days_are_today_and_tomorrow_with_or_without_events(self):
        data = self.agenda("two-days")
        self.assertEqual((True, True, ["Wed, Dec 23"]), (data["more_days"], data["two_days"], [day["heading"] for day in data["days"]]))
        self.assertEqual((["Winter break"], ["Groceries delivered", "Grandparents arrive"]),
                         tuple([e["t"] for e in data["days"][0][kind]] for kind in ("all_day", "events")))
        later = event("Later", "2026-12-24T09:00:00-05:00", "2026-12-24T10:00:00-05:00")
        self.assertEqual([{"heading": "Wed, Dec 23", "all_day": [], "events": []}], self.one(later, show_days="2")["days"])
        self.assertEqual([], self.agenda(data={}, ics_urls="https://a.invalid/x.ics", show_days="2")["days"])  # a failed link is not an empty day


class CalendarSamplesTest(unittest.TestCase):
    def test_the_samples_hold_no_real_links(self):
        for path in (transforms.ROOT / "calendar" / "tests" / "samples").glob("*/settings.json"):
            for line in json.loads(path.read_text(encoding="utf-8"))["ics_urls"].split():
                self.assertIn(".invalid/", line, path)


if __name__ == "__main__":
    unittest.main()
