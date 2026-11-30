"""Diagnostics page: findings grouped by severity with full evidence detail."""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import action_row, badge, group, scrolled, status_page


class DiagnosticsPage(Adw.Bin):
    __gtype_name__ = "LpDoctorDiagnosticsPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(scrolled(status_page("No findings yet",
                                            "Findings appear after a scan completes.",
                                            "org.gnome.TextEditor-symbolic")))

    def populate(self, snapshot: dict) -> None:
        groups = vm.diagnostics(snapshot)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        if not groups:
            box.append(status_page("All clear",
                                   "No configured diagnostic thresholds were exceeded.",
                                   "emblem-ok-symbolic"))
            self.set_child(scrolled(box))
            return

        for section in groups:
            container = group(section["label"],
                              f"{len(section['rows'])} finding(s) at this severity")
            for finding in section["rows"]:
                row = Adw.ExpanderRow(title=finding["title"],
                                      subtitle=f"{finding['evidence']} (threshold {finding['threshold']})")
                row.add_prefix(badge(finding["severity_label"], finding["severity_css"]))
                for field, value in (("Evidence", finding["evidence"]),
                                     ("Explanation", finding["explanation"]),
                                     ("Suggested action", finding["suggestion"]),
                                     ("Impact", finding["impact"]),
                                     ("Uncertainty", finding["uncertainty"])):
                    if value:
                        row.add_row(action_row(field, value))
                container.add(row)
            box.append(container)

        self.set_child(scrolled(box))