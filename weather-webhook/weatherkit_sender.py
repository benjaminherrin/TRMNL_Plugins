#!/usr/bin/env python3
"""Send the weather from Apple's WeatherKit to the Weather (WeatherKit) plugin in LaraPaper.

    python3 weatherkit_sender.py SETTINGS.json [--dry-run]

Asks WeatherKit once for each place, and Open-Meteo for the wind that moves the rain on the radar, and posts all places to each
webhook address, in the format of ../weather/src/transform.js.
Run it on a schedule, every 15 minutes for example. Needs Python 3.9 or later and openssl, nothing else. SETTINGS.json is
weatherkit.example.json filled in; it and the key are secrets, so keep them readable by one account only (chmod 600).
--dry-run prints what would be sent, without sending it. Setup: the repository's wiki, page Weather.
"""

import argparse
import base64
import json
import math
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://weatherkit.apple.com/api/v1/weather/en"
WIND = "https://api.open-meteo.com/v1/forecast"
RADAR = "https://opengeo.ncep.noaa.gov/geoserver/conus/conus_bref_qcd/ows"
LINES = "https://tigerweb.geo.census.gov/arcgis/services/TIGERweb/tigerWMS_Current/MapServer/WMSServer"
# NOAA's radar mosaic covers the contiguous United States: the places in these time zones.
RADAR_ZONES = re.compile(r"America/(New_York|Detroit|Chicago|Menominee|Denver|Boise|Phoenix|Los_Angeles"
                         r"|Kentucky/.+|Indiana/.+|North_Dakota/.+)")
RADAR_KM, EARTH = 100, 6378137.0  # from the place to the map's side; Web Mercator's radius in meters
PLACES, HOURS, DAYS = 4, 12, 7
SEVERITY = {"extreme": 0, "severe": 1, "moderate": 2, "minor": 3}

# WeatherKit's condition codes as a word and one of the layouts' icons.
CONDITIONS = {
    "Clear": ("Clear", "sun"), "MostlyClear": ("Mostly clear", "sun"), "PartlyCloudy": ("Partly cloudy", "partly"),
    "MostlyCloudy": ("Mostly cloudy", "cloud"), "Cloudy": ("Cloudy", "cloud"), "Foggy": ("Fog", "fog"),
    "Haze": ("Haze", "fog"), "Smoky": ("Smoke", "fog"), "BlowingDust": ("Blowing dust", "wind"),
    "Breezy": ("Breezy", "wind"), "Windy": ("Windy", "wind"), "Drizzle": ("Drizzle", "rain"),
    "Rain": ("Rain", "rain"), "HeavyRain": ("Heavy rain", "rain"), "SunShowers": ("Showers", "rain"),
    "IsolatedThunderstorms": ("Isolated storms", "storm"), "ScatteredThunderstorms": ("Scattered storms", "storm"),
    "Thunderstorms": ("Thunderstorms", "storm"), "StrongStorms": ("Strong storms", "storm"),
    "TropicalStorm": ("Tropical storm", "storm"), "Hurricane": ("Hurricane", "storm"),
    "Flurries": ("Flurries", "snow"), "SunFlurries": ("Flurries", "snow"), "Snow": ("Snow", "snow"),
    "HeavySnow": ("Heavy snow", "snow"), "BlowingSnow": ("Blowing snow", "snow"), "Blizzard": ("Blizzard", "snow"),
    "Sleet": ("Sleet", "sleet"), "WintryMix": ("Wintry mix", "sleet"), "FreezingDrizzle": ("Freezing drizzle", "sleet"),
    "FreezingRain": ("Freezing rain", "sleet"), "Hail": ("Hail", "sleet"), "Frigid": ("Frigid", "snow"), "Hot": ("Hot", "sun"),
}


def condition(code, daylight=True):
    word, icon = CONDITIONS.get(code, (str(code or "Unknown"), "cloud"))
    return word, icon if daylight else {"sun": "moon", "partly": "partly-night"}.get(icon, icon)


def es256(key_file, text):
    """The text signed with an Apple .p8 key: openssl's DER signature as the two 32-byte numbers Apple expects, base64url."""
    der = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(key_file)], input=text.encode(), capture_output=True,
                         check=True, timeout=20).stdout
    numbers, at = b"", 2
    for _ in range(2):
        size = der[at + 1]
        numbers += der[at + 2:at + 2 + size].lstrip(b"\0").rjust(32, b"\0")
        at += 2 + size
    return base64url(numbers)


def base64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def token(settings, now):
    """WeatherKit's sign-in, a JSON Web Token good for 10 minutes."""
    team, service = settings["team_id"], settings["service_id"]
    header = {"alg": "ES256", "kid": settings["key_id"], "id": f"{team}.{service}"}
    claims = {"iss": team, "sub": service, "iat": int(now.timestamp()), "exp": int(now.timestamp()) + 600}
    text = ".".join(base64url(json.dumps(part).encode()) for part in (header, claims))
    return f"{text}.{es256(settings['key_file'], text)}"


