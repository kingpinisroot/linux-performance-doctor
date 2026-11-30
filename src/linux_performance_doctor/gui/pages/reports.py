"""Reports page: the snapshot as a first-class artefact.

Metadata and coverage first, export actions always reachable, and the full
text report (byte-identical to `lpdoctor scan`) below the fold in a
monospace preview. Exports write only where the user picks through
Gtk.FileDialog; nothing is written automatically.
"""
from __future__ import annotations

import json

from gi.repository import Gdk, Gtk, Adw, Gio

from .. import viewmodel as vm
from ..widgets import (action_row, badge, caption, group, page_box, scrolled,
                       status_page, clamped)

JSON_FILTERS = ("JSON", ["application/json"])
TEXT_FILTERS = ("Text", ["text/plain"])


class ReportsPage(Adw.Bin):
    __gtype_name__ = "LpDoctorReportsPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(status_page(
            "No report yet",
            "Run a scan to produce an exportable report.",
            "document-save-symbolic",
            action_label="Run scan", action_name="win.scan"))

    def populate(self, snapshot: dict) -> None:
        meta = vm.report_meta(snapshot)
        box = page_box()
        box.append(self._meta(meta))
        box.append(self._export_row(snapshot))
        box.append(self._preview(snapshot))
        self.set_child(scrolled(clamped(box)))

    # -- sections -----------------------------------------------------------
    @staticmethod
    def _meta(meta: dict) -> Adw.PreferencesGroup:
        meta_group = group("Snapshot", "Identity and coverage of the current scan.")
        meta_group.add(action_row("Generated", meta["generated_at_text"]))
        meta_group.add(action_row("Tool", f"{meta['tool_name']} {meta['tool_version']}"))
        meta_group.add(action_row("Schema version", value=meta["schema_version"]))
        interval = meta["interval_seconds"]
        meta_group.add(action_row("Sampling interval",
                                  "Each serial CPU/process and I/O window",
                                  value=f"{interval} s" if isinstance(interval, (int, float)) else "unavailable"))
        coverage = action_row("Collector coverage",
                              f"{meta['modules_ok']} of {meta['modules_total']} modules fully complete")
        coverage.add_prefix(badge(f"{meta['modules_ok']}/{meta['modules_total']}",
                                  "ok" if meta["modules_ok"] == meta["modules_total"] else "warning"))
        meta_group.add(coverage)
        findings = action_row("Findings",
                              f"{meta['warnings']} warning{'s' if meta['warnings'] != 1 else ''} · "
                              f"{meta['unknowns']} incomplete-data finding{'s' if meta['unknowns'] != 1 else ''}")
        findings.add_prefix(badge(str(meta["findings_total"]),
                                  "warning" if meta["warnings"] else "neutral"))
        meta_group.add(findings)
        return meta_group

    @staticmethod
    def _export_row(snapshot: dict) -> Adw.PreferencesGroup:
        export = group("Export", "Save a copy of the report; the app writes nothing on its own.")
        row = Adw.ActionRow(title="Save report as…",
                            subtitle="Text is identical to `lpdoctor scan`; JSON carries the full structured snapshot.")
        text_button = Gtk.Button(label="Text…")
        text_button.set_action_name("win.export-text")
        json_button = Gtk.Button(label="JSON…")
        json_button.set_action_name("win.export-json")
        row.add_suffix(text_button)
        row.add_suffix(json_button)
        export.add(row)
        copy_row = Adw.ActionRow(title="Copy report text",
                                 subtitle="Put the full text report on the clipboard.")
        copy_button = Gtk.Button(label="Copy")
        copy_button.add_css_class("flat")
        copy_button.connect("clicked", lambda _b: ReportsPage._copy_report(snapshot))
        copy_row.add_suffix(copy_button)
        export.add(copy_row)
        return export

    @staticmethod
    def _copy_report(snapshot: dict) -> None:
        display = Gdk.Display.get_default()
        if display is None:
            return
        clipboard = display.get_clipboard()
        clipboard.set_content(Gdk.ContentProvider.new_for_string(vm.report_text(snapshot)))

    @staticmethod
    def _preview(snapshot: dict) -> Adw.PreferencesGroup:
        preview = group("Report preview", "The exact text this app exports and the CLI prints.")
        frame = Gtk.Frame()
        text = Gtk.TextView()
        text.set_editable(False)
        text.set_wrap_mode(Gtk.WrapMode.NONE)
        text.set_monospace(True)
        text.set_left_margin(8)
        text.set_right_margin(8)
        text.set_top_margin(8)
        text.set_bottom_margin(8)
        text.set_cursor_visible(False)
        buffer = text.get_buffer()
        buffer.set_text(vm.report_text(snapshot))
        frame.set_child(text)
        frame.add_css_class("report-preview")
        container = Gtk.ScrolledWindow()
        container.set_child(frame)
        container.set_vexpand(True)
        container.set_min_content_height(300)
        container.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        preview.add(container)
        return preview

    # -- exports ------------------------------------------------------------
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
