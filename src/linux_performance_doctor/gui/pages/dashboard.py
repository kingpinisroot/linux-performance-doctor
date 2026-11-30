"""Dashboard page: answers "what is happening right now, and does anything
need attention?" with a health headline, utilisation gauges, concise findings
summaries, data-coverage tiles and an explicit path into Diagnostics.

The dashboard summarises; the Diagnostics page investigates. Findings here
are capped summaries with a single action that opens the full detail.
"""
from __future__ import annotations

from gi.repository import GLib, Gtk, Adw

from .. import viewmodel as vm
from ..widgets import (action_row, badge, caption, coverage_grid, coverage_tile,
                       gauge_row, group, page_box, scrolled, stat_row, stat_tile,
                       status_hero, status_page, state_css, clamped)


class DashboardPage(Adw.Bin):
    __gtype_name__ = "LpDoctorDashboardPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(status_page(
            "No scan yet",
            "Run a scan to collect a read-only system snapshot.",
            "org.gnome.SystemMonitor-symbolic",
            action_label="Run scan", action_name="win.scan"))

    def populate(self, snapshot: dict) -> None:
        data = vm.dashboard(snapshot)
        box = page_box()

        box.append(self._hero(data))
        box.append(self._quick_stats(data))
        box.append(self._utilisation(data))
        box.append(self._storage_and_temperature(data))
        box.append(self._findings(data))
        box.append(self._coverage(data))
        box.append(self._limitations(data))

        self.set_child(scrolled(clamped(box)))

    # -- sections -----------------------------------------------------------
    def _hero(self, data: dict) -> Gtk.Widget:
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        column.append(status_hero(data["health"]))
        if data["generated_at_text"] not in ("unavailable", ""):
            stamp = f"Snapshot from {data['generated_at_text']} · sample window {data['interval_seconds']} s"
            stamp_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            stamp_row.append(caption(stamp))
            column.append(stamp_row)
        return column

    def _quick_stats(self, data: dict) -> Gtk.Widget:
        """At-a-glance readouts mirrored from the utilisation gauges."""
        tiles = [stat_tile(g["label"], g["text"], state=g["state"],
                           available=g["available"])
                 for g in data["gauges"]]
        return stat_row(tiles)

    def _utilisation(self, data: dict) -> Adw.PreferencesGroup:
        utilisation = group("Utilisation", "Averages over the scan's sampling windows.")
        for gauge in data["gauges"]:
            utilisation.add(gauge_row(gauge["label"], gauge["value"], gauge["text"],
                                      available=gauge["available"], state=gauge["state"]))
        return utilisation

    def _storage_and_temperature(self, data: dict) -> Adw.PreferencesGroup:
        storage = group("Storage and temperature")
        storage_row = data["storage"]
        temp_row = data["temperature"]
        if storage_row["available"]:
            row = Adw.ActionRow(
                title=f"Filesystem {storage_row['mountpoint']}",
                subtitle=f"Most occupied filesystem · {storage_row['free_text']}")
            row.add_prefix(badge(storage_row["text"], state_css(storage_row["state"])))
            storage.add(row)
        else:
            row = action_row("Filesystems", "No measurable local filesystem capacity in this scan")
            row.add_prefix(badge("unavailable", "neutral"))
            storage.add(row)
        if temp_row["available"]:
            temp = Adw.ActionRow(title=temp_row["name"],
                                 subtitle="Highest reported sensor reading")
            temp.add_prefix(badge(temp_row["text"], state_css(temp_row["state"])))
            storage.add(temp)
        else:
            temp = action_row("Temperatures", "No readable thermal sensors were found")
            temp.add_prefix(badge("unavailable", "neutral"))
            storage.add(temp)
        return storage

    def _findings(self, data: dict) -> Gtk.Widget:
        findings = group(
            "Needs attention",
            "Concise summaries only — full evidence and context live in Diagnostics.")
        if not data["findings"]:
            findings.add(action_row("No configured thresholds were exceeded",
                                    "All measured areas are within their thresholds."))
            if not data["unknowns"]:
                return findings
        for finding in data["findings"]:
            row = Adw.ExpanderRow(title=finding["title"], subtitle=finding["evidence"])
            row.add_prefix(badge(finding["severity_label"], finding["severity_css"]))
            for field, value in (("Threshold", finding["threshold"]),
                                 ("Explanation", finding["explanation"]),
                                 ("Suggestion", finding["suggestion"])):
                if value:
                    row.add_row(action_row(field, value))
            findings.add(row)
        if data["findings_total"] > len(data["findings"]) or data["unknowns"]:
            remaining = data["findings_total"] - len(data["findings"])
            extra = f"{remaining} more finding{'s' if remaining != 1 else ''}" if remaining > 0 else f"{data['unknowns']} incomplete-data finding{'s' if data['unknowns'] != 1 else ''}"
            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            footer.set_margin_top(4)
            label = caption(f"{extra} in Diagnostics.")
            footer.append(label)
            button = Gtk.Button()
            content = Adw.ButtonContent(icon_name="bug-symbolic", label="Open Diagnostics")
            button.set_child(content)
            button.add_css_class("flat")
            button.set_action_name("win.goto-section")
            button.set_action_target_value(GLib.Variant.new_string("diagnostics"))
            footer.append(button)
            findings.add(footer)
        return findings

    def _coverage(self, data: dict) -> Adw.PreferencesGroup:
        coverage = group("Data coverage",
                         "Which collectors returned complete readings in this scan.")
        tiles = [coverage_tile(t["label"], t["icon"], t["status_label"], t["css"])
                 for t in data["collectors"]]
        flow = coverage_grid(tiles)
        coverage.add(flow)
        return coverage

    def _limitations(self, data: dict) -> Gtk.Widget:
        if not data["limitations"]:
            return Adw.Bin()
        limits = group("Limitations", "What this scan could not fully collect.")
        for limitation in data["limitations"]:
            row = action_row(limitation)
            row.add_prefix(badge("partial", "neutral"))
            limits.add(row)
        return limits