def fetch(place, sign_in, now):
    """WeatherKit's answer for one place."""
    hour = now.replace(minute=0, second=0, microsecond=0)
    query = urllib.parse.urlencode({
        "dataSets": "currentWeather,forecastHourly,forecastDaily,weatherAlerts", "timezone": place["timezone"],
        "countryCode": place.get("country", "US"), "hourlyStart": f"{hour:%Y-%m-%dT%H:%M:%SZ}",
        "hourlyEnd": f"{hour + timedelta(hours=HOURS + 1):%Y-%m-%dT%H:%M:%SZ}",
        "dailyEnd": f"{hour + timedelta(days=DAYS + 1):%Y-%m-%dT%H:%M:%SZ}"})
    request = urllib.request.Request(f"{API}/{place['latitude']:.4f}/{place['longitude']:.4f}?{query}",
                                     headers={"Authorization": f"Bearer {sign_in}"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def upper_wind(place):
    """The wind about 3 km up (700 hPa), which WeatherKit does not have: Open-Meteo's, for a place with a radar."""
    query = urllib.parse.urlencode({"latitude": f"{place['latitude']:.2f}", "longitude": f"{place['longitude']:.2f}",
                                    "current": "wind_speed_700hPa,wind_direction_700hPa"})
    with urllib.request.urlopen(f"{WIND}?{query}", timeout=20) as response:
        return json.load(response).get("current")


def heading(wind):
    """Which way the rain on the radar moves, in degrees from north, with that wind: an estimate. Nothing when the wind is under
    8 km/h, too weak to say."""
    speed, source = ((wind or {}).get(f"wind_{part}_700hPa") for part in ("speed", "direction"))
    return {} if source is None or (speed or 0) < 8 else {"toward": round(source + 180) % 360, "toward_by": "Open-Meteo.com"}


def parsed(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def clock(moment):
    return f"{moment.hour % 12 or 12}:{moment:%M} {'am' if moment.hour < 12 else 'pm'}"


def degrees(celsius, metric):
    """With one decimal: the layouts round it, after changing it to the other unit where the plugin's settings ask for that."""
    return None if celsius is None else round(celsius if metric else celsius * 9 / 5 + 32, 1)


def percent(fraction):
    return round((fraction or 0) * 100)


def short(text, zone):
    """A time as 7:46a; None where the sun does not rise or set that day."""
    moment = text and parsed(text).astimezone(zone)
    return f"{moment.hour % 12 or 12}:{moment:%M}{'a' if moment.hour < 12 else 'p'}" if moment else None


def more(current, today, metric, zone):
    """What only a phone's screen has room for. The wind's direction and gusts are not in every answer."""
    source, gust, pressure = current.get("windDirection"), current.get("windGust"), current["pressure"]
    return {"from": "" if source is None else ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[round(source / 45) % 8],
            "gust": None if gust is None else round(gust / (1 if metric else 1.609344)),
            "dew": degrees(current["temperatureDewPoint"], metric),
            "pressure": f"{pressure:.0f}" if metric else f"{pressure / 33.8639:.2f}", "trend": current["pressureTrend"],
            "uv_max": today["maxUvIndex"], "sunrise": short(today.get("sunrise"), zone), "sunset": short(today.get("sunset"), zone)}


def amount(millimeters, metric):
    """An hour's or a day's rain or melted snow: 0.04" or 1.2 mm, empty when there is none to speak of."""
    value = (millimeters or 0) / (1 if metric else 25.4)
    if value < (0.05 if metric else 0.005):
        return ""
    return f"{value:.1f} mm" if metric else f'{value:.2f}"'


def place_data(place, answer, settings, now):
    """One place as the layouts show it (the variables are listed at the top of ../weather/src/shared.liquid)."""
    metric, zone = settings.get("units") == "metric", ZoneInfo(place["timezone"])
    current, today = answer["currentWeather"], now.astimezone(zone).date()
    hours = []
    for hour in answer["forecastHourly"]["hours"]:
        start = parsed(hour["forecastStart"]).astimezone(zone)
        if start + timedelta(hours=1) <= now:
            continue
        hours.append({"h": f"{start.hour % 12 or 12}{'a' if start.hour < 12 else 'p'}",
                      "f": degrees(hour["temperatureApparent"], metric), "p": percent(hour.get("precipitationChance")),
                      "a": amount(hour.get("precipitationAmount"), metric),
                      "i": condition(hour["conditionCode"], hour.get("daylight", True))[1]})
    days, first = [], None
    for day in answer["forecastDaily"]["days"]:
        date = parsed(day["forecastStart"]).astimezone(zone).date()
        if date >= today:
            first = first or day
            days.append({"d": "Today" if date == today else f"{date:%a}", "hi": degrees(day["temperatureMax"], metric),
                         "lo": degrees(day["temperatureMin"], metric), "p": percent(day.get("precipitationChance")),
                         "i": condition(day["conditionCode"])[1], "a": amount(day.get("precipitationAmount"), metric)})
    word, icon = condition(current["conditionCode"], current.get("daylight", True))
    around = radar(place, settings, now)
    return {"name": place["name"][:24], "temp": degrees(current["temperature"], metric),
            "feels": degrees(current["temperatureApparent"], metric), "cond": word, "icon": icon,
            "wind": round(current["windSpeed"] / (1 if metric else 1.609344)), "humidity": percent(current["humidity"]),
            "uv": current["uvIndex"], "hi": days[0]["hi"], "lo": days[0]["lo"], "hours": hours[:HOURS], "days": days[:DAYS],
            "more": more(current, first, metric, zone), "alerts": alerts_of(answer, now), "map": around and {**around, **heading(answer.get("upperWind"))}}


def alerts_of(answer, now):
    """The two most severe alerts that have not ended, each name once, with the agency that issued it."""
    alerts = [alert for alert in (answer.get("weatherAlerts") or {}).get("alerts", [])
              if "expireTime" not in alert or parsed(alert["expireTime"]) > now]
    alerts.sort(key=lambda alert: SEVERITY.get(alert.get("severity", "").lower(), 4))
    found = {}
    for alert in alerts:
        found.setdefault(alert.get("description", "Weather alert")[:80], alert.get("source"))
    return [{"text": name, **({"by": agency} if agency else {})} for name, agency in found.items()][:2]


def map_address(base, layers, box, **more):
    return base + "?" + urllib.parse.urlencode({
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": layers, "STYLES": "", "CRS": "EPSG:3857", "BBOX": box,
        "WIDTH": 1920, "HEIGHT": 1056, "FORMAT": "image/png", "TRANSPARENT": "true", **more})


def radar(place, settings, now):
    """The addresses of the radar around a place and of the same area's county and state lines. The radar's changes every 5
    minutes, as the radar does, so a kept one is not shown again."""
    if not RADAR_ZONES.fullmatch(place["timezone"]):
        return {}
    latitude = math.radians(place["latitude"])
    x, y = math.radians(place["longitude"]) * EARTH, math.log(math.tan(math.pi / 4 + latitude / 2)) * EARTH
    width = RADAR_KM * 1000 / math.cos(latitude)
    height = width * 352 / 640
    box = ",".join(f"{value:.0f}" for value in (x - width, y - height, x + width, y + height))
    return {"radar": map_address(RADAR, "conus_bref_qcd", box, updated=int(now.timestamp()) // 300 * 300),
            "lines": map_address(LINES, "11,13", box),
            "time": clock(now.astimezone(ZoneInfo(place["timezone"])))}


def payload(settings, answers, now):
    """What the plugin gets: the places WeatherKit answered for (answers: by the place's name)."""
    places = [place for place in settings["places"][:PLACES] if place["name"] in answers]
    metric = settings.get("units") == "metric"
    return {"places": [place_data(place, answers[place["name"]], settings, now) for place in places],
            "units": "C" if metric else "F", "speed": "km/h" if metric else "mph",
            "updated": clock(now.astimezone(ZoneInfo(places[0]["timezone"]))),
            "source": "Apple Weather", "credit": "Apple Weather · weatherkit.apple.com/legal-attribution.html"}


def reason(error):
    """An error without the address asked for: a webhook's is a secret."""
    return f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError) else type(error).__name__


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("settings", type=Path)
    parser.add_argument("--dry-run", action="store_true", help="print what would be sent, without sending it")
    arguments = parser.parse_args()
    settings = json.loads(arguments.settings.read_text(encoding="utf-8"))
    now, failed, answers = datetime.now(timezone.utc), False, {}
    sign_in = token(settings, now)
    for place in settings["places"][:PLACES]:
        try:
            answers[place["name"]] = fetch(place, sign_in, now)
        except (OSError, ValueError) as error:
            failed = True
            print(f"WeatherKit did not answer for {place['name']}: {reason(error)}", file=sys.stderr)
            continue
        if RADAR_ZONES.fullmatch(place["timezone"]):
            try:
                answers[place["name"]]["upperWind"] = upper_wind(place)
            except (OSError, ValueError) as error:  # The weather is sent all the same, without the radar's arrow.
                print(f"Open-Meteo did not answer for {place['name']}: {reason(error)}", file=sys.stderr)
    if not answers:
        return 1
    data = payload(settings, answers, now)
    if arguments.dry_run:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        return int(failed)
    body = json.dumps({"merge_variables": data}).encode()
    for number, address in enumerate(settings["webhooks"], 1):
        try:
            request = urllib.request.Request(address, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=20):
                print(f"Sent {len(answers)} places to plugin {number}")
        except (OSError, ValueError) as error:
            failed = True
            print(f"Not sent to plugin {number}: {reason(error)}", file=sys.stderr)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
