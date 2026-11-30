"""Adw.Application entry point for the desktop frontend.

GTK is imported lazily so CLI-only hosts never need libadwaita; ``run()``
fails fast with a clear message if the system libraries are missing.
"""
from __future__ import annotations

import sys

from .compat import have_gtk

APP_ID = "io.github.kingpinisroot.LinuxPerformanceDoctor"


def run(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if not have_gtk():
        print("GTK4 and Libadwaita are required for the desktop frontend.",
              "Install the system packages listed in docs/architecture.md.",
              file=sys.stderr)
        return 3
    from gi.repository import Gtk, Adw, Gio
    from .window import MainWindow

    class Application(Adw.Application):
        __gtype_name__ = "LpDoctorApplication"

        def __init__(self) -> None:
            super().__init__(application_id=APP_ID,
                             flags=Gio.ApplicationFlags.NON_UNIQUE)
            self.window: MainWindow | None = None

        def do_startup(self) -> None:
            Gtk.Application.do_startup(self)
            Adw.init()
            # Window-scoped actions; accelerators apply to the focused window.
            self.set_accels_for_action("win.scan", ["<Primary>R", "F5"])
            self.set_accels_for_action("win.export-text", ["<Primary>S"])
            self.set_accels_for_action("win.export-json", ["<Primary><Shift>S"])

        def do_activate(self) -> None:
            if self.window is None:
                self.window = MainWindow(self)
            self.window.present()

    app = Application()
    return app.run(argv)


def main() -> int:
    return run()


if __name__ == "__main__":
    raise SystemExit(main())
