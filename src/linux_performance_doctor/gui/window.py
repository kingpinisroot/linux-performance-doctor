"""Main window: sidebar navigation, scan wiring, and export actions.

GTK imports happen at module scope here; the app module only imports this file
after ``compat.have_gtk()`` confirms the typelibs are present.
"""
from __future__ import annotations
from pathlib import Path

from gi.repository import Gtk, Adw, Gdk, Gio, GLib

from .backend import ScanBridge
from .pages import dashboard as dashboard_mod
from .pages import diagnostics as diagnostics_mod
from .pages import resources as resources_mod
from .pages import services as services_mod
from .pages import reports as reports_mod

SECTIONS = [
    ("dashboard", "Dashboard", "org.gnome.SystemMonitor-symbolic"),
    ("diagnostics", "Diagnostics", "org.gnome.TextEditor-symbolic"),
    ("resources", "System Resources", "org.gnome.Settings-system-symbolic"),
    ("services", "Services", "system-run-symbolic"),
    ("reports", "Reports", "document-save-symbolic"),
]


def load_css() -> None:
    """Load the small UI stylesheet; missing file is not fatal."""
    css_path = Path(__file__).parent / "style.css"
    if not css_path.exists():
        return
    provider = Gtk.CssProvider()
    provider.load_from_path(str(css_path))
    display = Gdk.Display.get_default()
    if display is not None:
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


