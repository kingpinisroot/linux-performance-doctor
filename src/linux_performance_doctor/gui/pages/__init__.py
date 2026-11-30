"""Dashboard, diagnostics, resources, services, and reports pages.

Each page is an ``Adw.Bin`` exposing ``populate(snapshot)``. The base class
``Page`` supplies the GTK-free default so tests can skip pages whose widgets
are not available; page modules import GTK directly.
"""
from __future__ import annotations


class Page:
    """Minimal page contract. Pages are also Adw.Bin subclasses at runtime."""

    def populate(self, snapshot: dict) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


__all__ = ["Page"]