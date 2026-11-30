#!/usr/bin/env bash
# Run the full test suite with GTK widget tests enabled.
#
# The widget/window tests need a working GTK4 + Libadwaita + PyGObject stack
# and a display. If a display is already reachable they run directly; on a
# headless host they run under Xvfb (software rendering) when available.
#
# Environment overrides:
#   PYGREF     Python interpreter to use        (default: python3)
#   SKIP_GTK   set to 1 to skip GTK-gated tests (pytest -k filter)
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PYTHON="${PYGREF:-python3}"

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
export NO_AT_BRIDGE=1

if [[ -n "${SKIP_GTK:-}" ]]; then
    exec "$PYTHON" -m pytest -q -p no:cacheprovider "$@"
fi

if [[ -n "${DISPLAY:-}" ]] && "$PYTHON" - <<'EOF'
import os, sys
try:
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    sys.exit(0 if Gtk.init_check() else 1)
except Exception:
    sys.exit(1)
EOF
then
    # Existing display + usable GTK: run everything directly.
    exec "$PYTHON" -m pytest -q -p no:cacheprovider "$@"
fi

if command -v xvfb-run >/dev/null 2>&1; then
    exec xvfb-run -a -s "-screen 0 1280x900x24" "$PYTHON" -m pytest -q -p no:cacheprovider "$@"
fi

echo "No usable display and xvfb-run is not installed; running GTK-free tests only." >&2
exec "$PYTHON" -m pytest -q -p no:cacheprovider "$@"
