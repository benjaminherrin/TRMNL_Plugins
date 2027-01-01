"""Both Weather plugins: weather/src/transform.js (Open-Meteo) and weather-webhook/weatherkit_sender.py (WeatherKit), on
made-up answers:  python3 -m unittest discover -s tests -v"""

import base64
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import transforms
from transforms import NODE, ROOT, sample

sys.path.insert(0, str(ROOT / "weather-webhook"))
import weatherkit_sender  # noqa: E402

OPENSSL = shutil.which("openssl")
WEBHOOK = ROOT / "weather-webhook"
SETTINGS = json.loads((WEBHOOK / "weatherkit.example.json").read_text(encoding="utf-8"))
ANSWERS = json.loads((WEBHOOK / "tests" / "weatherkit_answers.json").read_text(encoding="utf-8"))
NOW = datetime(2026, 5, 14, 20, 20, tzinfo=timezone.utc)


def transform(settings, data):
    return transforms.run("weather", settings, data, settings.get("now", "2026-12-27T22:20:00Z"))["output"]


@unittest.skipUnless(NODE, "Node.js is needed to run the Weather's transform")
class OpenMeteoTest(unittest.TestCase):
    def test_places_hours_days_and_alerts(self):
        found = transform(*sample("weather"))
        self.assertEqual(["Buffalo", "Chicago", "Seattle"], [place["name"] for place in found["places"]])
        self.assertEqual(("F", "mph", "3:15 pm", "Open-Meteo.com"), tuple(found[key] for key in ("units", "speed", "updated", "source")))
        buffalo = found["places"][0]
        self.assertEqual((28, 18, "Light snow", "snow", 34, 16), tuple(buffalo[key] for key in ("temp", "feels", "cond", "icon", "hi", "lo")))
        self.assertEqual((12, 7), (len(buffalo["hours"]), len(buffalo["days"])))
        self.assertEqual(["Today", "Mon", "Tue"], [day["d"] for day in buffalo["days"][:3]])
        self.assertEqual(["Lake Effect Snow Warning", "Winter Weather Advisory"], [alert["text"] for alert in buffalo["alerts"]])  # the worst first, each once
        self.assertEqual({"name", "feels", "cond", "icon", "alerts"}, set(found["places"][1]))  # all that the list of other places shows

    def test_an_hours_rain_is_what_falls_after_it(self):  # Open-Meteo's is what fell before it
        settings, data = sample("weather")
        hourly, hours = data["IDX_0"]["hourly"], transform(settings, data)["places"][0]["hours"]
        self.assertEqual(("3p", hourly["precipitation_probability"][1], '0.01"'), (hours[0]["h"], hours[0]["p"], hours[0]["a"]))
        self.assertEqual((hourly["precipitation_probability"][12], ""), (hours[11]["p"], hours[11]["a"]))

    def test_the_details_for_a_phones_screen(self):
        buffalo = transform(*sample("weather"))["places"][0]
        self.assertEqual({"from": "SW", "gust": 28, "dew": 20, "pressure": "29.72", "trend": "falling", "uv_max": 1, "sunrise": "7:46a",
                          "sunset": "4:47p"}, buffalo["more"])
        self.assertEqual(['0.47"', '0.05"', ""], [day["a"] for day in buffalo["days"][:3]])
        settings, data = sample("weather", "metric")
        data["current"]["wind_direction_10m"], data["daily"]["sunrise"][0] = 350, None  # north again past 337.5; no sunrise in a polar night
        paris = transform(settings, data)["places"][0]
        self.assertEqual(("N", 31, "1012", "rising", None, "6.4 mm"), (*(paris["more"][key] for key in ("from", "gust", "pressure", "trend", "sunrise")), paris["days"][0]["a"]))

    def test_the_radars_arrow_points_where_the_upper_wind_blows(self):
        settings, data = sample("weather")
        self.assertEqual(82, transform(settings, data)["places"][0]["map"]["toward"])  # the wind comes from 262 degrees
        for units, speed, direction, toward in (("imperial", 4.9, 262, None), ("imperial", 5, 0, 180), ("metric", 7.9, 262, None),
                                                ("metric", 8, 179.6, 0), ("imperial", None, None, None)):
            data["IDX_0"]["current"].update(wind_speed_700hPa=speed, wind_direction_700hPa=direction)
            self.assertEqual(toward, transform({**settings, "units": units}, data)["places"][0]["map"].get("toward"))

    def test_one_place_outside_the_united_states(self):
        found = transform(*sample("weather", "metric"))
        self.assertEqual(("C", "km/h", 1), (found["units"], found["speed"], len(found["places"])))
        paris = found["places"][0]
        self.assertEqual(([], {}, "0.8 mm"), (paris["alerts"], paris["map"], paris["hours"][0]["a"]))

    def test_alerts_are_asked_and_read_only_where_the_national_weather_service_has_them(self):
        settings, data = sample("weather")
        buffalo, others, *alerts = data.values()
        rows = settings["place_list"].strip().splitlines()
        polled = [buffalo, {"data": [others["data"][0], *others["data"]]}, *alerts]  # Paris has no address for alerts, so no answer
        found = transform({**settings, "place_list": "\n".join([rows[0], "Paris, 48.8566, 2.3522", *rows[1:]])}, {f"IDX_{i}": a for i, a in enumerate(polled)})
        without = transform(settings, data)["places"]
        self.assertEqual([place["alerts"] for place in (without[0], {"alerts": []}, *without[1:])], [place["alerts"] for place in found["places"]])
        # Another place Open-Meteo did not answer for is left out; the first place still shows.
        self.assertEqual(["Buffalo"], [place["name"] for place in transform(settings, {**data, "IDX_1": {"error": "Failed to fetch data"}})["places"]])

    def test_says_why_there_is_no_weather(self):
        settings, data = sample("weather")
        for places, answer, words in ((None, {"error": "Failed to fetch data"}, "Enter a place"), ("Buffalo", data, "Enter a place"),
                                      (settings["place_list"], {"IDX_0": {"error": "Failed to fetch data"}}, "Open-Meteo did not answer")):
            found = transform({**settings, "place_list": places}, answer)
            self.assertEqual([], found["places"])
            self.assertIn(words, found["problem"])

    def test_reads_the_places_as_the_polled_addresses_do(self):
        settings, data = sample("weather", "metric")
        found = transform({**settings, "place_list": "\r\nnot a place\r\n Paris, France , 48.8566 , 2.3522 \r\n"}, data)
        self.assertEqual(["Paris, France"], [place["name"] for place in found["places"]])


