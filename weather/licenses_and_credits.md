# Licenses and credits: Weather

The plugin's code, layouts and icons are under the repository's [MIT License](../LICENSE). The data and pictures below are not:
they keep their owners' terms.

## Data

- **Weather: [Open-Meteo.com](https://open-meteo.com)**, under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
  ([Open-Meteo's license page](https://open-meteo.com/en/licence), with the weather services its data comes from). Its free
  service is for non-commercial use ([terms](https://open-meteo.com/en/terms)). Named on every view; keep it there.
  Changes: temperatures, wind and UV are rounded, weather codes are shown as words and icons, each hour shows the rain that
  falls after it, and the wind about 3 km up is shown as the arrow after the radar's time.
- **Alerts: [National Weather Service](https://www.weather.gov)**, public domain ([terms](https://www.weather.gov/disclaimer)).
  Only the names of the two most severe are used, up to 80 characters each. The plugin is not an official source of warnings.

## Pictures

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
- **[LaraPaper](https://github.com/usetrmnl/larapaper)** (MIT License): runs the plugin and its transform.

This is a free project, not a commercial product. It is not affiliated with or endorsed by Open-Meteo, the National Weather
Service, NOAA, the Census Bureau, Iowa State University or TRMNL. Names belong to their owners.
