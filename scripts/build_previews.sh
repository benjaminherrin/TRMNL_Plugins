#!/usr/bin/env bash
# Draw the previews again: previews/<plugin>.webp, each plugin on the TRMNL OG, X and Frame in landscape and portrait.
#   bash scripts/build_previews.sh
# Runs check_layouts.sh (its requirements and options); Tessie shows a new random car each time. The previews of a plugin's
# other samples (calendar-fill.webp and so on) are for the wiki and stay in dist/check/previews.
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/check_layouts.sh dist/check
mkdir -p previews
for tests in */tests; do
    plugin="${tests%/tests}"
    cp "dist/check/previews/$plugin.webp" "previews/$plugin.webp"
    printf '%s\n' "previews/$plugin.webp"
done
