# TRMNL Plugins for LaraPaper

Plugins (recipes) for [LaraPaper](https://usetrmnl.github.io/larapaper/), the self-hosted TRMNL server, designed for
the TRMNL OG and TRMNL X. On the TRMNL Frame, Tessie and Weather have a design of their own and the others show the X's
layout. Each gets its own data, so nothing else has to run (except for the optional WeatherKit version of Weather).

**Setup guides are in the [wiki](https://github.com/benjaminherrin/TRMNL_Plugins/wiki).**

> **Provided as is, no maintenance guaranteed.** Shared under the [MIT License](LICENSE) for anyone to use, copy or change.
> Issues and pull requests may go unanswered; fork the repository to make changes.
>
> **AI-generated code.** This code is almost completely AI generated and maintained. It should be assumed to be a mess
> but is directed as much as possible to create simple, and maintainable code.

| Plugin | Shows | Data strategy | Needs |
|---|---|---|---|
| [Calendar](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Calendar) | Today's events from one or more calendar links (iCloud, Outlook, ICS), and the coming days if wanted | Polling, with a transform | Calendar links; LaraPaper transforms |
| [Text](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Text) | Markdown typed into the plugin's settings, sized to fill the screen | Static | — |
| [Tessie](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Tessie) | A Tesla's battery, charging, locks, location and last drive, from Tessie | Polling | A Tessie access token |
| [CrowdStrike](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/CrowdStrike) | CrowdStrike Falcon hosts, sensors and alerts | Polling, with a transform | A read-only Falcon API client; LaraPaper transforms |
| [Weather](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Weather) | The weather now, the next 12 hours, the week, US alerts and US radar, from Open-Meteo | Polling, with a transform | A place's coordinates; LaraPaper transforms |
| [Weather-webhook](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Weather#weather-weatherkit-setup) | The same screens with Apple's WeatherKit as the source | Webhook | An Apple Developer membership; a computer to run the sender script |

The data strategy is LaraPaper's setting for how a plugin gets its data; importing a plugin sets it
([how each one works](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Installing-a-plugin#data-strategy)).

## Previews

Each picture shows one plugin on the TRMNL OG, X and Frame, in landscape and portrait, drawn to one scale by the screens'
physical size, with made-up data. Select one for the plugin's page; the [wiki](https://github.com/benjaminherrin/TRMNL_Plugins/wiki) has them larger, with each plugin's setup.

| | |
|---|---|
| [![Calendar](previews/calendar.png)](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Calendar) | [![Text](previews/text.png)](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Text) |
| [![Tessie](previews/tessie.png)](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Tessie) | [![CrowdStrike](previews/crowdstrike.png)](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/CrowdStrike) |
| [![Weather](previews/weather.png)](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Weather) | |

LaraPaper draws a plugin in landscape and turns the image for a portrait screen, so the portrait pictures show what the
layouts support rather than what LaraPaper shows today. The car is Tesla's own picture of it, loaded from Tesla; the radar
is NOAA's, from when the preview was drawn.

## Installing

Download a plugin's zip from the [latest release](https://github.com/benjaminherrin/TRMNL_Plugins/releases/latest), or
build the zips with `bash scripts/build_zips.sh`, then in LaraPaper: **Plugins & Recipes**, **Add …**, **Import Recipe
Archive**. Details, settings and the accounts or links each plugin needs: [Installing a plugin](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Installing-a-plugin).

Importing a newer zip updates the plugin and keeps its settings. Steps, and what to do when plugin ids conflict: [Updating a
plugin](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Updating-a-plugin).

Requires LaraPaper 0.52.2 or later. Calendar, CrowdStrike and Weather run a JavaScript transform, so LaraPaper's transforms
must be on (`TRANSFORM_PROVIDER=local`).

## Layout

- `<plugin>/src/`: the recipe (`settings.yml`, the full, half and quadrant layouts, `shared.liquid`, and `transform.js`
  for Calendar, CrowdStrike and Weather).
- `weather-webhook/`: Weather with WeatherKit: its `settings.yml`, links to Weather's layouts, and `weatherkit_sender.py`.
- `<plugin>/tests/`: made-up data for the checks and previews.
- `logos/`: each plugin's logo for recipe catalogs, 512 × 512 (both Weather plugins share one: a storm on NOAA's radar, from the
  Iowa Environmental Mesonet's archive, with the Census Bureau's state lines).
- `tests/`: checks of the plugins' data steps and settings, and that the parts every plugin carries stay the same
  (`python3 -m unittest discover -s tests`; Node.js for the transforms).
- `scripts/build_zips.sh`: builds `dist/<plugin>.zip` for each plugin, as attached to the releases.
- `scripts/check_layouts.sh`: renders every plugin in LaraPaper's own image (Podman), checks that everything fits, and
  draws the previews. The Tesla is a random model, color and wheels each time; it prints which, and `TESSIE_CAR` repeats one.
- `scripts/build_previews.sh`: runs that and replaces the pictures in `previews/`.
- `scripts/random_tesla.py`: picks the random Tesla and its made-up readings for the Tessie preview.

How the previews are made and what each script does: [Previews and scripts](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Previews-and-scripts).
