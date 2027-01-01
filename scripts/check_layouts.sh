#!/usr/bin/env bash
# Render every plugin in LaraPaper itself and check that everything fits:
#   bash scripts/check_layouts.sh [output folder [plugin ...]]
# Runs LaraPaper's own image in Podman with a throwaway database, imports each plugin with made-up data (<plugin>/tests),
# renders every view on TRMNL OG, X and Frame, measures each render, and draws the previews. Exits 1 when a render that must
# fit does not. The images, one preview per plugin (previews/) and measure.json go to the output folder (default: dist/check).
# Needs podman, python3 and an internet connection. On a Mac, Podman's Linux machine (larapaper-check) is created on the first
# run, and stopped again afterwards when this script started it.
# Three screens are drawn and measured at a time, for which Podman's machine gets 4 processor cores and 4 GB of memory.
# CHECK_JOBS changes that: one core and 1 GB for each, and one of both for LaraPaper (CHECK_JOBS=1: 2 cores and 2 GB).
# On a Mac those are the least: a machine set to more keeps it (podman machine set --cpus 6 --memory 10240 larapaper-check).
# TESSIE_CAR repeats a car (scripts/random_tesla.py). LARAPAPER_IMAGE checks another LaraPaper version.
set -euo pipefail
HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${LARAPAPER_IMAGE:-ghcr.io/usetrmnl/larapaper:0.52.2}"
NAME=larapaper-check
PORT=4568
JOBS="${CHECK_JOBS:-3}"
CORES=$((JOBS + 1)) MEMORY=$(((JOBS + 1) * 1024))
OUT="${1:-$HERE/../dist/check}"
(( $# )) && shift
CHOSEN=("$@")

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
machine() { podman machine inspect "$NAME" --format "{{.Resources.$1}}"; }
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
        || step "Creating Podman's machine" podman machine init --cpus "$CORES" --memory "$MEMORY" --disk-size 20 "$NAME"
    if [[ "$(podman machine inspect "$NAME" --format '{{.State}}')" != running ]]; then
        (( $(machine CPUs) >= CORES )) || podman machine set --cpus "$CORES" "$NAME"
        (( $(machine Memory) >= MEMORY )) || podman machine set --memory "$MEMORY" "$NAME"
        step "Starting Podman's machine" podman machine start "$NAME" >/dev/null
        started=1
    fi
    MEMORY="$(machine Memory)"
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
    podman create --name "$NAME" --env-file "$work/env" -p "127.0.0.1:$PORT:8080" "$IMAGE" >/dev/null
fi
podman start "$NAME" >/dev/null
podman update --memory "$((MEMORY - 600))m" "$NAME" >/dev/null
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
# render.php once to import the plugins, then as often as JOBS says at the same time: each takes the next view not taken yet.
render() { podman exec -e "PART=$1" -w /var/www/html "$NAME" php artisan tinker /tmp/lpcheck/render.php >"$work/render$1.log" 2>&1; }
render_all() {
    local part parts=() failed=0
    render 0 || { tail -20 "$work/render0.log" >&2; return 1; }
    for ((part = 1; part <= JOBS; part++)); do render "$part" & parts+=("$!"); done
    for ((part = 1; part <= JOBS; part++)); do
        wait "${parts[part - 1]}" || { tail -20 "$work/render$part.log" >&2; failed=1; }
    done
    return "$failed"
}
step "Rendering every plugin, view and screen, $JOBS at a time" render_all || fail 'Rendering stopped (above).'
status=0
podman exec -e "JOBS=$JOBS" "$NAME" node /tmp/lpcheck/measure.mjs || status=$?
step 'Drawing the previews' podman exec "$NAME" node /tmp/lpcheck/previews.mjs
podman exec "$NAME" node /tmp/lpcheck/sheet.mjs
rm -rf "$OUT"
mkdir -p "$(dirname "$OUT")"
podman cp "$NAME:/tmp/lpcheck/out" "$OUT"
printf 'Images, previews and measurements: %s\n' "$OUT"
exit "$status"
