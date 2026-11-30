#!/usr/bin/env bash
# Run the GUI smoke test under a virtual display (or an existing one).
# Usage: scripts/gui-smoke.sh [output-directory]
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_DIR="${1:-/tmp/smoke-shots}"
PYGREF="${PYGREF:-python3}"

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export NO_AT_BRIDGE=1
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/tmp/xdg-gui-smoke}"
mkdir -p "$XDG_RUNTIME_DIR"

HAVE_GTK=$("$PYGREF" - <<'EOF'
import sys
try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    sys.exit(0)
except Exception:
    sys.exit(1)
EOF
) || { echo "GTK4/Libadwaita/PyGObject unavailable; cannot run the GUI smoke test." >&2; exit 3; }

cleanup() { [[ -n "${XVFB_PID:-}" ]] && kill "$XVFB_PID" 2>/dev/null || true; }
trap cleanup EXIT

if [[ -n "${DISPLAY:-}" ]] && "$PYGREF" -c "
import os, sys
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk
sys.exit(0 if Gtk.init_check() else 1)" 2>/dev/null; then
    exec "$PYGREF" "$ROOT/scripts/gui-smoke.py" "$OUT_DIR"
fi

if command -v Xvfb >/dev/null 2>&1; then
    export DISPLAY="${DISPLAY:-:97}"
    Xvfb "$DISPLAY" -screen 0 1280x900x24 -nolisten tcp >/tmp/gui-smoke-xvfb.log 2>&1 &
    XVFB_PID=$!
    sleep 1.5
    export GSK_RENDERER="${GSK_RENDERER:-cairo}"
    "$PYGREF" "$ROOT/scripts/gui-smoke.py" "$OUT_DIR"
    exit $?
fi

echo "No usable display and Xvfb is not installed." >&2
exit 4
