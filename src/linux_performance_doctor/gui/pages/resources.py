"""System resources page: CPU, memory, swap, filesystems, I/O, temperatures."""
from __future__ import annotations

from gi.repository import Gtk, Adw

from .. import viewmodel as vm
from ..widgets import action_row, gauge_row, group, scrolled, status_page, table


class ResourcesPage(Adw.Bin):
    __gtype_name__ = "LpDoctorResourcesPage"

    def __init__(self) -> None:
        super().__init__()
        self.set_child(scrolled(status_page("No resources sampled yet",
                                            "Run a scan to sample system resources.",
                                            "org.gnome.Settings-system-symbolic")))

    def populate(self, snapshot: dict) -> None:
        data = vm.resources(snapshot)
        processes = vm.process_tables(snapshot)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        box.set_margin_top(18)
        box.set_margin_bottom(24)
        box.set_margin_start(18)
        box.set_margin_end(18)

        utilisation = group("Utilisation")
        for gauge in data["gauges"]:
            utilisation.add(gauge_row(gauge["label"], gauge["value"], gauge["text"]))
        box.append(utilisation)

        memory = group("Memory and swap")
        for label, value in data["details"]:
            memory.add(action_row(label, value=value))
        box.append(memory)

        if data["temperatures"]:
            temps = group("Temperatures")
            for sensor in data["temperatures"]:
                temps.add(action_row(sensor["label"], value=sensor["text"]))
            box.append(temps)
        else:
            box.append(group("Temperatures", "No readable sensors were reported."))

        fs_group = group("Filesystems")
        if data["filesystems"]:
            for fs in data["filesystems"]:
                fs_group.add(action_row(fs["title"], fs["subtitle"],
                                        f"{fs['space']} · {fs['inodes']} · {fs['available']}"))
        else:
            fs_group.add(action_row("No local filesystems were measurable"))
        box.append(fs_group)

        io_group = group("Disk I/O", "Counter deltas over the I/O sampling window.")
        if data["io_available"] and data["io"]:
            for device in data["io"]:
                io_group.add(action_row(device["device"], value=f"read {device['read']} · write {device['write']}"))
        else:
            io_group.add(action_row("Disk I/O was unavailable in this scan"))
        box.append(io_group)

        process_group = group("Top processes")
        if processes["by_cpu"] or processes["by_rss"]:
            if processes["by_cpu"]:
                process_group.add(_table_block("By CPU", processes["by_cpu"]))
            if processes["by_rss"]:
                process_group.add(_table_block("By resident memory", processes["by_rss"]))
        else:
            process_group.add(action_row("Process sampling returned no readable entries"))
        box.append(process_group)

        if data["limitations"]:
            limits = group("Limitations")
            for limitation in data["limitations"]:
                limits.add(action_row(limitation))
            box.append(limits)

        self.set_child(scrolled(box))


def _table_block(title: str, rows: list[dict[str, str]]) -> Gtk.Widget:
    container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    label = Gtk.Label(label=title, xalign=0.0)
    label.add_css_class("heading")
    container.append(label)
    table_widget = table(["PID", "Name", "CPU", "RSS"],
                         [[r["pid"], r["name"], r["cpu"], r["rss"]] for r in rows])
    container.append(table_widget)
    return container