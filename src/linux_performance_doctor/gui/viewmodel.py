"""Snapshot-to-presentation transforms. Pure dicts, no GTK, so it is trivially
testable and shared by every page.

The view model is the only place that interprets a snapshot for display:
pages render these shapes verbatim and contain no diagnostic logic of their
own. Missing data is never invented — an unavailable collector becomes an
explicit empty state carrying its limitation strings, and utilisation bands
(``normal`` / ``elevated`` / ``critical``) are visual only; they never add or
remove findings.
"""
from __future__ import annotations

from typing import Any

from .format import (bytes_text as _bytes, percent_text, percent_value as _percent,
                     rate_text as _rate, timestamp_text, unit_text)

__all__ = [
    "SEVERITY_ORDER", "SEVERITY_LABEL", "SEVERITY_CSS", "DASHBOARD_GAUGES",
    "MODULE_LABELS", "summary", "health", "dashboard", "finding_row", "diagnostics",
    "resources", "services", "process_tables", "report_meta", "report_text",
    "timestamp_text",
]

SEVERITY_ORDER = ["warning", "unknown"]
SEVERITY_LABEL = {"warning": "Warning", "unknown": "Incomplete data"}
SEVERITY_CSS = {"warning": "warning", "unknown": "neutral"}

# (key, label) shown on the dashboard as utilisation gauges.
DASHBOARD_GAUGES = [
    ("cpu_percent", "CPU"),
    ("memory_used_percent", "Memory"),
    ("swap_used_percent", "Swap"),
]

# Scan modules in dashboard "data coverage" order, with human labels.
MODULE_LABELS: list[tuple[str, str]] = [
    ("cpu", "CPU"),
    ("processes", "Processes"),
    ("memory_swap", "Memory"),
    ("filesystems", "Filesystems"),
    ("io", "Disk I/O"),
    ("sensors", "Sensors"),
    ("systemd_services", "Services"),
]

MODULE_STATUS_ICON = {
    "ok": "emblem-ok-symbolic",
    "partial": "dialog-warning-symbolic",
    "unavailable": "action-unavailable-symbolic",
}

# Dashboard top-findings budget: summaries only, the rest lives in Diagnostics.
DASHBOARD_FINDINGS_LIMIT = 3

# Visual band thresholds per dashboard gauge; they mirror the diagnostic
# engine's thresholds so both pages colour the same reading identically.
GAUGE_THRESHOLDS: dict[str, tuple[float, float]] = {
    "cpu_percent": (90.0, 60.0),
    "memory_used_percent": (95.0, 60.0),
    "swap_used_percent": (90.0, 60.0),
}

HISTORY_NOTE = "Point-in-time snapshot — historical samples are not collected."


def _module_status(snapshot: dict[str, Any], name: str) -> str:
    module = snapshot.get("modules", {}).get(name, {})
    return module.get("status", "unavailable")


def _limitations(snapshot: dict[str, Any], *names: str) -> list[str]:
    out: list[str] = []
    for name in names:
        module = snapshot.get("modules", {}).get(name, {})
        out.extend(module.get("limitations") or [])
    return out


