// The weather as the layouts show it (listed at the top of shared.liquid), from the answers to the addresses in settings.yml:
// Open-Meteo's forecast for the first place, its weather now for the others, and the National Weather Service's alerts.
// weather-webhook/weatherkit_sender.py sends the same format.
const RADAR = 'https://opengeo.ncep.noaa.gov/geoserver/conus/conus_bref_qcd/ows';
const LINES = 'https://tigerweb.geo.census.gov/arcgis/services/TIGERweb/tigerWMS_Current/MapServer/WMSServer';
// NOAA's radar mosaic covers the contiguous United States: the places in these time zones.
const RADAR_ZONES = /^America\/(New_York|Detroit|Chicago|Menominee|Denver|Boise|Phoenix|Los_Angeles|Kentucky\/.+|Indiana\/.+|North_Dakota\/.+)$/;
const RADAR_KM = 100, EARTH = 6378137; // from the place to the map's side; Web Mercator's radius in meters

// WMO weather codes (open-meteo.com/en/docs) as a word and one of shared.liquid's icons.
const CONDITIONS = {
  0: ['Clear', 'sun'], 1: ['Mostly clear', 'sun'], 2: ['Partly cloudy', 'partly'], 3: ['Cloudy', 'cloud'],
  45: ['Fog', 'fog'], 48: ['Freezing fog', 'fog'], 51: ['Light drizzle', 'rain'], 53: ['Drizzle', 'rain'], 55: ['Heavy drizzle', 'rain'],
  56: ['Freezing drizzle', 'sleet'], 57: ['Freezing drizzle', 'sleet'], 61: ['Light rain', 'rain'], 63: ['Rain', 'rain'],
  65: ['Heavy rain', 'rain'], 66: ['Freezing rain', 'sleet'], 67: ['Freezing rain', 'sleet'], 71: ['Light snow', 'snow'],
  73: ['Snow', 'snow'], 75: ['Heavy snow', 'snow'], 77: ['Snow grains', 'snow'], 80: ['Light showers', 'rain'], 81: ['Showers', 'rain'],
  82: ['Heavy showers', 'rain'], 85: ['Snow showers', 'snow'], 86: ['Heavy snow showers', 'snow'], 95: ['Thunderstorms', 'storm'],
  96: ['Storms with hail', 'storm'], 99: ['Storms with hail', 'storm'],
};
const SEVERITY = { extreme: 0, severe: 1, moderate: 2, minor: 3 };

function condition(code, day = 1) {
  const [word, icon] = CONDITIONS[code] ?? ['Unknown', 'cloud'];
  return [word, day || !['sun', 'partly'].includes(icon) ? icon : icon === 'sun' ? 'moon' : 'partly-night'];
}

const whole = (value) => (value == null ? null : Math.round(value));

// "2026-12-27T15:00", the place's own time, as 3p or 3:00 pm.
const hourLabel = (time) => `${+time.slice(11, 13) % 12 || 12}${time.slice(11, 13) < '12' ? 'a' : 'p'}`;
const short = (time) => (time ? hourLabel(time).replace(/(?=[ap])/, `:${time.slice(14, 16)}`) : null);  // 7:46a
const clock = (time) => `${+time.slice(11, 13) % 12 || 12}:${time.slice(14, 16)} ${time.slice(11, 13) < '12' ? 'am' : 'pm'}`;

// An hour's or a day's rain or melted snow: 0.04" or 1.2 mm, empty when there is none to speak of.
function amount(value, metric) {
  if (!(value >= (metric ? 0.05 : 0.005))) return '';
  return metric ? `${value.toFixed(1)} mm` : `${value.toFixed(2)}"`;
}

const mapAddress = (base, layers, box, more) => `${base}?${new URLSearchParams({ SERVICE: 'WMS', VERSION: '1.3.0',
  REQUEST: 'GetMap', LAYERS: layers, STYLES: '', CRS: 'EPSG:3857', BBOX: box, WIDTH: 1920, HEIGHT: 1056,
  FORMAT: 'image/png', TRANSPARENT: 'true', ...more })}`;

// The radar around a place, and the county and state lines of the same area. The radar's address changes every 5 minutes, as the
// radar does, so a kept picture is not shown again.
function radar(latitude, longitude, zone, now, offset) {
  if (!RADAR_ZONES.test(zone)) return {};
  const lat = latitude * Math.PI / 180, x = longitude * Math.PI / 180 * EARTH, y = Math.log(Math.tan(Math.PI / 4 + lat / 2)) * EARTH;
  const w = RADAR_KM * 1000 / Math.cos(lat), h = w * 352 / 640;
  const box = [x - w, y - h, x + w, y + h].map(Math.round).join(',');
  return {
    radar: mapAddress(RADAR, 'conus_bref_qcd', box, { updated: Math.floor(now / 300000) * 300 }),
    lines: mapAddress(LINES, '11,13', box), time: clock(new Date(+now + offset * 1000).toISOString()),
  };
}

