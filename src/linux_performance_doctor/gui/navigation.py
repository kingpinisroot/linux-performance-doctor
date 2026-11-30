"""Sidebar section registry.

Pure, GTK-free and unit-testable: the window maps a selection position to a
section through this module, so navigation behaviour can be pinned by tests
that never instantiate widgets. The section order is the product's
information architecture: health first, investigation second, raw resources,
services, then reports.
"""
from __future__ import annotations

from dataclasses import dataclass

__all__ = ["Section", "SECTIONS", "section_count", "section_at", "index_of", "labels"]


@dataclass(frozen=True)
class Section:
    """One sidebar entry and its identity across the window."""

    key: str          # Gtk.Stack child name and action target
    title: str        # header bar title
    icon_name: str    # Adwaita icon theme name


SECTIONS: tuple[Section, ...] = (
    Section("dashboard", "Dashboard", "org.gnome.SystemMonitor-symbolic"),
    Section("diagnostics", "Diagnostics", "emblem-important-symbolic"),
    Section("resources", "System Resources", "preferences-system-symbolic"),
    Section("services", "Services", "system-run-symbolic"),
    Section("reports", "Reports", "document-save-symbolic"),
)


def section_count() -> int:
    return len(SECTIONS)


def section_at(position: int) -> Section | None:
    """Section for a sidebar position, or ``None`` when out of range."""
    if isinstance(position, bool) or not isinstance(position, int):
        return None
    if 0 <= position < len(SECTIONS):
        return SECTIONS[position]
    return None


def index_of(key: str) -> int | None:
    """Sidebar position for a section key, or ``None`` when unknown."""
    for position, section in enumerate(SECTIONS):
        if section.key == key:
            return position
    return None


def labels() -> list[str]:
    """Sidebar row labels in display order."""
    return [section.title for section in SECTIONS]
