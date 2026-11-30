"""Dashboard, diagnostics, resources, services, and reports pages.

Each page is an ``Adw.Bin`` exposing ``populate(snapshot)`` and renders one
shape produced by ``gui.viewmodel``. Page modules import GTK directly; every
interpretation of the snapshot lives in the GTK-free view model so the
presentation logic stays testable without a display.
"""