// Which way the rain on the radar moves, in degrees from north: with the wind about 3 km up (700 hPa), an estimate. Nothing when
// that wind is under 8 km/h, too weak to say.
function heading({ wind_speed_700hPa: speed, wind_direction_700hPa: from }, metric) {
  return from == null || !(speed * (metric ? 1 : 1.609344) >= 8) ? {} : { toward: Math.round(from + 180) % 360 };
}

// What only a phone's screen has room for. Open-Meteo gives no trend of the pressure, so its own forecast for 3 hours on says it.
function details(current, hourly, daily, metric) {
  const sea = current.pressure_msl, ahead = hourly.pressure_msl[3] - hourly.pressure_msl[0];
  return { from: ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'][Math.round(current.wind_direction_10m / 45) % 8],
    gust: whole(current.wind_gusts_10m), dew: whole(current.dew_point_2m),
    pressure: sea == null ? null : metric ? sea.toFixed(0) : (sea / 33.8639).toFixed(2),
    trend: ahead >= 1 ? 'rising' : ahead <= -1 ? 'falling' : 'steady',
    uv_max: whole(daily.uv_index_max[0]), sunrise: short(daily.sunrise[0]), sunset: short(daily.sunset[0]) };
}

// The two most severe alerts, each name once.
function alertsOf(answer) {
  const rank = ({ severity }) => SEVERITY[String(severity ?? '').toLowerCase()] ?? 4;
  const alerts = (answer?.features ?? []).map(({ properties }) => properties).sort((a, b) => rank(a) - rank(b));
  const names = new Set(alerts.map(({ event }) => String(event ?? 'Weather alert').slice(0, 80)));
  return [...names].slice(0, 2).map((text) => ({ text }));
}

// What the list of other places shows of one.
function summary([name], { current }, alerts) {
  const [cond, icon] = condition(current.weather_code, current.is_day);
  return { name: name.slice(0, 24), feels: whole(current.apparent_temperature), cond, icon, alerts: alertsOf(alerts) };
}

function placeOf(place, forecast, alerts, metric, now) {
  const { current, hourly, daily } = forecast, [, latitude, longitude] = place;
  const map = radar(latitude, longitude, forecast.timezone, now, forecast.utc_offset_seconds);
  const days = daily.time.map((date, i) => ({
    d: i ? new Date(`${date}T12:00Z`).toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' }) : 'Today',
    hi: whole(daily.temperature_2m_max[i]), lo: whole(daily.temperature_2m_min[i]), p: daily.precipitation_probability_max[i] ?? 0,
    i: condition(daily.weather_code[i])[1], a: amount(daily.precipitation_sum[i], metric) }));
  // Open-Meteo's rain is that of the hour before each time, so an hour's own is in the next one (hence 13 hours asked for).
  const hours = hourly.time.slice(0, -1).map((time, i) => ({ h: hourLabel(time),
    f: whole(hourly.apparent_temperature[i]), p: hourly.precipitation_probability[i + 1] ?? 0,
    a: amount(hourly.precipitation[i + 1], metric), i: condition(hourly.weather_code[i + 1], hourly.is_day[i])[1] }));
  return { ...summary(place, forecast, alerts), temp: whole(current.temperature_2m), wind: whole(current.wind_speed_10m),
    humidity: whole(current.relative_humidity_2m), uv: whole(current.uv_index), hi: days[0].hi, lo: days[0].lo, hours, days,
    more: details(current, hourly, daily, metric),
    map: map.radar ? { ...map, ...heading(current, metric) } : map };
}

function run(input, now = new Date()) {
  const { place_list, units } = input.trmnl.plugin_settings.custom_fields_values;
  const metric = units === 'metric';
  // The same lines, in the same order, as polling_url in settings.yml; a name may have commas of its own.
  const places = String(place_list ?? '').split('\n').map((line) => line.split(',')).filter((parts) => parts.length > 2).slice(0, 4)
    .map((parts) => [parts.slice(0, -2).join(',').trim(), +parts.at(-2), +parts.at(-1)]);
  // A single address's answer comes without IDX_0, and Open-Meteo's is a list (data) only for more than one place.
  const [main, ...others] = places, forecast = input.IDX_0 ?? input, elsewhere = input.IDX_1?.data ?? [input.IDX_1];
  if (!main || !forecast.current) {
    return { places: [], problem: places.length ? 'Open-Meteo did not answer, or a place in the plugin\'s settings is not written as name, latitude, longitude.'
      : 'Enter a place in the plugin\'s settings, as name, latitude, longitude.' };
  }
  let next = others.length ? 2 : 1;
  const alerts = places.map(([, , east]) => (east < -64 || east > 144 ? input[`IDX_${next++}`] : undefined));
  return { places: [placeOf(main, forecast, alerts[0], metric, now),
    ...others.flatMap((place, i) => (elsewhere[i]?.current ? [summary(place, elsewhere[i], alerts[i + 1])] : []))],
    units: metric ? 'C' : 'F', speed: metric ? 'km/h' : 'mph', updated: clock(forecast.current.time),
    source: 'Open-Meteo.com', credit: 'Weather data by Open-Meteo.com' };
}