def _severity_counts(findings: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {"warning": 0, "unknown": 0}
    for finding in findings:
        severity = finding.get("severity")
        if severity in counts:
            counts[severity] += 1
    return counts


def _sorted_findings(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Warnings first, then incomplete-data entries, scan order preserved."""
    ordered: list[dict[str, Any]] = []
    for severity in SEVERITY_ORDER:
        ordered.extend(f for f in findings if f.get("severity") == severity)
    return ordered


def utilisation_state(value: Any, critical: float = 90.0, elevated: float = 60.0) -> str:
    """Visual band for a 0-100 percent value; mirrors no diagnostic threshold."""
    number, available = _percent(value)
    if not available:
        return "unknown"
    if number >= critical:
        return "critical"
    if number >= elevated:
        return "elevated"
    return "normal"


def _gauge(label: str, value: Any, critical: float = 90.0, elevated: float = 60.0) -> dict[str, Any]:
    number, available = _percent(value)
    return {
        "label": label,
        "value": number,
        "available": available,
        "text": f"{number:.1f}%" if available else "unavailable",
        "state": utilisation_state(value, critical=critical, elevated=elevated),
    }


def health(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Overall system health from findings only: attention > incomplete > healthy.

    An empty snapshot (nothing collected) is never "healthy": without module
    statuses there is nothing to base a healthy verdict on.
    """
    findings = snapshot.get("findings") or []
    counts = _severity_counts(findings)
    warnings, unknown = counts["warning"], counts["unknown"]
    if warnings:
        return {
            "status": "attention", "title": "Attention needed",
            "subtitle": f"{warnings} finding{'s' if warnings != 1 else ''} above configured thresholds",
            "icon": "dialog-warning-symbolic", "css": "attention", "warnings": warnings,
            "unknown": unknown,
        }
    if unknown:
        return {
            "status": "incomplete", "title": "Incomplete scan",
            "subtitle": f"{unknown} module{'s' if unknown != 1 else ''} reported incomplete data",
            "icon": "dialog-question-symbolic", "css": "incomplete", "warnings": warnings,
            "unknown": unknown,
        }
    if not snapshot.get("modules"):
        return {
            "status": "incomplete", "title": "Incomplete scan",
            "subtitle": "No scan data is available for this view",
            "icon": "dialog-question-symbolic", "css": "incomplete", "warnings": warnings,
            "unknown": unknown,
        }
    return {
        "status": "healthy", "title": "Healthy",
        "subtitle": "No configured thresholds were exceeded",
        "icon": "emblem-ok-symbolic", "css": "healthy", "warnings": warnings,
        "unknown": unknown,
    }


def summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Health headline for the dashboard header: counts of open findings."""
    headline = health(snapshot)
    return {
        "title": headline["title"],
        "subtitle": headline["subtitle"],
        "generated_at": snapshot.get("generated_at", ""),
        "status": headline["status"],
        "icon": headline["icon"],
        "css": headline["css"],
    }


def collectors(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-module collection status tiles for the dashboard."""
    tiles = []
    for key, label in MODULE_LABELS:
        status = _module_status(snapshot, key)
        tiles.append({
            "key": key,
            "label": label,
            "status": status,
            "status_label": {"ok": "OK", "partial": "Partial", "unavailable": "Unavailable"}[status],
            "icon": MODULE_STATUS_ICON.get(status, MODULE_STATUS_ICON["unavailable"]),
            "css": {"ok": "ok", "partial": "warning", "unavailable": "neutral"}.get(status, "neutral"),
            "limitations": snapshot.get("modules", {}).get(key, {}).get("limitations") or [],
        })
    return tiles


def temperature_overview(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Hottest readable sensor, or an explicit unavailable state."""
    sensors = snapshot.get("sensors", {}).get("sensors") or []
    readings = [s for s in sensors if isinstance(s.get("temperature_c"), (int, float))]
    if not readings:
        return {"available": False, "name": None, "value": None, "text": "unavailable", "state": "unknown"}
    hottest = max(readings, key=lambda s: s["temperature_c"])
    value = hottest["temperature_c"]
    return {
        "available": True,
        "name": hottest.get("name", "sensor"),
        "value": value,
        "text": unit_text(value, "°C"),
        "state": utilisation_state(value, critical=90.0, elevated=75.0),
    }


def storage_overview(snapshot: dict[str, Any]) -> dict[str, Any]:
    """The most-occupied measurable filesystem, or an explicit unavailable state."""
    filesystems = snapshot.get("filesystems", {}).get("filesystems") or []
    measurable = [fs for fs in filesystems if isinstance(fs.get("used_percent"), (int, float))]
    if not measurable:
        return {"available": False, "mountpoint": None, "value": 0.0, "text": "unavailable",
                "free_text": "unavailable", "state": "unknown"}
    worst = max(measurable, key=lambda fs: fs["used_percent"])
    value = worst["used_percent"]
    return {
        "available": True,
        "mountpoint": worst.get("mountpoint", "?"),
        "value": max(0.0, min(100.0, float(value))),
        "text": percent_text(value),
        "free_text": f"{_bytes(worst.get('available_bytes'))} free",
        "state": utilisation_state(value),
    }


def dashboard(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Gauge rows, concise findings and scan coverage for the dashboard page."""
    memory = snapshot.get("memory", {})
    values = {
        "cpu_percent": snapshot.get("cpu", {}).get("cpu_percent"),
        "memory_used_percent": memory.get("memory_used_percent"),
        "swap_used_percent": memory.get("swap_used_percent"),
    }
    gauges = [_gauge(label, values[key], *GAUGE_THRESHOLDS[key]) for key, label in DASHBOARD_GAUGES]
    ordered = _sorted_findings(snapshot.get("findings") or [])
    counts = _severity_counts(snapshot.get("findings") or [])
    return {
        "health": health(snapshot),
        "gauges": gauges,
        "findings": [finding_row(f) for f in ordered[:DASHBOARD_FINDINGS_LIMIT]],
        "findings_total": len(ordered),
        "warnings": counts["warning"],
        "unknowns": counts["unknown"],
        "collectors": collectors(snapshot),
        "temperature": temperature_overview(snapshot),
        "storage": storage_overview(snapshot),
        "generated_at_text": timestamp_text(snapshot.get("generated_at", "")),
        "interval_seconds": snapshot.get("sample_interval_seconds"),
        "limitations": _limitations(snapshot, "cpu", "processes", "memory_swap",
                                    "filesystems", "io", "sensors", "systemd_services"),
    }


def finding_row(finding: dict[str, Any]) -> dict[str, Any]:
    """One finding rendered as label / badge / detail block."""
    severity = finding.get("severity", "unknown")
    return {
        "severity": severity,
        "severity_label": SEVERITY_LABEL.get(severity, severity.title()),
        "severity_css": SEVERITY_CSS.get(severity, "neutral"),
        "title": finding.get("metric", "unknown"),
        "evidence": _evidence_text(finding.get("evidence")),
        "threshold": str(finding.get("threshold", "")),
        "explanation": finding.get("explanation", ""),
        "suggestion": finding.get("suggestion", ""),
        "impact": finding.get("impact", ""),
        "uncertainty": finding.get("uncertainty", ""),
    }


def _evidence_text(evidence: Any) -> str:
    if isinstance(evidence, dict):
        return ", ".join(f"{key}={value}" for key, value in evidence.items())
    return str(evidence)


def diagnostics(snapshot: dict[str, Any]) -> list[dict[str, Any]]:
    """Findings grouped by severity, warnings first, unknown last."""
    groups: list[dict[str, Any]] = []
    findings = snapshot.get("findings") or []
    for severity in SEVERITY_ORDER:
        rows = [finding_row(f) for f in findings if f.get("severity") == severity]
        if rows:
            groups.append({"severity": severity, "label": SEVERITY_LABEL[severity],
                           "css": SEVERITY_CSS[severity], "count": len(rows), "rows": rows})
    return groups


def resources(snapshot: dict[str, Any]) -> dict[str, Any]:
    """CPU / memory / swap / filesystem / I/O / temperature sections."""
    cpu = snapshot.get("cpu", {})
    memory = snapshot.get("memory", {})
    cpu_value, cpu_available = _percent(cpu.get("cpu_percent"))
    mem_value, mem_available = _percent(memory.get("memory_used_percent"))
    swap_value, swap_available = _percent(memory.get("swap_used_percent"))
    gauges = [
        {"label": "CPU utilisation", "value": cpu_value, "available": cpu_available,
         "text": f"{cpu_value:.1f}%" if cpu_available else "unavailable",
         "state": utilisation_state(cpu.get("cpu_percent"))},
        {"label": "Memory used", "value": mem_value, "available": mem_available,
         "text": f"{mem_value:.1f}%" if mem_available else "unavailable",
         "state": utilisation_state(memory.get("memory_used_percent"), critical=95.0)},
        {"label": "Swap used", "value": swap_value, "available": swap_available,
         "text": f"{swap_value:.1f}%" if swap_available else "unavailable",
         "state": utilisation_state(memory.get("swap_used_percent"))},
    ]
    details = [
        ("CPU sample window", f"{cpu.get('interval_seconds', 'unavailable')} s"),
        ("Processes sampled", str(cpu.get("process_count_sampled", "unavailable"))),
        ("Memory available", _bytes(memory.get("memory_available_bytes"))),
        ("Memory total", _bytes(memory.get("memory_total_bytes"))),
        ("Swap total", _bytes(memory.get("swap_total_bytes"))),
        ("Swap pages in / out", f"{memory.get('swap_pages_in', 'unavailable')} / {memory.get('swap_pages_out', 'unavailable')}"),
    ]
    sensors = snapshot.get("sensors", {}).get("sensors") or []
    temperatures = [
        {"label": s.get("name", "sensor"),
         "text": unit_text(s.get("temperature_c"), "°C"),
         "value": s.get("temperature_c"),
         "state": utilisation_state(s.get("temperature_c"), critical=90.0, elevated=75.0)}
        for s in sensors
    ]
    filesystems = []
    for fs in snapshot.get("filesystems", {}).get("filesystems") or []:
        used_percent, used_available = _percent(fs.get("used_percent"))
        inodes_percent, inodes_available = _percent(fs.get("inodes_used_percent"))
        filesystems.append({
            "title": fs.get("mountpoint", "?"),
            "subtitle": f"{fs.get('filesystem', '?')} on {fs.get('device', '?')}",
            "space": _percent_or_unavailable(fs.get("used_percent"), "space"),
            "inodes": _percent_or_unavailable(fs.get("inodes_used_percent"), "inodes"),
            "available": f"{_bytes(fs.get('available_bytes'))} free",
            "space_value": used_percent,
            "space_available": used_available,
            "space_state": utilisation_state(fs.get("used_percent")),
            "inodes_value": inodes_percent,
            "inodes_available": inodes_available,
            "inodes_text": percent_text(fs.get("inodes_used_percent")),
        })
    io_devices = snapshot.get("io", {}).get("devices")
    io_window = snapshot.get("io", {}).get("interval_seconds")
    io_rows = [{"device": d.get("device", "?"),
                "read": _rate(d.get("read_bytes_per_second")),
                "write": _rate(d.get("write_bytes_per_second")),
                "read_value": d.get("read_bytes_per_second"),
                "write_value": d.get("write_bytes_per_second")} for d in io_devices or []]
    sections = {
        "cpu": _module_status(snapshot, "cpu"),
        "processes": _module_status(snapshot, "processes"),
        "memory": "ok" if memory.get("memory_used_percent") is not None else "unavailable",
        "filesystems": _module_status(snapshot, "filesystems"),
        "io": _module_status(snapshot, "io"),
        "sensors": _module_status(snapshot, "sensors"),
    }
    return {"gauges": gauges, "details": details, "temperatures": temperatures,
            "filesystems": filesystems, "io": io_rows,
            "io_available": io_devices is not None,
            "io_window_seconds": io_window,
            "sections": sections,
            "history_note": HISTORY_NOTE,
            "limitations": _limitations(snapshot, "cpu", "processes", "memory_swap",
                                        "filesystems", "io", "sensors")}


def _percent_or_unavailable(value: Any, label: str) -> str:
    percent, available = _percent(value)
    return f"{label} {percent:.1f}%" if available else f"{label} unavailable"


def services(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Failed systemd units plus the collector's status and limitations."""
    module = snapshot.get("modules", {}).get("systemd_services", {})
    status = module.get("status", "unavailable")
    rows = []
    for unit in snapshot.get("services", {}).get("services") or []:
        rows.append({
            "unit": unit.get("unit", "?"),
            "description": unit.get("description", ""),
            "load": unit.get("load") or "—",
            "active": unit.get("active") or "—",
            "sub": unit.get("sub") or "—",
            "state": " / ".join(filter(None, [unit.get("load"), unit.get("active"), unit.get("sub")])),
        })
    if status == "unavailable":
        status_message = "systemd failed-unit data is unavailable"
    elif rows:
        status_message = f"systemd reports {len(rows)} failed unit{'s' if len(rows) != 1 else ''}"
    else:
        status_message = "systemd reports no failed service units"
    return {"status": status, "status_label": {"ok": "OK", "partial": "Partial",
                                               "unavailable": "Unavailable"}.get(status, status),
            "status_message": status_message,
            "count": len(rows), "rows": rows,
            "limitations": _limitations(snapshot, "systemd_services")}


def process_tables(snapshot: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    """Top processes by CPU and by resident memory for the resources page."""
    by_cpu = [{"pid": str(p.get("pid", "?")), "name": p.get("name", "?"),
               "cpu": f"{p.get('cpu_percent_one_core', 0):.1f}%", "rss": _bytes(p.get("rss_bytes"))}
              for p in snapshot.get("cpu", {}).get("processes_by_cpu") or []]
    by_rss = [{"pid": str(p.get("pid", "?")), "name": p.get("name", "?"),
               "cpu": "—", "rss": _bytes(p.get("rss_bytes"))}
              for p in snapshot.get("cpu", {}).get("processes_by_rss") or []]
    return {"by_cpu": by_cpu, "by_rss": by_rss}


def report_meta(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Snapshot identity and coverage for the reports page."""
    modules = snapshot.get("modules", {})
    module_rows = [{"name": name, "label": label, "status": _module_status(snapshot, name)}
                   for name, label in MODULE_LABELS]
    ok_count = sum(1 for row in module_rows if row["status"] == "ok")
    findings = snapshot.get("findings") or []
    counts = _severity_counts(findings)
    tool = snapshot.get("tool", {}) or {}
    return {
        "generated_at": snapshot.get("generated_at", ""),
        "generated_at_text": timestamp_text(snapshot.get("generated_at", "")),
        "schema_version": str(snapshot.get("schema_version", "unavailable")),
        "tool_name": tool.get("name", "Linux Performance Doctor"),
        "tool_version": str(tool.get("version", "unavailable")),
        "interval_seconds": snapshot.get("sample_interval_seconds"),
        "module_rows": module_rows,
        "modules_total": len(module_rows),
        "modules_ok": ok_count,
        "findings_total": len(findings),
        "warnings": counts["warning"],
        "unknowns": counts["unknown"],
    }


def report_text(snapshot: dict[str, Any]) -> str:
    """The CLI's human-readable report, reused verbatim so the format cannot drift.

    Snapshots that never came from a full scan (missing required sections) get
    an explicit explanation instead of a renderer crash.
    """
    from .. import cli
    required = ("generated_at", "cpu", "memory", "filesystems", "io", "sensors",
                "services", "modules", "findings")
    missing = [key for key in required if key not in snapshot]
    if missing:
        return ("Report unavailable — this snapshot is missing: "
                + ", ".join(sorted(missing))
                + ". Run a new scan to produce a complete report.")
    return cli.report_text(snapshot)
