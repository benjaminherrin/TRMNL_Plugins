#!/usr/bin/env bash
# Draw the previews again: previews/<plugin>.png, each plugin on the TRMNL OG, X and Frame in landscape and portrait.
#   bash scripts/build_previews.sh
# Runs check_layouts.sh (its requirements and options); Tessie shows a new random car each time. The previews of a plugin's
# other samples (calendar-fill.png and so on) are for the wiki and stay in dist/check/previews.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/check_layouts.sh dist/check
mkdir -p previews
for settings in */tests; do
    plugin="${settings%/tests}"
    cp "dist/check/previews/$plugin.png" "previews/$plugin.png"
    printf '%s\n' "previews/$plugin.png"
done
