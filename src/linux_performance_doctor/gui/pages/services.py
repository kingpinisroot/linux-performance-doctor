"""Services page: failed systemd units reported by the scan."""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import action_row, badge, group, scrolled, status_page, table


class ServicesPage(Adw.Bin):
    __gtype_name__ = "LpDoctorServicesPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(scrolled(status_page("No service data yet",
                                            "Run a scan to query failed systemd units.",
                                            "system-run-symbolic")))

    def populate(self, snapshot: dict) -> None:
        data = vm.services(snapshot)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        state = group("systemd status")
        state.add(action_row("Collector status", value=data["status"]))
        box.append(state)

        if data["status"] == "unavailable":
            box.append(status_page("systemd unavailable",
                                   "The scan could not query failed service units.",
                                   "system-run-symbolic"))
        elif data["rows"]:
            failed = group("Failed services", "Units systemd reports as failed.")
            for row in data["rows"]:
                item = Adw.ActionRow(title=row["unit"], subtitle=row["description"])
                if row["state"]:
                    item.add_suffix(badge(row["state"], "warning"))
                failed.add(item)
            box.append(failed)
        else:
            box.append(status_page("No failed services",
                                   "systemd did not report any failed service units.",
                                   "emblem-ok-symbolic"))

        if data["limitations"]:
            limits = group("Limitations")
            for limitation in data["limitations"]:
                limits.add(action_row(limitation))
            box.append(limits)

        self.set_child(scrolled(box))