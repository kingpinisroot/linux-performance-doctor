#!/usr/bin/env python3
"""Headless GUI smoke test for Linux Performance Doctor.

Drives the real ``MainWindow`` through a real ``cli.scan()`` on a virtual or
real display, capturing screenshots at every product state:

  empty dashboard -> scanning -> populated dashboard -> each of the five
  sections -> narrow (collapsed) sidebar and content -> forced-dark dashboard
  -> synthetic fully-loaded snapshot (every collector ok, failed service,
  hot sensor) so warning/diagnostic states can be reviewed even on hosts
  without such conditions.

Run through ``scripts/gui-smoke.sh`` (sets up Xvfb and the GTK environment).
Exit code is non-zero when any smoke assertion fails.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from linux_performance_doctor.gui import identity, navigation, viewmodel as vm  # noqa: E402
from linux_performance_doctor.gui import window as window_mod  # noqa: E402
from linux_performance_doctor.gui.window import MainWindow  # noqa: E402

APP_ID = "io.github.kingpinisroot.LinuxPerformanceDoctor.Smoke"

FAILURES: list[str] = []


def fail(message: str) -> None:
    FAILURES.append(message)
    print(f"[FAIL] {message}")


def check(condition: bool, message: str) -> None:
    if condition:
        print(f"[ok] {message}")
    else:
        fail(message)


class SmokeApplication(Adw.Application):
    """Adw.Application that presents the smoke window on activation."""

    def __init__(self, smoke: "Smoke") -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.NON_UNIQUE)
        self.smoke = smoke

    def do_activate(self) -> None:
        smoke = self.smoke
        smoke.win = MainWindow(self)
        smoke.win.present()
        smoke.win.select_section(0)
        GLib.timeout_add(600, smoke.s02_empty_shot)
        GLib.timeout_add_seconds(90, smoke.abort_watchdog)


class Smoke:
    def __init__(self, out_dir: Path) -> None:
        self.out_dir = out_dir
        self.win: MainWindow | None = None
        self.app: SmokeApplication | None = None

    # -- helpers ------------------------------------------------------------
    def shot(self, name: str) -> None:
        path = self.out_dir / f"{name}.png"
        geometry = os.environ.get("SMOKE_GEOMETRY", "1280x900")
        display = os.environ.get("DISPLAY", ":99")
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab",
             "-video_size", geometry, "-i", display, "-frames:v", "1",
             "-update", "1", str(path)],
            check=False, timeout=30)
        ok = path.exists() and path.stat().st_size > 1000
        check(ok, f"screenshot {name}")
        # Let the grab subprocess fully detach before the next UI step.
        context = GLib.main_context_default()
        while context.pending():
            context.iteration(False)

    def later(self, seconds: float, fn) -> None:
        GLib.timeout_add(int(seconds * 1000), fn)

    # -- schedule -----------------------------------------------------------
    def run(self) -> int:
        self.app = SmokeApplication(self)
        return self.app.run([])

    def abort_watchdog(self) -> bool:
        fail("smoke run exceeded 90 s; aborting")
        # (watchdog timeout is extended below via the scheduling helper)
        self.app.quit()
        return False

    # -- steps --------------------------------------------------------------
    def s02_empty_shot(self) -> bool:
        self.shot("01-dashboard-empty")
        self.check_icons()
        win = self.win
        check(win.sidebar_header.get_show_start_title_buttons() is False,
              "wide layout: sidebar header hides native window controls")
        check(win.content_header.get_show_end_title_buttons() is True,
              "wide layout: content header shows native window controls")
        check(win.stack.get_visible_child_name() == "dashboard",
              "initial section is the dashboard")
        # Kick off a real scan through the window action (as the button does).
        win.activate_action("win.scan", None)
        self.shot("02-scanning")
        self.later(0.2, self.s03_wait_scan)
        return False

    def s03_wait_scan(self) -> bool:
        if self.win.snapshot is None:
            if time.monotonic() > self._scan_deadline():
                fail("scan did not finish within 25 s")
                return self.finish()
            self.later(0.2, self.s03_wait_scan)
            return False
        win = self.win
        check(win.status.get_text().startswith("Snapshot collected"),
              f"status shows completion ({win.status.get_text()[:60]}…)")
        for key, page in win.pages.items():
            check(page.get_child() is not None, f"{key} page populated")
        self.later(0.3, self.s04_populated_shots)
        return False

    def _scan_deadline(self) -> float:
        if not hasattr(self, "_deadline"):
            self._deadline = time.monotonic() + 25.0
        return self._deadline

    def s04_populated_shots(self) -> bool:
        self.shot("03-dashboard-real-scan")
        self.win.select_section_by_key("diagnostics")
        self.later(0.3, self.s05_diagnostics_shot)
        return False

    def s05_diagnostics_shot(self) -> bool:
        self.shot("04-diagnostics-real-scan")
        self.win.select_section_by_key("resources")
        self.later(0.3, self.s06_resources_shot)
        return False

    def s06_resources_shot(self) -> bool:
        self.shot("05-resources-real-scan")
        self.win.select_section_by_key("services")
        self.later(0.3, self.s07_services_shot)
        return False

    def s07_services_shot(self) -> bool:
        self.shot("06-services-real-scan")
        self.win.select_section_by_key("reports")
        self.later(0.3, self.s08_reports_shot)
        return False

    def s08_reports_shot(self) -> bool:
        self.shot("07-reports-real-scan")
        self.win.set_default_size(520, 880)
        self.later(0.6, self.s09_narrow_wait)
        return False

    def s09_narrow_wait(self) -> bool:
        win = self.win
        check(win.split.get_collapsed(), "window below 700 px collapses the split")
        win.split.set_show_content(False)
        self.later(0.4, self.s10_narrow_sidebar_shot)
        return False

    def s10_narrow_sidebar_shot(self) -> bool:
        self.shot("08-narrow-sidebar")
        check(self.win.sidebar_header.get_show_end_title_buttons(),
              "narrow layout: sidebar header carries the window controls")
        self.win.select_section(1)  # reveals content pane
        self.later(0.4, self.s11_narrow_content_shot)
        return False

    def s11_narrow_content_shot(self) -> bool:
        self.shot("09-narrow-content")
        if self.win._back_button is not None:
            check(self.win._back_button.get_visible(),
                  "narrow layout: back button visible with content pane shown")
        else:
            check(_find_back_button(self.win.content_header),
                  "narrow layout: header bar provides a back button (Adw-managed)")
        self.win.set_default_size(1200, 780)
        self.later(0.5, self.s12_dark)
        return False

    def s12_dark(self) -> bool:
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self.win.select_section_by_key("dashboard")
        self.later(0.5, self.s13_dark_shot)
        return False

    def s13_dark_shot(self) -> bool:
        self.shot("10-dashboard-dark")
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
        self.later(0.3, self.s14_rich)
        return False

    def s14_rich(self) -> bool:
        """Populate with a fully-loaded synthetic snapshot (visual QA only)."""
        rich = rich_snapshot()
        self.win.snapshot = rich
        for key, page in self.win.pages.items():
            page.populate(rich)
        self.win.select_section_by_key("dashboard")
        self.later(0.4, self.s15_rich_dashboard)
        return False

    def s15_rich_dashboard(self) -> bool:
        self.shot("11-dashboard-rich")
        self.win.select_section_by_key("diagnostics")
        self.later(0.3, self.s16_rich_diagnostics)
        return False

    def s16_rich_diagnostics(self) -> bool:
        self.shot("12-diagnostics-rich")
        self.win.select_section_by_key("resources")
        self.later(0.3, self.s17_rich_resources)
        return False

    def s17_rich_resources(self) -> bool:
        self.shot("13-resources-rich")
        self.win.select_section_by_key("services")
        self.later(0.3, self.s18_rich_services)
        return False

    def s18_rich_services(self) -> bool:
        self.shot("14-services-rich")
        self.win.select_section_by_key("reports")
        self.later(0.3, self.s19_rich_reports)
        return False

    def s19_rich_reports(self) -> bool:
        self.shot("15-reports-rich")
        self.later(0.2, self.s20_window_ops)
        return False

    def s20_window_ops(self) -> bool:
        """Drive the appearance popover controls (functional path).

        Popover grabs need input focus, which bare Xvfb cannot provide, so
        the visual popup is skipped; the choice buttons themselves are
        activated exactly as a click would, exercising handler + persistence.
        """
        win = self.win
        win.select_section_by_key("reports")
        check(len(win._accent_buttons) == len(identity.ACCENTS),
              "popover exposes one accent control per palette")
        check(len(win._scheme_buttons) == 3,
              "popover exposes system/light/dark style controls")
        win._accent_buttons["teal"].set_active(True)
        check(identity.load_preferences().accent == "teal",
              "choosing an accent persists the preference")
        win._scheme_buttons["dark"].set_active(True)
        check(identity.load_preferences().scheme == "dark",
              "choosing a style persists the preference")
        win._accent_buttons[identity.DEFAULT_ACCENT].set_active(True)
        win._scheme_buttons["light"].set_active(True)
        check(identity.load_preferences().accent == identity.DEFAULT_ACCENT,
              "switching back to the default accent persists")
        self.later(0.3, self.s19c_maximize)
        return False

    def s19c_maximize(self) -> bool:
        win = self.win
        win.maximize()
        self.later(0.6, self.s21_maximized)
        return False

    def s21_maximized(self) -> bool:
        win = self.win
        if win.is_maximized():
            check(True, "maximize() takes effect on the window")
        else:
            # Xvfb runs without a window manager; maximize is handled by the
            # WM/compositor, so its absence here is environmental, not a bug.
            print("[skip] maximize needs a window manager (bare Xvfb has none)")
        self.shot("16-window-maximized")
        win.unmaximize()
        self.later(0.4, self.s22_unmaximized)
        return False

    def s22_unmaximized(self) -> bool:
        win = self.win
        check(not win.is_maximized(), "unmaximize() restores the window")
        win._save_window_state()
        prefs = identity.load_preferences()
        check(prefs.window_width >= 360 and prefs.window_height >= 480,
              f"window state persisted ({prefs.window_width}x{prefs.window_height})")
        # Appearance: switch to dark + teal accent via the window's own logic.
        win._apply_scheme("dark")
        window_mod.apply_accent("teal")
        win.select_section_by_key("dashboard")
        self.later(0.5, self.s23_accent_dark)
        return False

    def s23_accent_dark(self) -> bool:
        self.shot("17-dashboard-dark-teal-accent")
        window_mod.apply_accent(identity.DEFAULT_ACCENT)
        self.win._apply_scheme("light")
        self.later(0.3, self.finish)
        return False

    def finish(self) -> bool:
        print()
        if FAILURES:
            print(f"Smoke result: {len(FAILURES)} failure(s)")
        else:
            print("Smoke result: all checks passed")
        self.app.quit()
        return False

    # -- icon coverage --------------------------------------------------------
    def check_icons(self) -> None:
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is None:
            fail("no Gdk display for icon theme checks")
            return
        theme = Gtk.IconTheme.get_for_display(display)
        names = {section.icon_name for section in navigation.SECTIONS}
        names |= {"dialog-warning-symbolic", "dialog-question-symbolic",
                  "emblem-ok-symbolic", "action-unavailable-symbolic",
                  "system-run-symbolic", "sidebar-show-symbolic",
                  "bug-symbolic", "document-save-symbolic",
                  "color-rotate-symbolic"}
        missing = []
        for name in sorted(names):
            paintable = theme.lookup_icon(name, None, 16, 1,
                                          Gtk.TextDirection.NONE,
                                          Gtk.IconLookupFlags.FORCE_SYMBOLIC)
            if paintable is None or paintable.get_file() is None:
                missing.append(name)
        if missing:
            fail("missing icons: " + ", ".join(missing))
        else:
            print(f"[ok] all {len(names)} referenced icons resolve in the theme")


def _find_back_button(root, Gtk=None):
    """Locate an Adw-managed back button (internal widget) in the header."""
    child = root.get_first_child()
    while child is not None:
        if type(child).__gtype__.name == "AdwBackButton":
            return child
        found = _find_back_button(child)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def rich_snapshot() -> dict:
    """A complete synthetic snapshot exercising every presentation state."""
    data = json.loads(json.dumps({
        "schema_version": "1.1", "generated_at": _now_iso(),
        "sample_interval_seconds": 2.0,
        "tool": {"name": "Linux Performance Doctor", "version": "0.3.0"},
        "modules": {name: {"status": "ok", "limitations": []} for name in (
            "cpu", "processes", "memory_swap", "filesystems", "io", "sensors",
            "systemd_services")},
        "cpu": {"cpu_percent": 96.4, "interval_seconds": 2.0,
                "process_count_sampled": 214, "process_status": "ok",
                "process_limitations": [],
                "processes_by_cpu": [
                    {"pid": 1843, "name": "python3", "cpu_percent_one_core": 98.2, "rss_bytes": 412 * 1024**2},
                    {"pid": 912, "name": "chrome", "cpu_percent_one_core": 61.0, "rss_bytes": 980 * 1024**2},
                    {"pid": 77, "name": "Xwayland", "cpu_percent_one_core": 22.4, "rss_bytes": 180 * 1024**2}],
                "processes_by_rss": [
                    {"pid": 912, "name": "chrome", "rss_bytes": 980 * 1024**2},
                    {"pid": 1843, "name": "python3", "rss_bytes": 412 * 1024**2},
                    {"pid": 640, "name": "gnome-shell", "rss_bytes": 384 * 1024**2}]},
        "memory": {"memory_total_bytes": 32 * 1024**3, "memory_available_bytes": 2 * 1024**3,
                   "memory_used_percent": 93.6, "swap_total_bytes": 8 * 1024**3,
                   "swap_free_bytes": 6 * 1024**3, "swap_used_percent": 24.4,
                   "swap_pages_in": 12288, "swap_pages_out": 43008},
        "filesystems": {"status": "ok", "filesystems": [
            {"mountpoint": "/", "filesystem": "ext4", "device": "/dev/nvme0n1p2",
             "used_percent": 94.2, "inodes_used_percent": 61.0,
             "available_bytes": 21 * 1024**3, "inodes_available": 3_100_000},
            {"mountpoint": "/home", "filesystem": "btrfs", "device": "/dev/nvme0n1p3",
             "used_percent": 47.8, "inodes_used_percent": 12.0,
             "available_bytes": 190 * 1024**3, "inodes_available": 8_400_000}]},
        "io": {"status": "ok", "interval_seconds": 2.0, "devices": [
            {"device": "nvme0n1", "read_bytes_per_second": 412 * 1024**2,
             "write_bytes_per_second": 96 * 1024**2},
            {"device": "sda", "read_bytes_per_second": 2 * 1024**2,
             "write_bytes_per_second": 41 * 1024**2}], "limitations": []},
        "sensors": {"status": "ok", "sensors": [
            {"name": "coretemp Package id 0", "temperature_c": 94.0},
            {"name": "acpitz ACPI thermal zone", "temperature_c": 45.5},
            {"name": "nvme Composite", "temperature_c": 52.0}]},
        "services": {"status": "ok", "services": [
            {"unit": "plymouth-start.service", "load": "loaded", "active": "failed",
             "sub": "failed", "description": "Show Plymouth boot splash"},
            {"unit": "systemd-modules-load.service", "load": "loaded", "active": "failed",
             "sub": "failed", "description": "Load Kernel Modules"},
            {"unit": "docker.service", "load": "loaded", "active": "failed",
             "sub": "failed", "description": "Docker Application Container Engine"}]},
    }))
    from linux_performance_doctor import diagnose
    data["findings"] = diagnose.diagnose(data)
    return data


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def main() -> int:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/smoke-shots")
    out_dir.mkdir(parents=True, exist_ok=True)
    smoke = Smoke(out_dir)
    code = smoke.run()
    return 1 if FAILURES else (code or 0)


if __name__ == "__main__":
    raise SystemExit(main())