class WeatherKitTest(unittest.TestCase):
    def test_makes_the_checked_sample(self):
        made = weatherkit_sender.payload(SETTINGS, ANSWERS, NOW)
        self.assertEqual(json.loads((WEBHOOK / "tests" / "samples" / "default" / "data.json").read_text(encoding="utf-8")), made)
        kansas, paris = made["places"]
        self.assertEqual((81.3, 84.4, "3p", "Today", 82.6), (kansas["temp"], kansas["feels"], kansas["hours"][0]["h"], kansas["days"][0]["d"], kansas["hi"]))
        self.assertEqual([{"text": "Severe Thunderstorm Watch", "by": "National Weather Service"}], kansas["alerts"])  # the other has ended
        self.assertEqual(("10p", "partly-night", {}), (paris["hours"][0]["h"], paris["hours"][-1]["i"], paris["map"]))
        self.assertEqual({"from": "SW", "gust": 28, "dew": 67.3, "pressure": "29.72", "trend": "falling", "uv_max": 8, "sunrise": "6:06a",
                          "sunset": "8:24p"}, kansas["more"])
        self.assertEqual(('0.83"', "", None), (kansas["days"][0]["a"], paris["more"]["from"], paris["more"]["gust"]))  # Paris's answer has neither

    def test_the_radars_arrow_names_whose_wind_it_is(self):
        self.assertEqual({"toward": 55, "toward_by": "Open-Meteo.com"}, weatherkit_sender.heading({"wind_speed_700hPa": 8, "wind_direction_700hPa": 235}))
        for wind in (None, {}, {"wind_speed_700hPa": 7.9, "wind_direction_700hPa": 235}, {"wind_speed_700hPa": None, "wind_direction_700hPa": None}):
            self.assertEqual({}, weatherkit_sender.heading(wind))

    def test_metric_units_and_a_place_without_an_answer(self):
        made = weatherkit_sender.payload({**SETTINGS, "units": "metric"}, {"Paris": ANSWERS["Paris"]}, NOW)
        self.assertEqual(("C", "km/h", "10:20 pm", ["Paris"], 15.2), (made["units"], made["speed"], made["updated"],
                                                                     [place["name"] for place in made["places"]], made["places"][0]["temp"]))

    def test_the_two_most_severe_alerts_each_once(self):
        def alert(name, severity, ends="2026-05-15T01:20:00Z"):
            return {"description": name, "severity": severity, "source": f"{name} agency", "expireTime": ends}

        found = weatherkit_sender.alerts_of({"weatherAlerts": {"alerts": [
            alert("Wind Advisory", "minor"), alert("Tornado Warning", "Extreme"), alert("Tornado Warning", "Extreme"),
            alert("Flood Watch", "Severe"), alert("Ended", "Extreme", "2026-05-14T19:20:00Z"), {}]}}, NOW)
        self.assertEqual([{"text": "Tornado Warning", "by": "Tornado Warning agency"}, {"text": "Flood Watch", "by": "Flood Watch agency"}], found)
        self.assertEqual([{"text": "Weather alert"}], weatherkit_sender.alerts_of({"weatherAlerts": {"alerts": [{}]}}, NOW))
        self.assertEqual([], weatherkit_sender.alerts_of({}, NOW))

    @unittest.skipUnless(NODE, "Node.js is needed to run the Weather's transform")
    def test_both_plugins_get_the_same_format(self):
        settings, data = sample("weather")
        meteo, kit = transform(settings, data), weatherkit_sender.payload(SETTINGS, ANSWERS, NOW)
        self.assertEqual(set(meteo), set(kit))
        ours, theirs = meteo["places"][0], kit["places"][0]
        self.assertEqual(set(ours), set(theirs))
        self.assertEqual(set(ours["more"]), set(theirs["more"]))
        for part in ("hours", "days", "alerts"):
            self.assertEqual(set(ours[part][0]), set(theirs[part][0]) - {"by"}, part)  # only WeatherKit's alerts name their agency
        buffalo = {"name": "Buffalo", "latitude": 42.8864, "longitude": -78.8784, "timezone": "America/New_York"}
        self.assertEqual(82, ours["map"].pop("toward"))
        self.assertEqual({"toward", "toward_by"}, set(theirs["map"]) - set(ours["map"]))  # only WeatherKit's names whose wind it is
        self.assertEqual(ours["map"], weatherkit_sender.radar(buffalo, SETTINGS, datetime.fromisoformat(settings["now"])))

    @unittest.skipUnless(OPENSSL, "openssl is needed to sign in to WeatherKit")
    def test_signs_as_apple_expects(self):
        with tempfile.TemporaryDirectory() as folder:
            key, public, signature = (Path(folder) / name for name in ("key.p8", "public.pem", "signature"))
            subprocess.run([OPENSSL, "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256", "-out", key], check=True, capture_output=True)
            subprocess.run([OPENSSL, "pkey", "-in", key, "-pubout", "-out", public], check=True, capture_output=True)
            settings = {**SETTINGS, "key_file": str(key)}
            text, _, signed = weatherkit_sender.token(settings, NOW).rpartition(".")
            decode = lambda part: base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))
            header, claims = (json.loads(decode(part)) for part in text.split("."))
            self.assertEqual(("ES256", "FGHIJ67890", "ABCDE12345.com.example.weather"), (header["alg"], header["kid"], header["id"]))
            self.assertEqual(("ABCDE12345", "com.example.weather", 600), (claims["iss"], claims["sub"], claims["exp"] - claims["iat"]))
            raw = decode(signed)
            self.assertEqual(64, len(raw))
            numbers = [number.to_bytes(33, "big").lstrip(b"\0") for number in (int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))]
            numbers = [b"\0" + number if number[0] > 127 else number for number in numbers]
            body = b"".join(b"\x02" + bytes([len(number)]) + number for number in numbers)
            signature.write_bytes(b"\x30" + bytes([len(body)]) + body)
            result = subprocess.run([OPENSSL, "dgst", "-sha256", "-verify", public, "-signature", signature], input=text.encode(), capture_output=True)
            self.assertEqual(0, result.returncode, result.stdout)

    def test_an_error_never_names_the_webhook(self):
        error = weatherkit_sender.urllib.error.HTTPError("http://larapaper.example/secret", 404, "secret", {}, None)
        self.assertEqual(("HTTP 404", "ValueError"), (weatherkit_sender.reason(error), weatherkit_sender.reason(ValueError("secret"))))
        error.close()


if __name__ == "__main__":
    unittest.main()
