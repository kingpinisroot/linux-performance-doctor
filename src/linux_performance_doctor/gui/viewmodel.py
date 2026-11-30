"""Snapshot-to-display logic. Pure dicts, no GTK, so it is trivially testable.

Every page view renders one of these shapes verbatim. Missing data is never
invented: an unavailable collector becomes an explicit empty state carrying its
limitation strings.
"""
from __future__ import annotations
from typing import Any

SEVERITY_ORDER = ["warning", "unknown"]
SEVERITY_LABEL = {"warning": "Warning", "unknown": "Unknown"}
SEVERITY_CSS = {"warning": "warning", "unknown": "dim-label"}

# (key, label) shown on the dashboard as utilisation gauges.
DASHBOARD_GAUGES = [
    ("cpu_percent", "CPU"),
    ("memory_used_percent", "Memory"),
    ("swap_used_percent", "Swap"),
]


def _module_status(snapshot: dict[str, Any], name: str) -> str:
    module = snapshot.get("modules", {}).get(name, {})
    return module.get("status", "unavailable")


def _limitations(snapshot: dict[str, Any], *names: str) -> list[str]:
    out: list[str] = []
    for name in names:
        module = snapshot.get("modules", {}).get(name, {})
        out.extend(module.get("limitations") or [])
    return out


def _percent(value: Any) -> tuple[float, bool]:
    """Normalise a percent-like value; unavailable data yields (0.0, False)."""
    if isinstance(value, (int, float)):
        return max(0.0, min(100.0, float(value))), True
    return 0.0, False


def _bytes(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return "unavailable"
    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024.0:
            return f"{size:.1f} {unit}"
        size /= 1024.0
    return f"{size:.1f} PiB"


def _rate(value: Any) -> str:
    if isinstance(value, (int, float)):
        return f"{_bytes(value)}/s"
    return "unavailable"


def summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Health headline for the dashboard header: counts of open findings."""
    findings = snapshot.get("findings") or []
    warnings = sum(1 for f in findings if f.get("severity") == "warning")
    unknown = sum(1 for f in findings if f.get("severity") == "unknown")
    if warnings:
        health, detail = "Attention needed", f"{warnings} finding{'s' if warnings != 1 else ''}"
    elif unknown:
        health, detail = "Incomplete scan", f"{unknown} unavailable module{'s' if unknown != 1 else ''}"
    else:
        health, detail = "Healthy", "No configured thresholds exceeded"
    return {"title": health, "subtitle": detail, "generated_at": snapshot.get("generated_at", "")}


def dashboard(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Gauge rows + the most severe findings for the dashboard page."""
    memory = snapshot.get("memory", {})
    values = {
        "cpu_percent": snapshot.get("cpu", {}).get("cpu_percent"),
        "memory_used_percent": memory.get("memory_used_percent"),
        "swap_used_percent": memory.get("swap_used_percent"),
    }
    gauges = []
    for key, label in DASHBOARD_GAUGES:
        value, available = _percent(values[key])
        # gauges carry a raw 0-100 percent; `text` keeps the familiar percent readout.
        gauges.append({"label": label, "value": value,
                       "text": f"{value:.1f}%" if available else "unavailable"})
    findings = [f for f in snapshot.get("findings") or [] if f.get("severity") in SEVERITY_ORDER]
    return {"gauges": gauges, "findings": [finding_row(f) for f in findings[:5]],
            "limitations": _limitations(snapshot, "cpu", "processes", "memory_swap", "filesystems", "io", "sensors", "systemd_services")}


def finding_row(finding: dict[str, Any]) -> dict[str, Any]:
    """One finding rendered as label / badge / detail block."""
    severity = finding.get("severity", "unknown")
    return {
        "severity": severity,
        "severity_label": SEVERITY_LABEL.get(severity, severity.title()),
        "severity_css": SEVERITY_CSS.get(severity, "dim-label"),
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
                           "css": SEVERITY_CSS[severity], "rows": rows})
    return groups


def resources(snapshot: dict[str, Any]) -> dict[str, Any]:
    """CPU / memory / swap / filesystem / I/O / temperature sections."""
    cpu = snapshot.get("cpu", {})
    memory = snapshot.get("memory", {})
    cpu_value, cpu_available = _percent(cpu.get("cpu_percent"))
    mem_value, mem_available = _percent(memory.get("memory_used_percent"))
    swap_value, swap_available = _percent(memory.get("swap_used_percent"))
    gauges = [
        {"label": "CPU utilisation", "value": cpu_value, "text": f"{cpu_value:.1f}%" if cpu_available else "unavailable"},
        {"label": "Memory used", "value": mem_value, "text": f"{mem_value:.1f}%" if mem_available else "unavailable"},
        {"label": "Swap used", "value": swap_value, "text": f"{swap_value:.1f}%" if swap_available else "unavailable"},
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
        {"label": s.get("name", "sensor"), "text": f"{s.get('temperature_c', 0):.1f} °C"} for s in sensors
    ]
    filesystems = [
        {"title": fs.get("mountpoint", "?"), "subtitle": f"{fs.get('filesystem', '?')} on {fs.get('device', '?')}",
         "space": _percent_or_unavailable(fs.get("used_percent"), "space"),
         "inodes": _percent_or_unavailable(fs.get("inodes_used_percent"), "inodes"),
         "available": f"{_bytes(fs.get('available_bytes'))} free"}
        for fs in snapshot.get("filesystems", {}).get("filesystems") or []
    ]
    io_devices = snapshot.get("io", {}).get("devices")
    io_rows = [{"device": d.get("device", "?"),
                "read": _rate(d.get("read_bytes_per_second")),
                "write": _rate(d.get("write_bytes_per_second"))} for d in io_devices or []]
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
            "sections": sections,
            "limitations": _limitations(snapshot, "cpu", "processes", "memory_swap", "filesystems", "io", "sensors")}


def _percent_or_unavailable(value: Any, label: str) -> str:
    percent, available = _percent(value)
    return f"{label} {percent:.1f}%" if available else f"{label} unavailable"


def services(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Failed systemd units plus the collector's status and limitations."""
    module = snapshot.get("modules", {}).get("systemd_services", {})
    rows = [
        {"unit": s.get("unit", "?"), "description": s.get("description", ""),
         "state": " / ".join(filter(None, [s.get("load"), s.get("active"), s.get("sub")]))}
        for s in snapshot.get("services", {}).get("services") or []
    ]
    return {"status": module.get("status", "unavailable"), "rows": rows,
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


def report_text(snapshot: dict[str, Any]) -> str:
    """The CLI's human-readable report, reused verbatim so the format cannot drift."""
    from .. import cli
    return cli.report_text(snapshot)