#!/usr/bin/env python3
"""Verify that a built wheel ships every runtime resource.

The desktop frontend loads its stylesheet, brand assets and icon-theme files
from the installed package directory, not from the source tree. A wheel that
contains only ``.py`` modules installs cleanly but breaks the GUI at runtime,
so CI runs this check against the artifact produced by ``python -m build``.

Usage:
    python scripts/verify-wheel.py dist/*.whl
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

APP_ID = "io.github.kingpinisroot.LinuxPerformanceDoctor"
GUI = "linux_performance_doctor/gui"
METADATA_NAME = "linux-performance-doctor"

# Resources that must be present in every wheel. This mirrors
# [tool.setuptools.package-data] in pyproject.toml.
REQUIRED = (
    f"{GUI}/style.css",
    f"{GUI}/assets/lpd-icon.svg",
    f"{GUI}/assets/lpd-mark.svg",
    f"{GUI}/assets/lpd-icon-256.png",
    f"{GUI}/assets/lpd-mark-128.png",
    f"{GUI}/assets/lpd-mark-64.png",
    f"{GUI}/icons/hicolor/256x256/apps/{APP_ID}.png",
    f"{GUI}/icons/hicolor/scalable/apps/{APP_ID}.svg",
)


def _metadata(zf: zipfile.ZipFile, names: list[str]) -> dict[str, str]:
    """Return the wheel's core metadata headers."""
    path = next(
        (n for n in names if n.endswith(".dist-info/METADATA")), None)
    if path is None:
        return {}
    fields: dict[str, str] = {}
    for line in zf.read(path).decode("utf-8").splitlines():
        if not line.strip():
            break
        key, _, value = line.partition(":")
        if value:
            fields.setdefault(key.strip().lower(), value.strip())
    return fields


def check(wheel: Path) -> list[str]:
    """Return a list of problems; empty means the wheel is good."""
    problems: list[str] = []
    try:
        zf = zipfile.ZipFile(wheel)
    except (OSError, zipfile.BadZipFile) as exc:
        return [f"cannot open {wheel}: {exc}"]

    with zf:
        names = zf.namelist()
        present = set(names)

        for required in REQUIRED:
            if required not in present:
                problems.append(f"missing resource: {required}")

        for name in names:
            if name.endswith(".pyc") or name.endswith(".pyo"):
                problems.append(f"compiled bytecode in wheel: {name}")
            if "__pycache__" in name:
                problems.append(f"cache directory in wheel: {name}")

        # Catch truncated or placeholder assets, not just absent ones.
        if f"{GUI}/style.css" in present:
            if not zf.read(f"{GUI}/style.css").strip():
                problems.append("empty resource: style.css")
        for name in names:
            if not name.startswith(f"{GUI}/assets/") and not name.startswith(
                    f"{GUI}/icons/"):
                continue
            if name.endswith(".png") and not zf.read(name).startswith(
                    b"\x89PNG\r\n\x1a\n"):
                problems.append(f"not a PNG: {name}")
            if name.endswith(".svg") and b"<svg" not in zf.read(name)[:4096]:
                problems.append(f"not an SVG: {name}")

        fields = _metadata(zf, names)
        if fields.get("name") != METADATA_NAME:
            problems.append(
                f"metadata Name is {fields.get('name')!r}, "
                f"expected {METADATA_NAME!r}")
        if not fields.get("version"):
            problems.append("metadata Version is missing")
        if not any(n.endswith("dist-info/licenses/LICENSE") for n in names):
            problems.append("wheel does not contain the LICENSE file")

        print(f"{wheel.name}: {len(names)} files, "
              f"version {fields.get('version', '?')}")
        for required in REQUIRED:
            mark = "ok  " if required in present else "MISS"
            print(f"  [{mark}] {required}")

    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheels", nargs="+", type=Path,
                        help="wheel file(s) to inspect")
    args = parser.parse_args(argv)

    problems: list[str] = []
    for wheel in args.wheels:
        if wheel.suffix != ".whl":
            problems.append(f"not a wheel: {wheel}")
            continue
        problems.extend(check(wheel))

    if problems:
        print("\nWheel verification failed:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print("\nWheel verification passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
