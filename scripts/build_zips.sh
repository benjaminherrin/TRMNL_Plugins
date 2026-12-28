#!/usr/bin/env bash
# Build one LaraPaper recipe archive per plugin in git: dist/<plugin>.zip holding the plugin's src files at the archive's top
# (settings.yml, the .liquid layouts, and transform.js where there is one), as LaraPaper's Import Recipe Archive reads.
#   bash scripts/build_zips.sh
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
rm -f dist/*.zip
for settings in $(git ls-files '*/src/settings.yml'); do
    plugin="${settings%%/*}"
    (cd "$plugin/src" && zip -q -X -r "../../dist/$plugin.zip" . -x '.*')
    printf '%s\n' "dist/$plugin.zip"
done
