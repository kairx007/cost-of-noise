#!/usr/bin/env sh
# Validate an Alloy config against the pinned Alloy image.
#
# Alloy v1.5.1 has no `alloy validate` subcommand, so this does two checks instead:
#   1. `alloy fmt --test`: the file parses and is formatted the way `alloy fmt` writes it.
#   2. Load the config in a throwaway container and fail on any Alloy error or panic. A component
#      with an unknown argument or a bad reference fails at load time, so a clean start proves the
#      config is accepted by this exact version. Unreachable backends only log warnings, which are
#      ignored here.
#
# Usage: scripts/validate_alloy.sh [config-path]   (default: telemetry/alloy/config.alloy)
# Env:   ALLOY_IMAGE (default grafana/alloy:v1.5.1), WAIT_SECONDS (default 15), SKIP_FMT=1 (load check only)
set -eu

CONFIG="${1:-telemetry/alloy/config.alloy}"
IMAGE="${ALLOY_IMAGE:-grafana/alloy:v1.5.1}"
WAIT="${WAIT_SECONDS:-15}"

dir="$(cd "$(dirname "$CONFIG")" && pwd)"
file="$(basename "$CONFIG")"
name="alloy-validate-$$"

if [ "${SKIP_FMT:-0}" = "1" ]; then
  echo "[1/2] fmt check skipped (SKIP_FMT=1)"
else
  echo "[1/2] alloy fmt --test $CONFIG"
  docker run --rm -v "$dir:/etc/alloy:ro" "$IMAGE" fmt --test "/etc/alloy/$file"
fi

echo "[2/2] loading $CONFIG in a throwaway container ($WAIT s)"
# Only this uniquely named container is ever removed; other containers are never touched.
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" -v "$dir:/etc/alloy:ro" "$IMAGE" run \
  --server.http.listen-addr=127.0.0.1:12399 --storage.path=/tmp/alloy-validate "/etc/alloy/$file" >/dev/null
sleep "$WAIT"

state="$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null || echo false)"
logs="$(docker logs "$name" 2>&1 || true)"

if [ "$state" != "true" ]; then
  echo "FAIL: Alloy exited while loading the config" >&2
  echo "$logs" | tail -20 >&2
  exit 1
fi
if echo "$logs" | grep -E 'level=error|^panic|^Error' >/dev/null; then
  echo "FAIL: Alloy reported errors while loading the config" >&2
  echo "$logs" | grep -E 'level=error|^panic|^Error' | cut -c1-400 | head -10 >&2
  exit 1
fi
echo "OK: $CONFIG is accepted by $IMAGE"
