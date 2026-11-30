"""GTK4/Libadwaita desktop frontend for Linux Performance Doctor.

The package imports no GTK at module scope; ``compat.have_gtk`` and the page
modules guard GTK access so the CLI and CI keep working without libadwaita.
"""
from __future__ import annotations

from .compat import have_gtk

__all__ = ["have_gtk"]