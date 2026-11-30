"""Diagnostics page: investigation, not summarisation.

Findings are grouped by severity and every entry expands to its complete
record: measured evidence, threshold, explanation, suggested action, impact
and the engine's own uncertainty note. Nothing here duplicates the dashboard
beyond the severity counts used as a header.
"""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import (action_row, badge, caption, group, page_box, scrolled,
                       status_page, clamped)


class DiagnosticsPage(Adw.Bin):
    __gtype_name__ = "LpDoctorDiagnosticsPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(status_page(
            "No findings yet",
            "Findings appear after a scan completes.",
            "emblem-important-symbolic",
            action_label="Run scan", action_name="win.scan"))

    def populate(self, snapshot: dict) -> None:
        groups = vm.diagnostics(snapshot)
        counts = {"warning": 0, "unknown": 0}
        for finding in snapshot.get("findings") or []:
            severity = finding.get("severity")
            if severity in counts:
                counts[severity] += 1

        box = page_box()

        if not groups:
            box.append(status_page(
                "All clear",
                "No configured diagnostic thresholds were exceeded in this scan.",
                "emblem-ok-symbolic"))
            self.set_child(scrolled(clamped(box)))
            return

        overview = group("Overview",
                         "The diagnostic engine reports findings with evidence, "
                         "thresholds and a suggested action for each entry.")
        if counts["warning"]:
            row = action_row("Warnings", "Measured values above a configured threshold")
            row.add_prefix(badge(str(counts["warning"]), "warning"))
            overview.add(row)
        if counts["unknown"]:
            row = action_row("Incomplete data",
                             "Modules that could not be assessed in this scan")
            row.add_prefix(badge(str(counts["unknown"]), "neutral"))
            overview.add(row)
        box.append(overview)

        for section in groups:
            container = group(
                section["label"],
                f"{section['count']} finding{'s' if section['count'] != 1 else ''} at this severity")
            for finding in section["rows"]:
                container.add(self._finding_row(finding))
            box.append(container)

        box.append(caption(
            "Findings come from conservative, deterministic thresholds over one "
            "scan. A short sample cannot prove that a condition is persistent."))
        self.set_child(scrolled(clamped(box)))

    @staticmethod
    def _finding_row(finding: dict) -> Adw.ExpanderRow:
        subtitle = finding["evidence"]
        if finding["threshold"]:
            subtitle = f"{subtitle} · threshold {finding['threshold']}"
        row = Adw.ExpanderRow(title=finding["title"], subtitle=subtitle)
        row.add_prefix(badge(finding["severity_label"], finding["severity_css"]))
        for field, value in (
                ("Evidence", finding["evidence"]),
                ("Threshold", finding["threshold"]),
                ("Explanation", finding["explanation"]),
                ("Suggested action", finding["suggestion"]),
                ("Impact", finding["impact"]),
                ("Uncertainty", finding["uncertainty"])):
            if value:
                row.add_row(action_row(field, value))
        return row
