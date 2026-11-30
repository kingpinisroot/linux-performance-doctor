"""Reports page: human-readable text and JSON export of the current snapshot.

MVP scope only — exports write to a file the user picks; nothing is written
automatically. Snapshot persistence is deliberately out of scope.
"""
from __future__ import annotations
import json

from gi.repository import Gtk, Adw, Gio

from .. import viewmodel as vm
from ..widgets import action_row, group, scrolled, status_page

JSON_FILTERS = ("JSON", ["application/json"])
TEXT_FILTERS = ("Text", ["text/plain"])


class ReportsPage(Adw.Bin):
    __gtype_name__ = "LpDoctorReportsPage"

    def __init__(self) -> None:
        super().__init__()
        self._text: Gtk.TextView | None = None
        self.set_child(scrolled(status_page("No report yet",
                                            "Run a scan to produce an exportable report.",
                                            "document-save-symbolic")))

    def populate(self, snapshot: dict) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        header = group("Current report",
                       f"Generated {snapshot.get('generated_at', '')}")
        header.add(action_row("Sample windows", value=f"{snapshot.get('sample_interval_seconds', 'unavailable')} s"))
        menu = Gio.Menu()
        menu.append("Export text report…", "win.export-text")
        menu.append("Export JSON report…", "win.export-json")
        export = Gtk.MenuButton(label="Export…")
        export.set_menu_model(menu)
        export.add_css_class("flat")
        header.add(export)
        box.append(header)

        frame = Gtk.Frame()
        self._text = Gtk.TextView()
        self._text.set_editable(False)
        self._text.set_wrap_mode(Gtk.WrapMode.NONE)
        self._text.set_monospace(True)
        self._text.get_buffer().set_text(vm.report_text(snapshot))
        frame.set_child(self._text)
        container = Gtk.ScrolledWindow()
        container.set_child(frame)
        container.set_vexpand(True)
        container.set_min_content_height(260)
        box.append(container)

        self.set_child(scrolled(box))

    def export_text(self, snapshot: dict) -> str:
        return vm.report_text(snapshot)

    def export_json(self, snapshot: dict) -> str:
        return json.dumps(snapshot, indent=2, sort_keys=True)


def add_filters(dialog: Gtk.FileDialog, kind: str) -> None:
    name, mime = JSON_FILTERS if kind == "json" else TEXT_FILTERS
    filters = Gio.ListStore.new(Gtk.FileFilter)
    file_filter = Gtk.FileFilter()
    file_filter.set_name(name)
    file_filter.add_mime_type(mime)
    filters.append(file_filter)
    dialog.set_filters(filters)