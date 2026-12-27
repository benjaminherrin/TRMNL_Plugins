# TRMNL Plugins for LaraPaper

Plugins (recipes) for [LaraPaper](https://usetrmnl.github.io/larapaper/), the self-hosted TRMNL server, designed for
the TRMNL OG and TRMNL X, with split views for the TRMNL Frame. Each gets its own data, so nothing else has to run.

**Setup guides are in the [wiki](https://github.com/benjaminherrin/TRMNL_Plugins/wiki).**

> **Provided as is, no maintenance guaranteed.** Shared under the [MIT License](LICENSE) for anyone to use, copy or change.
> Issues and pull requests may go unanswered; fork the repository to make changes.
>
> **AI-generated code.** This code is almost completely AI generated and maintained. It should be assumed to be a mess
> but is directed as much as possible to create simple, and maintainable code.

| Plugin | Shows | Needs |
|---|---|---|
| [Calendar](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Calendar) | Today's events from one or more calendar links (iCloud, Outlook, ICS) | Calendar links; LaraPaper transforms |
| [Text](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Text) | Markdown typed into the plugin's settings, sized to fill the screen | — |
| [Tessie](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Tessie) | A Tesla's battery, charging, locks, location and last drive, from Tessie | A Tessie access token |
| [CrowdStrike](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/CrowdStrike) | CrowdStrike Falcon hosts, sensors and alerts | A read-only Falcon API client; LaraPaper transforms |

## Installing

Download a plugin's zip from the [latest release](https://github.com/benjaminherrin/TRMNL_Plugins/releases/latest), or
build the zips with `bash scripts/build_zips.sh`, then in LaraPaper: **Plugins & Recipes**, **Add …**, **Import Recipe
Archive**. Details, settings and the accounts or links each plugin needs: [Installing a plugin](https://github.com/benjaminherrin/TRMNL_Plugins/wiki/Installing-a-plugin).

Requires LaraPaper 0.52.2 or later. Calendar and CrowdStrike run a JavaScript transform, so LaraPaper's transforms
must be on (`TRANSFORM_PROVIDER=local`).

## Layout

- `<plugin>/src/`: the recipe (`settings.yml`, the full, half and quadrant layouts, `shared.liquid`, and `transform.js`
  for Calendar and CrowdStrike).
- `scripts/build_zips.sh`: builds `dist/<plugin>.zip` for each plugin, as attached to the releases.
