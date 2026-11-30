"""Pure formatting helpers for the presentation layer.

Everything here must run on CLI-only hosts: no GTK imports and no dependency
on the GUI package. The view models re-export the underscore aliases that
older tests and callers rely on (``vm._bytes`` and friends).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

__all__ = [
    "bytes_text",
    "rate_text",
    "percent_value",
    "percent_text",
    "timestamp_text",
    "unit_text",
]


def bytes_text(value: Any) -> str:
    """Human-readable byte size; ``None``/garbage becomes ``unavailable``."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "unavailable"
    size = float(value)
    if size < 0:
        return "unavailable"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PiB"


def rate_text(value: Any) -> str:
    """Bytes-per-second readout."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "unavailable"
    return f"{bytes_text(value)}/s"


def percent_value(value: Any) -> tuple[float, bool]:
    """Normalise a percent-like value to 0..100; unavailable yields (0.0, False)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value != value or value in (float("inf"), float("-inf")):  # NaN/inf
            return 0.0, False
        return max(0.0, min(100.0, float(value))), True
    return 0.0, False


def percent_text(value: Any, digits: int = 1) -> str:
    """``91.0%`` or ``unavailable`` when the value is missing."""
    number, available = percent_value(value)
    return f"{number:.{digits}f}%" if available else "unavailable"


def unit_text(value: Any, unit: str, digits: int = 1) -> str:
    """``47.0 °C`` style readout with an explicit unavailable state."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{float(value):.{digits}f} {unit}"
    return "unavailable"


def timestamp_text(iso: Any) -> str:
    """ISO-8601 UTC timestamp rendered in the viewer's local time.

    Falls back to the raw string when parsing fails, so unexpected formats
    are still visible instead of disappearing.
    """
    if not isinstance(iso, str) or not iso:
        return "unavailable"
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone()
    return parsed.strftime("%Y-%m-%d %H:%M:%S")
