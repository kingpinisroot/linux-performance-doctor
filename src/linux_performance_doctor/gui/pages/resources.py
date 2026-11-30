"""System Resources page: resource analysis, deliberately distinct from the
dashboard's summary role.

Each collector gets its own section: gauges plus the numeric readings behind
them, process tables, per-filesystem capacity bars, I/O rates and sensors.
Current measurements are labelled as such; the snapshot carries no history,
so no time-series is ever fabricated — the page says so explicitly.
"""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import (action_row, badge, caption, gauge_row, group, heading,
                       page_box, scrolled, state_css, status_page, table_card, clamped)


class ResourcesPage(Adw.Bin):
    __gtype_name__ = "LpDoctorResourcesPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(status_page(
            "No resources sampled yet",
            "Run a scan to sample system resources.",
            "preferences-system-symbolic",
            action_label="Run scan", action_name="win.scan"))

    def populate(self, snapshot: dict) -> None:
        data = vm.resources(snapshot)
        processes = vm.process_tables(snapshot)
        box = page_box()
        box.append(caption(data["history_note"]))

        box.append(self._cpu(data, processes))
        box.append(self._memory(data))
        box.append(self._process_memory(processes, data))
        box.append(self._filesystems(data))
        box.append(self._io(data))
        box.append(self._temperatures(data))
        box.append(self._limitations(data))

        self.set_child(scrolled(clamped(box, maximum=980)))

    # -- sections -----------------------------------------------------------
    def _cpu(self, data: dict, processes: dict) -> Adw.PreferencesGroup:
        cpu = group("CPU", "Busy share of total CPU time over the sampling window.")
        gauge = data["gauges"][0]
        cpu.add(gauge_row(gauge["label"], gauge["value"], gauge["text"],
                          available=gauge["available"], state=gauge["state"]))
        cpu.add(action_row("Sample window", value=f"{data['details'][0][1]}"))
        cpu.add(action_row("Processes sampled", value=data["details"][1][1]))
        if processes["by_cpu"]:
            cpu.add(heading("Top processes by CPU (one-core percent)"))
            cpu.add(table_card(["PID", "Name", "CPU", "RSS"],
                               [[r["pid"], r["name"], r["cpu"], r["rss"]] for r in processes["by_cpu"]],
                               height=140))
        elif data["sections"]["processes"] == "unavailable":
            row = action_row("Process table unavailable",
                             "No process records were readable in this scan")
            row.add_prefix(badge("unavailable", "neutral"))
            cpu.add(row)
        return cpu

    def _memory(self, data: dict) -> Adw.PreferencesGroup:
        memory = group("Memory and swap", "Utilisation and swap capacity at snapshot time.")
        for gauge in data["gauges"][1:]:
            memory.add(gauge_row(gauge["label"], gauge["value"], gauge["text"],
                                 available=gauge["available"], state=gauge["state"]))
        for label, value in data["details"][2:]:
            memory.add(action_row(label, value=value))
        return memory

    def _process_memory(self, processes: dict, data: dict) -> Gtk.Widget:
        section = group("Processes by resident memory",
                        "Largest resident sets at snapshot time; RSS is a point-in-time reading.")
        if processes["by_rss"]:
            section.add(table_card(["PID", "Name", "RSS"],
                                   [[r["pid"], r["name"], r["rss"]] for r in processes["by_rss"]],
                                   height=140))
            return section
        section.add(action_row("No readable process records in this scan"))
        return section

    def _filesystems(self, data: dict) -> Adw.PreferencesGroup:
        filesystems = group("Filesystems",
                            "Local capacity and inodes; virtual mounts are excluded.")
        if not data["filesystems"]:
            row = action_row("No local filesystems were measurable")
            row.add_prefix(badge("unavailable", "neutral"))
            filesystems.add(row)
            return filesystems
        for fs in data["filesystems"]:
            if not fs["space_available"]:
                row = action_row(fs["title"], f"{fs['subtitle']} · space unavailable")
                row.add_prefix(badge("unavailable", "neutral"))
                filesystems.add(row)
                continue
            row = Adw.ExpanderRow(title=fs["title"],
                                  subtitle=f"{fs['subtitle']} · {fs['available']}")
            row.add_prefix(_fs_bar(fs))
            row.add_suffix(badge(fs["space"].replace("space ", ""), state_css(fs["space_state"])))
            row.add_row(action_row("Space used", fs["space"]))
            row.add_row(action_row("Inodes used", fs["inodes"]))
            row.add_row(action_row("Available", fs["available"]))
            filesystems.add(row)
        return filesystems

    def _io(self, data: dict) -> Adw.PreferencesGroup:
        window = data.get("io_window_seconds")
        io = group("Disk I/O",
                   f"Counter deltas over the {window} s I/O sampling window."
                   if isinstance(window, (int, float)) else "Counter deltas over the I/O sampling window.")
        if data["io_available"] and data["io"]:
            io.add(table_card(["Device", "Read", "Write"],
                              [[d["device"], d["read"], d["write"]] for d in data["io"]],
                              height=120))
        elif data["io_available"]:
            io.add(action_row("No comparable block-device counters in this scan"))
        else:
            row = action_row("Disk I/O was unavailable in this scan")
            row.add_prefix(badge("unavailable", "neutral"))
            io.add(row)
        return io

    def _temperatures(self, data: dict) -> Adw.PreferencesGroup:
        temps = group("Temperatures", "Thermal-zone and hwmon readings at snapshot time.")
        if not data["temperatures"]:
            row = action_row("No readable sensors were reported")
            row.add_prefix(badge("unavailable", "neutral"))
            temps.add(row)
            return temps
        for sensor in data["temperatures"]:
            row = action_row(sensor["label"], value=sensor["text"])
            if sensor["state"] == "critical":
                row.add_prefix(badge("hot", "error"))
            elif sensor["state"] == "elevated":
                row.add_prefix(badge("warm", "warning"))
            temps.add(row)
        return temps

    def _limitations(self, data: dict) -> Gtk.Widget:
        if not data["limitations"]:
            return Adw.Bin()
        limits = group("Limitations", "What this scan could not fully collect.")
        for limitation in data["limitations"]:
            row = action_row(limitation)
            row.add_prefix(badge("partial", "neutral"))
            limits.add(row)
        return limits


def _fs_bar(fs: dict) -> Gtk.LevelBar:
    """Compact capacity bar used as an expander prefix."""
    bar = Gtk.LevelBar(min_value=0.0, max_value=1.0, value=fs["space_value"] / 100.0)
    bar.add_offset_value("elevated", 0.60)
    bar.add_offset_value("critical", 0.90)
    bar.set_size_request(120, -1)
    bar.add_css_class("util-bar")
    bar.add_css_class(fs["space_state"] if fs["space_state"] in ("elevated", "critical") else "calm")
    return bar

