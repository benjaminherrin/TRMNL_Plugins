#!/usr/bin/env bash
# Render every plugin in LaraPaper itself and check that everything fits:
#   bash scripts/check_layouts.sh [output folder [plugin ...]]
# Runs LaraPaper's own image in Podman with a throwaway database, imports each plugin with made-up data (<plugin>/tests),
# renders every view on TRMNL OG, X and Frame, measures each render, and draws the previews. Exits 1 when a render that must
# fit does not. The images, one preview per plugin (previews/) and measure.json go to the output folder (default: dist/check).
# Needs podman, python3 and an internet connection. On a Mac, Podman's Linux machine (larapaper-check) is created on the first
# run, and stopped again afterwards when this script started it.
# TESSIE_CAR repeats a car (scripts/random_tesla.py). LARAPAPER_IMAGE checks another LaraPaper version.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${LARAPAPER_IMAGE:-ghcr.io/usetrmnl/larapaper:0.52.2}"
NAME=larapaper-check
PORT=4568
OUT="${1:-$HERE/../dist/check}"
(( $# )) && shift
CHOSEN=("$@")

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
step() { printf '%s…\n' "$1" >&2; shift; "$@"; }
command -v podman >/dev/null || fail 'Podman is not installed.'

started=0
work="$(mktemp -d)"
cleanup() {
    rm -rf "$work"
    if (( started )); then
        podman stop --time 30 "$NAME" >/dev/null 2>&1 || true
        podman machine stop "$NAME" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
if [[ "$(uname)" == Darwin ]]; then
    podman machine inspect "$NAME" >/dev/null 2>&1 \
        || step "Creating Podman's machine" podman machine init --cpus 2 --memory 2048 --disk-size 20 "$NAME"
    if [[ "$(podman machine inspect "$NAME" --format '{{.State}}')" != running ]]; then
        step "Starting Podman's machine" podman machine start "$NAME" >/dev/null
        started=1
    fi
    export CONTAINER_CONNECTION="$NAME"
fi

# A new container when there is none or it has another image; its app key exists only inside it.
if podman container exists "$NAME" && [[ "$(podman inspect "$NAME" --format '{{.ImageName}}')" != "$IMAGE" ]]; then
    podman rm --force --time 30 "$NAME" >/dev/null
fi
if ! podman container exists "$NAME"; then
    step "Pulling $IMAGE" podman pull --quiet "$IMAGE" >/dev/null
    ( umask 077; printf '%s\n' "APP_KEY=base64:$(openssl rand -base64 32)" "APP_URL=http://127.0.0.1:$PORT" \
        APP_TIMEZONE=America/New_York DB_DATABASE=database/storage/database.sqlite PHP_OPCACHE_ENABLE=1 > "$work/env" )
    podman create --name "$NAME" --env-file "$work/env" -p "127.0.0.1:$PORT:8080" --memory 1400m "$IMAGE" >/dev/null
fi
podman start "$NAME" >/dev/null
ready() {
    for _ in $(seq 1 90); do
        curl --silent --fail --max-time 2 -o /dev/null "http://127.0.0.1:$PORT/" && return 0
        sleep 2
    done
    fail 'LaraPaper did not answer within 3 minutes.'
}
step 'Waiting for LaraPaper' ready

python3 -I "$HERE/check/bundle.py" "$work/bundle" ${CHOSEN[@]+"${CHOSEN[@]}"}
podman exec "$NAME" rm -rf /tmp/lpcheck
podman exec "$NAME" mkdir -p /tmp/lpcheck
podman cp "$work/bundle" "$NAME:/tmp/lpcheck/bundle"
for file in prepare.mjs render.php measure.mjs sheet.mjs previews.mjs; do
    podman cp "$HERE/check/$file" "$NAME:/tmp/lpcheck/$file"
done
podman exec "$NAME" node /tmp/lpcheck/prepare.mjs
step 'Rendering every plugin, view and screen (about half an hour for all)' \
    podman exec -w /var/www/html "$NAME" php artisan tinker /tmp/lpcheck/render.php >"$work/render.log" 2>&1 \
    || { tail -20 "$work/render.log" >&2; fail 'Rendering stopped (above).'; }
status=0
podman exec "$NAME" node /tmp/lpcheck/measure.mjs || status=$?
step 'Drawing the previews' podman exec "$NAME" node /tmp/lpcheck/previews.mjs
podman exec "$NAME" node /tmp/lpcheck/sheet.mjs
rm -rf "$OUT"
mkdir -p "$(dirname "$OUT")"
podman cp "$NAME:/tmp/lpcheck/out" "$OUT"
printf 'Images, previews and measurements: %s\n' "$OUT"
exit "$status"
