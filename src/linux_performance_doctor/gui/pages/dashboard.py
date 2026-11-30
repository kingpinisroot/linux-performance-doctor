"""Dashboard page: system health headline, utilisation gauges, top findings."""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import action_row, badge, gauge_row, group, scrolled, status_page


class DashboardPage(Adw.Bin):
    __gtype_name__ = "LpDoctorDashboardPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(scrolled(status_page("No scan yet",
                                            "Run a scan to collect a system snapshot.",
                                            "org.gnome.SystemMonitor-symbolic")))
        self._empty = True

    def populate(self, snapshot: dict) -> None:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        header = vm.summary(snapshot)
        headline = Adw.Bin()
        headline.set_child(action_row(header["title"], header["subtitle"], ""))
        box.append(headline)

        data = vm.dashboard(snapshot)
        gauges = group("Utilisation")
        for gauge in data["gauges"]:
            gauges.add(gauge_row(gauge["label"], gauge["value"], gauge["text"]))
        box.append(gauges)

        findings = group("Important findings",
                         "Findings above the configured diagnostic thresholds.")
        if data["findings"]:
            for finding in data["findings"]:
                row = Adw.ExpanderRow(title=finding["title"],
                                      subtitle=finding["evidence"])
                row.add_prefix(badge(finding["severity_label"], finding["severity_css"]))
                for field, value in (("Explanation", finding["explanation"]),
                                     ("Suggestion", finding["suggestion"]),
                                     ("Impact", finding["impact"]),
                                     ("Uncertainty", finding["uncertainty"])):
                    if value:
                        row.add_row(action_row(field, value))
                findings.add(row)
        else:
            findings.add(action_row("No configured thresholds were exceeded"))
        box.append(findings)

        if data["limitations"]:
            limits = group("Limitations", "Readings the scan could not fully collect.")
            for limitation in data["limitations"]:
                limits.add(action_row(limitation))
            box.append(limits)

        self.set_child(scrolled(box))
        self._empty = False

    @property
    def is_empty(self) -> bool:
        return self._empty