#!/usr/bin/env bash
# Draw the previews again: previews/<plugin>.webp, each plugin on the TRMNL OG, X and Frame in landscape and portrait.
#   bash scripts/build_previews.sh [--all] [the wiki's folder]
# Runs check_layouts.sh (its requirements and options). Only the previews of plugins that changed are replaced, so that a commit
# holds no picture without need (check/update_previews.py); --all replaces every one that differs. With the folder of a clone of
# the wiki, its pictures (images/calendar-fill.webp and so on) are updated the same way. All new ones are in dist/check/previews.
set -euo pipefail
all=()
if [[ "${1:-}" == --all ]]; then all=(--all); shift; fi
wiki=""
if [[ -n "${1:-}" ]]; then wiki="$(cd -- "$1/images" && pwd)"; fi
cd "$(dirname "$0")/.."
bash scripts/check_layouts.sh dist/check
plugins=(*/tests)
python3 scripts/check/update_previews.py ${all[@]+"${all[@]}"} dist/check/previews previews "${plugins[@]%/tests}"
if [[ -n "$wiki" ]]; then python3 scripts/check/update_previews.py ${all[@]+"${all[@]}"} dist/check/previews "$wiki"; fi