class MainWindow(Adw.ApplicationWindow):
    __gtype_name__ = "LpDoctorMainWindow"

    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app)
        self.app = app
        self.bridge = ScanBridge()
        self.snapshot: dict | None = None
        self.pages: dict[str, object] = {}

        self.set_title("Linux Performance Doctor")
        self.set_default_size(1100, 720)
        self.set_size_request(360, 480)

        load_css()
        self._build_layout()
        self._install_actions()

    # -- layout ------------------------------------------------------------
    def _build_layout(self) -> None:
        self.split = Adw.NavigationSplitView()
        self.split.set_sidebar(self._build_sidebar())
        self.split.set_content(self._build_content())

        breakpoint = Adw.Breakpoint()
        breakpoint.set_condition(Adw.BreakpointCondition.parse("max-width: 640px"))
        breakpoint.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(breakpoint)

        self.set_content(self.split)

    def _build_sidebar(self) -> Adw.NavigationPage:
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        header.set_title_widget(Gtk.Label(label="Linux Performance Doctor"))
        header.add_css_class("flat")
        toolbar.add_top_bar(header)

        selection = Gtk.SingleSelection(model=Gtk.StringList.new([label for _, label, _ in SECTIONS]))
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._on_row_setup)
        factory.connect("bind", self._on_row_bind)
        list_view = Gtk.ListView(model=selection, factory=factory)
        list_view.add_css_class("navigation-sidebar")
        list_view.set_vexpand(True)
        selection.connect("notify::selected", self._on_selection_changed)

        scan_button = Gtk.Button(label="Run scan")
        scan_button.add_css_class("suggested-action")
        scan_button.add_css_class("pill")
        scan_button.connect("clicked", self._on_scan)
        self._scan_button = scan_button

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(6)
        content.set_margin_bottom(12)
        content.set_margin_start(6)
        content.set_margin_end(6)
        content.append(list_view)
        content.append(scan_button)

        page = Adw.NavigationPage(child=toolbar)
        page.set_child(content)
        page.set_tag("sidebar")
        self.sidebar_selection = selection
        return page

    def _on_row_setup(self, _factory: object, list_item: Gtk.ListItem) -> None:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        icon = Gtk.Image()
        label = Gtk.Label(xalign=0.0)
        row.append(icon)
        row.append(label)
        list_item.set_child(row)

    def _on_row_bind(self, _factory: object, list_item: Gtk.ListItem) -> None:
        index = list_item.get_position()
        child = list_item.get_child()
        if child is None or index >= len(SECTIONS):
            return
        _key, label, icon_name = SECTIONS[index]
        icon, label_widget = child.get_first_child(), child.get_last_child()
        if icon is not None:
            icon.set_from_icon_name(icon_name)
        if label_widget is not None:
            label_widget.set_text(label)

    def _build_content(self) -> Adw.NavigationPage:
        self.stack = Gtk.Stack()
        self.stack.set_vhomogeneous(False)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.pages = {
            "dashboard": dashboard_mod.DashboardPage(),
            "diagnostics": diagnostics_mod.DiagnosticsPage(),
            "resources": resources_mod.ResourcesPage(),
            "services": services_mod.ServicesPage(),
            "reports": reports_mod.ReportsPage(),
        }
        for key, page in self.pages.items():
            self.stack.add_named(page, key)

        self.status = Gtk.Label(label="No scan run yet.")
        self.status.add_css_class("dim-label")
        self.status.add_css_class("caption")

        self.content_header = Adw.HeaderBar()
        self._header_label = Gtk.Label(label="Dashboard")
        self.content_header.set_title_widget(self._header_label)

        self._spinner = Gtk.Spinner()
        self._spinner.set_visible(False)
        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bottom.set_margin_top(6)
        bottom.set_margin_bottom(6)
        bottom.set_margin_start(12)
        bottom.set_margin_end(12)
        bottom.append(self.status)
        bottom.append(self._spinner)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.content_header)
        toolbar.add_bottom_bar(bottom)
        toolbar.set_content(self.stack)

        page = Adw.NavigationPage(child=toolbar)
        page.set_tag("content")
        return page

    # -- actions -----------------------------------------------------------
    def _install_actions(self) -> None:
        # install_action invokes handlers as (window, action_name, parameter).
        self.install_action("win.scan", None, self._on_scan)
        self.install_action("win.export-text", None, self._on_export_text)
        self.install_action("win.export-json", None, self._on_export_json)

    def _on_scan(self, *_args: object) -> None:
        self._set_status("Scanning… (CPU/process window, then I/O window)", busy=True)
        for page in self.pages.values():
            if hasattr(page, "set_sensitive"):
                page.set_sensitive(False)
        started = self.bridge.start(self._on_scan_success, self._on_scan_error)
        if not started:
            self._set_status("A scan is already running.", busy=True)

    def _on_selection_changed(
        self, selection: Gtk.SingleSelection, _pspec: object
    ) -> None:
        position = selection.get_selected()
        if position == Gtk.INVALID_LIST_POSITION or position >= len(SECTIONS):
            return

        key, label, _icon = SECTIONS[position]
        self.stack.set_visible_child_name(key)
        self._header_label.set_text(label)

        if self.split.get_collapsed():
            self.split.set_show_content(True)

    def _on_scan_success(self, snapshot: dict) -> None:
        self.snapshot = snapshot
        for page in self.pages.values():
            page.populate(snapshot)
        self._set_status(f"Snapshot collected at {snapshot.get('generated_at', '')}", busy=False)
        for page in self.pages.values():
            if hasattr(page, "set_sensitive"):
                page.set_sensitive(True)

    def _on_scan_error(self, message: str) -> None:
        self._set_status(f"Scan failed: {message}", busy=False)
        for page in self.pages.values():
            if hasattr(page, "set_sensitive"):
                page.set_sensitive(True)
        dialog = Adw.AlertDialog.new("Scan failed", message)
        dialog.add_response("ok", "OK")
        dialog.present()

    def _set_status(self, text: str, busy: bool) -> None:
        self.status.set_text(text)
        self._spinner.set_visible(busy)
        if busy:
            self._spinner.start()
        else:
            self._spinner.stop()
        self._scan_button.set_sensitive(not busy)

    # -- teardown ----------------------------------------------------------
    def do_close_request(self, *args: object) -> bool:
        # do_close_request runs before widgets are torn down, unlike do_destroy.
        self.bridge.shutdown()
        return False  # False lets the default handler close the window

    # -- export ------------------------------------------------------------
    def _on_export_text(self, _widget: object = None, _parameter: object = None) -> None:
        self._export("text")

    def _on_export_json(self, _widget: object = None, _parameter: object = None) -> None:
        self._export("json")

    def _export(self, kind: str) -> None:
        reports = self.pages["reports"]
        if self.snapshot is None:
            self._set_status("Run a scan before exporting a report.", busy=False)
            return
        content = reports.export_text(self.snapshot) if kind == "text" else reports.export_json(self.snapshot)
        dialog = Gtk.FileDialog()
        reports_mod.add_filters(dialog, kind)
        dialog.set_initial_name(f"lpdoctor-report.{kind}")
        dialog.save(self, None, self._on_save_response, (content, kind))

    def _on_save_response(self, dialog: Gtk.FileDialog, result: Gio.AsyncResult, user_data: tuple[str, str]) -> None:
        content, _kind = user_data
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return  # user cancelled
        except OSError as exc:
            self._set_status(f"Could not save report: {exc}", busy=False)
            return
        if file is None:
            return
        path = file.get_path()
        if not path:
            return
        try:
            Path(path).write_text(content, encoding="utf-8")
        except OSError as exc:
            self._set_status(f"Could not save report: {exc}", busy=False)
            return
        self._set_status(f"Report saved to {path}", busy=False)