#!/bin/sh
# Start BgUtils locally, then the Flask/Gunicorn web service.
# The token server is intentionally bound to loopback only.
set -eu

POT_DIR="${POT_PROVIDER_DIR:-/opt/bgutil-ytdlp-pot-provider/server}"
POT_PORT="${POT_PORT:-4416}"
PORT="${PORT:-8080}"
APP_MODULE="${APP_MODULE:-app:app}"
WEB_CONCURRENCY="${WEB_CONCURRENCY:-1}"
GUNICORN_THREADS="${GUNICORN_THREADS:-2}"
GUNICORN_TIMEOUT="${GUNICORN_TIMEOUT:-900}"

if ! command -v deno >/dev/null 2>&1; then
    echo "ERROR: Deno is required for the BgUtils PO-token provider." >&2
    exit 1
fi
if [ ! -f "$POT_DIR/src/main.ts" ] || [ ! -d "$POT_DIR/node_modules" ]; then
    echo "ERROR: BgUtils provider files are missing at $POT_DIR." >&2
    exit 1
fi

(
    cd "$POT_DIR/node_modules"
    exec deno run --allow-env --allow-net --allow-ffi=. --allow-read=. \
        ../src/main.ts --host 127.0.0.1 --port "$POT_PORT"
) &
POT_PID=$!
APP_PID=""

cleanup() {
    if [ -n "$APP_PID" ]; then
        kill -TERM "$APP_PID" 2>/dev/null || true
        wait "$APP_PID" 2>/dev/null || true
    fi
    kill -TERM "$POT_PID" 2>/dev/null || true
    wait "$POT_PID" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Do not start the website until the local token server is accepting requests.
python - "$POT_PORT" "$POT_PID" <<'PY'
import os
import socket
import sys
import time

port = int(sys.argv[1])
pid = int(sys.argv[2])

for _ in range(30):
    try:
        os.kill(pid, 0)
    except OSError:
        raise SystemExit("ERROR: BgUtils PO-token provider exited during startup")

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            print(f"BgUtils PO-token provider is ready on 127.0.0.1:{port}", flush=True)
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit(f"ERROR: BgUtils provider did not open 127.0.0.1:{port}")
PY

echo "Starting Gunicorn on port $PORT (workers=$WEB_CONCURRENCY, threads=$GUNICORN_THREADS)"
gunicorn "$APP_MODULE" \
    --bind "0.0.0.0:$PORT" \
    --workers "$WEB_CONCURRENCY" \
    --threads "$GUNICORN_THREADS" \
    --timeout "$GUNICORN_TIMEOUT" &
APP_PID=$!

wait "$APP_PID"
