#!/bin/bash
set -uo pipefail

cd "$(dirname "$0")"

# Relaunch inside a terminal window if not already running in one, so
# double-clicking this file opens a visible terminal you can leave open
# and Ctrl+C once you're done recording.
if [ ! -t 1 ]; then
    if command -v gnome-terminal >/dev/null 2>&1; then
        exec gnome-terminal -- "$0" "$@"
    elif command -v x-terminal-emulator >/dev/null 2>&1; then
        exec x-terminal-emulator -e "$0" "$@"
    else
        exec xterm -e "$0" "$@"
    fi
fi

echo "=== Launching braid-run ==="
braid-run ~/braid-configs/power_meter.toml &
BRAID_PID=$!

cleanup() {
    echo "=== Stopping braid-run ==="
    kill "$BRAID_PID" 2>/dev/null
    wait "$BRAID_PID" 2>/dev/null
}
trap cleanup EXIT

echo "=== Waiting for braid model server ==="
until curl -s -o /dev/null "http://127.0.0.1:8397/"; do
    sleep 0.5
done

echo "=== Launching power-meter recorder ==="
uv run record "$@"
