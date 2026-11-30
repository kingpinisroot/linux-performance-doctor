"""Services page: make problematic systemd units easy to identify and inspect.

The collector reports failed service units only. Every failed unit expands to
its load/active/substate breakdown and a pointer to manual inspection; the
app itself stays strictly read-only, so no service-management actions are
offered anywhere on this page.
"""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import (action_row, badge, caption, group, page_box, scrolled,
                       status_page, clamped)


class ServicesPage(Adw.Bin):
    __gtype_name__ = "LpDoctorServicesPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(status_page(
            "No service data yet",
            "Run a scan to query failed systemd service units.",
            "system-run-symbolic",
            action_label="Run scan", action_name="win.scan"))

    def populate(self, snapshot: dict) -> None:
        data = vm.services(snapshot)
        box = page_box()

        if data["status"] == "unavailable":
            box.append(status_page(
                "systemd unavailable",
                "The scan could not query failed service units on this system.",
                "system-run-symbolic"))
        elif data["rows"]:
            box.append(self._overview(data))
            failed = group("Failed services", "Units systemd reports as failed.")
            for row in data["rows"]:
                failed.add(self._unit_row(row))
            box.append(failed)
        else:
            box.append(status_page(
                "No failed services",
                "systemd did not report any failed service units in this scan.",
                "emblem-ok-symbolic"))
            box.append(self._overview(data))

        if data["limitations"]:
            limits = group("Limitations")
            for limitation in data["limitations"]:
                row = action_row(limitation)
                row.add_prefix(badge("partial", "neutral"))
                limits.add(row)
            box.append(limits)

        self.set_child(scrolled(clamped(box)))

    @staticmethod
    def _overview(data: dict) -> Adw.PreferencesGroup:
        overview = group("systemd status")
        row = action_row("Failed-unit collector", data["status_message"])
        row.add_prefix(badge(data["status_label"],
                             {"ok": "ok", "partial": "warning", "unavailable": "neutral"}.get(
                                 data["status"], "neutral")))
        overview.add(row)
        overview.add(caption(
            "The scan lists failed service units only; it never starts, stops "
            "or restarts anything."))
        return overview

    @staticmethod
    def _unit_row(row_data: dict) -> Adw.ExpanderRow:
        row = Adw.ExpanderRow(title=row_data["unit"], subtitle=row_data["description"])
        failed = row_data["active"].lower() == "failed"
        row.add_prefix(badge(row_data["active"], "error" if failed else "neutral"))
        row.add_row(action_row("Load state", row_data["load"]))
        row.add_row(action_row("Active state", row_data["active"]))
        row.add_row(action_row("Substate", row_data["sub"]))
        row.add_row(action_row("Inspect manually",
                               f"systemctl status {row_data['unit']} — run by you, not by this app"))
        return row
