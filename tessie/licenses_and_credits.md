# Licenses and credits: Tessie Car Status

The plugin's code and layouts are under the repository's [MIT License](../LICENSE). The data and pictures below are not: they
keep their owners' terms.

## Data

- **[Tessie.com](https://tessie.com)**: the car's state, location, last drive and battery health, from
  [Tessie's API](https://developer.tessie.com) with each user's own account and under [Tessie's terms](https://tessie.com/terms).
  Named on every view.
  Changes: values are converted and rounded, and times are shown as ages ("12m ago").

## Pictures

- **The car on the TRMNL Frame: [Tesla.com](https://www.tesla.com)**, © Tesla, Inc. LaraPaper loads it from Tesla when it draws
  the screen, dithered to the screen's colors. Named on the Frame. The preview (`../previews/tessie.webp`) shows one of these
  pictures.
- **The logo (`../logos/tessie.svg` and `.png`):** a line drawing made over one of Tesla's pictures of a Model Y.

The MIT License gives no rights to Tesla's pictures.

## Software

- **[TRMNL Framework](https://github.com/usetrmnl/trmnl-framework)** (MIT License; its fonts, Inter among them, under their own
  licenses): the styles the layouts use. LaraPaper loads it; no part of it is in this folder.
- **[LaraPaper](https://github.com/usetrmnl/larapaper)** (MIT License): runs the plugin.

This is a free project, not a commercial product. It is not affiliated with or endorsed by Tessie, Tesla or TRMNL. Tessie is a
registered trademark of Tessie Technology LLC. Tesla and the model names are trademarks of Tesla, Inc.
