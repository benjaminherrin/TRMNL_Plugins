# Licenses and credits: Weather (WeatherKit)

The plugin's code, layouts, icons and sender script are under the repository's [MIT License](../LICENSE). The data and pictures
below are not: they keep their owners' terms.
The layouts are the [Weather plugin's](../weather).

## Data

- **Weather and alerts: Apple Weather**, through [WeatherKit](https://developer.apple.com/weatherkit/), with each user's own Apple
  Developer membership and under its terms, attribution included. Apple's data sources:
  [weatherkit.apple.com/legal-attribution.html](https://weatherkit.apple.com/legal-attribution.html).
  Named on every view by Apple's mark, or by its name when the mark does not load; keep it there.
  Changes: values are converted and rounded, conditions are shown as words and icons, and of the alerts only the names of the two
  most severe are used, up to 80 characters each, with the agency that issued the first.
- **The arrow after the radar's time: [Open-Meteo.com](https://open-meteo.com)**, under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) ([Open-Meteo's license page](https://open-meteo.com/en/licence)). Its
  free service is for non-commercial use ([terms](https://open-meteo.com/en/terms)). Named on every view with the arrow; keep it there.
  Changes: the wind about 3 km up is shown as an arrow, pointing where it blows.

## Pictures

- **The Apple Weather mark:** a trademark of Apple Inc. LaraPaper loads it from Apple when it draws a screen; the file is not
  in this repository, and it is seen in the preview only.
- **Radar: [NOAA / National Weather Service](https://www.weather.gov)**, public domain
  ([terms](https://www.weather.gov/disclaimer)).
  The contiguous United States' mosaic, dithered to the screen's shades. Named on the Frame's radar.
- **County and state lines: [US Census Bureau, TIGERweb](https://tigerweb.geo.census.gov)**, a work of the US government. Drawn
  in black over the radar. Named on the Frame's radar.
- **Weather icons:** drawn for this plugin, in `../weather/src/shared.liquid`; no icon set is used.
- **The logo (`../logos/weather.png`):** National Weather Service radar of May 21, 2022, from the
  [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu) of Iowa State University's archive (public domain,
  [terms](https://mesonet.agron.iastate.edu/disclaimer.php)), with the Census Bureau's state lines.

## Software

- **[TRMNL Framework](https://github.com/usetrmnl/trmnl-framework)** (MIT License; its fonts, Inter among them, under their own
  licenses): the styles the layouts use. LaraPaper loads it; no part of it is in this folder.
- **[LaraPaper](https://github.com/usetrmnl/larapaper)** (MIT License): runs the plugin.

This is a free project, not a commercial product. It is not affiliated with or endorsed by Apple, the National Weather Service,
NOAA, the Census Bureau, Iowa State University or TRMNL. Apple, Apple Weather and WeatherKit are trademarks of Apple Inc.
