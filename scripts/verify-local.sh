#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"

PASS=0
FAIL=0

run_check() {
    local name="$1"
    shift

    printf '\n[TEST] %s\n' "$name"

    if "$@"; then
        printf '[PASS] %s\n' "$name"
        ((PASS+=1))
    else
        printf '[FAIL] %s\n' "$name"
        ((FAIL+=1))
    fi
}

printf '\n====================================\n'
printf ' Linux Performance Doctor\n'
printf ' Local Verification Suite\n'
printf '====================================\n'

printf '\nPython: '
"$PYTHON" --version

run_check "Pytest suite" \
    "$PYTHON" -m pytest -q -p no:cacheprovider

run_check "CLI text scan" \
    bash -c '"$1" -m linux_performance_doctor.cli scan --interval 0.1 > "$2" && grep -q "Linux Performance Doctor" "$2"' \
    _ "$PYTHON" "$TMP/report.txt"

run_check "CLI JSON scan" \
    bash -c '"$1" -m linux_performance_doctor.cli scan --json --interval 0.1 > "$2"' \
    _ "$PYTHON" "$TMP/report.json"

run_check "JSON structure" \
    "$PYTHON" -c '
import json, sys

with open(sys.argv[1]) as f:
    data = json.load(f)

required = {
    "schema_version", "tool", "generated_at",
    "modules", "cpu", "memory", "filesystems",
    "io", "sensors", "services", "findings"
}

missing = required - data.keys()
assert not missing, f"Missing fields: {sorted(missing)}"
assert isinstance(data["findings"], list)
assert isinstance(data["modules"], dict)
print("Schema:", data["schema_version"])
print("Modules:", len(data["modules"]))
print("Findings:", len(data["findings"]))
' "$TMP/report.json"

run_check "CLI rejects invalid interval" \
    bash -c '
if "$1" -m linux_performance_doctor.cli scan --interval 99 > /dev/null 2> "$2"; then
    exit 1
fi
grep -q "interval must be between" "$2"
' _ "$PYTHON" "$TMP/invalid.log"

run_check "Top-level package does not import GTK" \
    "$PYTHON" -c '
import sys
import linux_performance_doctor
import linux_performance_doctor.cli

assert "gi" not in sys.modules
assert "gi.repository" not in sys.modules
print("CLI imports without GTK.")
'

printf '\n====================================\n'
printf ' Results: %s passed / %s failed\n' "$PASS" "$FAIL"
printf '====================================\n'

if (( FAIL > 0 )); then
    exit 1
fi

printf '\nAll local verification checks passed.\n'
