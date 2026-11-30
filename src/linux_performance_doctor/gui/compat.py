"""Libadwaita typelib registration. Importing GTK modules pulls this in first.

GTK is an optional, lazy dependency: the CLI must stay importable on machines
without libadwaita, so nothing here is imported by the diagnostic engine.
"""
from __future__ import annotations


def have_gtk() -> bool:
    """True when Gtk 4.0 and Adw 1 typelibs can be required (import side-effect)."""
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        return True
    except (ImportError, ValueError):
        return False