// Open-Meteo's forecast (IDX_0) and the National Weather Service's alerts (IDX_1 onwards, one answer a place) as the layouts
// show them. weather-webhook/weatherkit_sender.py sends the same format, listed at the top of shared.liquid.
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
const clock = (time) => `${+time.slice(11, 13) % 12 || 12}:${time.slice(14, 16)} ${time.slice(11, 13) < '12' ? 'am' : 'pm'}`;

// An hour's rain or melted snow: 0.04" or 1.2 mm, empty when there is none to speak of.
function amount(value, metric) {
  if (!(value >= (metric ? 0.05 : 0.005))) return '';
  return metric ? `${value.toFixed(1)} mm` : `${value.toFixed(2)}"`;
}

const mapAddress = (base, layers, box, scale, more) => `${base}?${new URLSearchParams({ SERVICE: 'WMS', VERSION: '1.3.0',
  REQUEST: 'GetMap', LAYERS: layers, STYLES: '', CRS: 'EPSG:3857', BBOX: box, WIDTH: 640 * scale, HEIGHT: 352 * scale,
  FORMAT: 'image/png', TRANSPARENT: 'true', ...more })}`;

// The radar around a place, and the county and state lines of the same area at two sizes (the Frame's is the large one). The
// radar's address changes every 5 minutes, as the radar does, so a kept picture is not shown again.
function radar(latitude, longitude, zone, now, offset) {
  if (!RADAR_ZONES.test(zone)) return {};
  const lat = latitude * Math.PI / 180, x = longitude * Math.PI / 180 * EARTH, y = Math.log(Math.tan(Math.PI / 4 + lat / 2)) * EARTH;
  const w = RADAR_KM * 1000 / Math.cos(lat), h = w * 352 / 640;
  const box = [x - w, y - h, x + w, y + h].map(Math.round).join(',');
  return {
    radar: mapAddress(RADAR, 'conus_bref_qcd', box, 3, { updated: Math.floor(now / 300000) * 300 }),
    lines: mapAddress(LINES, '11,13', box, 1), lines_large: mapAddress(LINES, '11,13', box, 3),
    time: clock(new Date(+now + offset * 1000).toISOString()),
  };
}

// The two most severe alerts, each name once.
function alertsOf(answer) {
  const rank = (alert) => SEVERITY[alert.severity] ?? 4;
  const alerts = (answer?.features ?? []).map(({ properties }) => ({ text: String(properties.event ?? 'Weather alert').slice(0, 80),
    severity: String(properties.severity ?? '').toLowerCase() })).sort((a, b) => rank(a) - rank(b));
  return alerts.filter((alert, i) => alerts.findIndex((other) => other.text === alert.text) === i).slice(0, 2);
}

function placeOf([name, latitude, longitude], forecast, alerts, metric, now) {
  const { current, hourly, daily } = forecast;
  const [cond, icon] = condition(current.weather_code, current.is_day);
  const days = daily.time.map((date, i) => {
    const [c, dayIcon] = condition(daily.weather_code[i]);
    return { d: i ? new Date(`${date}T12:00Z`).toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' }) : 'Today',
      hi: whole(daily.temperature_2m_max[i]), lo: whole(daily.temperature_2m_min[i]), p: daily.precipitation_probability_max[i] ?? 0,
      i: dayIcon, c };
  });
  // Open-Meteo's rain is that of the hour before each time, so an hour's own is in the next one (hence 13 hours asked for).
  const hours = hourly.time.slice(0, -1).map((time, i) => ({ h: hourLabel(time), t: whole(hourly.temperature_2m[i]),
    f: whole(hourly.apparent_temperature[i]), p: hourly.precipitation_probability[i + 1] ?? 0,
    a: amount(hourly.precipitation[i + 1], metric), i: condition(hourly.weather_code[i + 1], hourly.is_day[i])[1] }));
  return { name: name.slice(0, 24), temp: whole(current.temperature_2m), feels: whole(current.apparent_temperature), cond, icon,
    wind: whole(current.wind_speed_10m), humidity: whole(current.relative_humidity_2m), uv: whole(current.uv_index),
    hi: days[0].hi, lo: days[0].lo, hours, days, alerts: alertsOf(alerts),
    map: radar(latitude, longitude, forecast.timezone, now, forecast.utc_offset_seconds) };
}

function run(input, now = new Date()) {
  const { place_list, units } = input.trmnl.plugin_settings.custom_fields_values;
  const metric = units === 'metric';
  // The same lines, in the same order, as polling_url in settings.yml; a name may have commas of its own.
  const places = String(place_list ?? '').split('\n').map((line) => line.split(',')).filter((parts) => parts.length > 2).slice(0, 4)
    .map((parts) => [parts.slice(0, -2).join(',').trim(), +parts.at(-2), +parts.at(-1)]);
  const answer = input.IDX_0 ?? {}, forecasts = answer.data ?? [answer]; // a list only for more than one place
  if (!places.length || forecasts.length !== places.length || !forecasts.every((forecast) => forecast.current)) {
    return { places: [], problem: places.length ? 'Open-Meteo did not answer, or a place in the plugin\'s settings is not written as name, latitude, longitude.'
      : 'Enter a place in the plugin\'s settings, as name, latitude, longitude.' };
  }
  return { places: places.map((place, i) => placeOf(place, forecasts[i], input[`IDX_${i + 1}`], metric, now)),
    units: metric ? 'C' : 'F', speed: metric ? 'km/h' : 'mph', updated: clock(forecasts[0].current.time),
    source: 'Open-Meteo.com', credit: 'Weather data by Open-Meteo.com' };
}
