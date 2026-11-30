"""Main window: sidebar navigation, scan wiring, and export actions.

Layout contract (the previous revision broke this):
  * ``Adw.NavigationSplitView`` owns a sidebar page and a content page.
  * Each page is ``Adw.NavigationPage(child=Adw.ToolbarView)`` where the
    ToolbarView's top bar is that side's ``Adw.HeaderBar`` and its content
    holds the real widgets. A NavigationPage child must never be replaced
    after construction — doing so silently discarded the sidebar header bar
    and with it the native window controls.
  * Native window controls come from the header bars themselves: the content
    header always shows them; the sidebar header shows them only while the
    split is collapsed (narrow layout), so exactly one set is visible at a
    time.

GTK imports happen at module scope here; the app module only imports this
file after ``compat.have_gtk()`` confirms the typelibs are present.
"""
from __future__ import annotations

import time
from pathlib import Path

from gi.repository import Gtk, Adw, Gdk, Gio, GLib

from . import navigation
from .backend import ScanBridge
from . import viewmodel as vm
from .pages import dashboard as dashboard_mod
from .pages import diagnostics as diagnostics_mod
from .pages import resources as resources_mod
from .pages import services as services_mod
from .pages import reports as reports_mod

NARROW_BREAKPOINT = "max-width: 700px"

# libadwaita 1.7+ lets Adw.HeaderBar manage back navigation itself; on older
# Adwaita (e.g. Ubuntu 24.04's 1.5) the narrow layout needs an explicit one.
ADW_AUTO_BACK_BUTTON = (Adw.get_major_version() > 1 or Adw.get_minor_version() >= 7)


def load_css() -> None:
    """Load the app stylesheet; a missing file is not fatal."""
    css_path = Path(__file__).parent / "style.css"
    if not css_path.exists():
        return
    provider = Gtk.CssProvider()
    provider.load_from_file(Gio.File.new_for_path(str(css_path)))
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
        self._scan_started: float | None = None

        self.set_title("Linux Performance Doctor")
        self.set_default_size(1200, 780)
        self.set_size_request(360, 480)

        load_css()
        self._build_layout()
        self._install_actions()
        self.select_section(0)

    # -- layout ------------------------------------------------------------
    def _build_layout(self) -> None:
        self.split = Adw.NavigationSplitView()
        self.split.set_sidebar(self._build_sidebar())
        self.split.set_content(self._build_content())
        self.split.connect("notify::collapsed", self._on_collapsed_changed)
        self.split.connect("notify::show-content", self._on_collapsed_changed)

        breakpoint = Adw.Breakpoint()
        breakpoint.set_condition(Adw.BreakpointCondition.parse(NARROW_BREAKPOINT))
        breakpoint.add_setter(self.split, "collapsed", True)
        self.add_breakpoint(breakpoint)

        self.set_content(self.split)

    def _build_sidebar(self) -> Adw.NavigationPage:
        """Sidebar page: flat header bar, section list and the scan control.

        The ToolbarView is constructed with both its top bar and its content
        and is then used as the NavigationPage child exactly once.
        """
        self.sidebar_header = Adw.HeaderBar()
        self.sidebar_header.set_title_widget(
            Gtk.Label(label="Linux Performance Doctor"))
        self.sidebar_header.add_css_class("flat")
        # Wide layout shows window controls on the content header only; the
        # collapsed handler flips this on for the narrow layout. Adw.HeaderBar
        # exposes the buttons split into start/end sides.
        self.sidebar_header.set_show_start_title_buttons(False)
        self.sidebar_header.set_show_end_title_buttons(False)

        self.sidebar_selection = Gtk.SingleSelection(
            model=Gtk.StringList.new(navigation.labels()),
            autoselect=False)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._on_row_setup)
        factory.connect("bind", self._on_row_bind)
        list_view = Gtk.ListView(model=self.sidebar_selection, factory=factory)
        list_view.add_css_class("navigation-sidebar")
        list_view.set_vexpand(True)
        self.sidebar_selection.connect("notify::selected", self._on_selection_changed)

        self._scan_button = Gtk.Button()
        self._scan_button.set_child(
            Adw.ButtonContent(icon_name="system-run-symbolic", label="Run scan"))
        self._scan_button.add_css_class("suggested-action")
        self._scan_button.add_css_class("pill")
        self._scan_button.connect("clicked", self._on_scan)

        scan_hint = Gtk.Label(label="Read-only · no sudo · about 4 s")
        scan_hint.add_css_class("caption")
        scan_hint.add_css_class("dim-label")
        scan_hint.set_halign(Gtk.Align.CENTER)

        sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        sidebar_box.set_margin_top(6)
        sidebar_box.set_margin_bottom(12)
        sidebar_box.set_margin_start(6)
        sidebar_box.set_margin_end(6)
        sidebar_box.append(list_view)
        sidebar_box.append(self._scan_button)
        sidebar_box.append(scan_hint)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.sidebar_header)
        toolbar.set_content(sidebar_box)

        page = Adw.NavigationPage(child=toolbar)
        page.set_title("Linux Performance Doctor")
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
        section = navigation.section_at(index)
        if child is None or section is None:
            return
        icon, label_widget = child.get_first_child(), child.get_last_child()
        if icon is not None:
            icon.set_from_icon_name(section.icon_name)
        if label_widget is not None:
            label_widget.set_text(section.title)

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
        self.status.set_ellipsize(3)  # Pango.EllipsizeMode.END
        self.status.set_halign(Gtk.Align.START)

        self._spinner = Gtk.Spinner()
        self._spinner.set_visible(False)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bottom.set_margin_top(6)
        bottom.set_margin_bottom(6)
        bottom.set_margin_start(12)
        bottom.set_margin_end(12)
        bottom.append(self.status)
        bottom.append(self._spinner)

        self.content_header = Adw.HeaderBar()
        self._header_title = Adw.WindowTitle(title=navigation.SECTIONS[0].title,
                                             subtitle="No scan yet")
        self.content_header.set_title_widget(self._header_title)

        # Narrow layout only: back to the sidebar (when Adwaita does not
        # provide it) and a scan entry point.
        self._back_button: Gtk.Button | None = None
        if not ADW_AUTO_BACK_BUTTON:
            self._back_button = Gtk.Button()
            self._back_button.set_icon_name("sidebar-show-symbolic")
            self._back_button.add_css_class("flat")
            self._back_button.set_tooltip_text("Show sidebar")
            self._back_button.set_visible(False)
            self._back_button.connect("clicked", self._on_back_clicked)
            self.content_header.pack_start(self._back_button)

        self._header_scan_button = Gtk.Button()
        self._header_scan_button.set_child(
            Adw.ButtonContent(icon_name="system-run-symbolic", label="Scan"))
        self._header_scan_button.add_css_class("flat")
        self._header_scan_button.set_visible(False)
        self._header_scan_button.connect("clicked", self._on_scan)
        self.content_header.pack_end(self._header_scan_button)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.content_header)
        toolbar.add_bottom_bar(bottom)
        toolbar.set_content(self.stack)

        page = Adw.NavigationPage(child=toolbar)
        page.set_title("Linux Performance Doctor")
        return page

    # -- actions -----------------------------------------------------------
    def _install_actions(self) -> None:
        # install_action invokes handlers as (window, action_name, parameter).
        self.install_action("win.scan", None, self._on_scan)
        self.install_action("win.export-text", None, self._on_export_text)
        self.install_action("win.export-json", None, self._on_export_json)
        self.install_action("win.goto-section", "s", self._on_goto_section)

    # -- navigation --------------------------------------------------------
    def select_section(self, position: int) -> None:
        """Switch the visible page to the sidebar entry at `position`.

        Out-of-range and invalid positions are ignored instead of raising, so
        a stale selection can never crash the window.
        """
        section = navigation.section_at(position)
        if section is None:
            return
        self.stack.set_visible_child_name(section.key)
        self._header_title.set_title(section.title)
        if self.split.get_collapsed():
            self.split.set_show_content(True)
        if self.sidebar_selection.get_selected() != position:
            self.sidebar_selection.set_selected(position)

    def select_section_by_key(self, key: str) -> None:
        """Switch to a section by its stack child name; unknown keys are ignored."""
        position = navigation.index_of(key)
        if position is not None:
            self.select_section(position)

    def _on_selection_changed(
        self, selection: Gtk.SingleSelection, _pspec: object
    ) -> None:
        self.select_section(selection.get_selected())

    def _on_goto_section(self, _window: object, _action: object, parameter: object) -> None:
        if parameter is None:
            return
        self.select_section_by_key(parameter.unpack())

    def _on_collapsed_changed(self, split: Adw.NavigationSplitView, _pspec: object) -> None:
        # Runs on both `collapsed` and `show-content` changes so the narrow
        # layout's helpers always match the visible page.
        collapsed = split.get_collapsed()
        # Exactly one set of native window controls is visible at a time:
        # the sidebar header carries them only in the narrow layout.
        self.sidebar_header.set_show_start_title_buttons(collapsed)
        self.sidebar_header.set_show_end_title_buttons(collapsed)
        if self._back_button is not None:
            self._back_button.set_visible(collapsed and split.get_show_content())
        self._header_scan_button.set_visible(collapsed)

    def _on_back_clicked(self, _button: Gtk.Button) -> None:
        self.split.set_show_content(False)

    # -- scan --------------------------------------------------------------
    def _on_scan(self, *_args: object) -> None:
        if self.bridge.busy():
            self._set_status("A scan is already running.", busy=True)
            return
        self._scan_started = time.monotonic()
        self._set_status("Scanning — CPU/process window, then I/O window…", busy=True)
        self._header_title.set_subtitle("Scanning…")
        self.bridge.start(self._on_scan_success, self._on_scan_error)

    def _on_scan_success(self, snapshot: dict) -> None:
        self.snapshot = snapshot
        for page in self.pages.values():
            page.populate(snapshot)
        duration = (time.monotonic() - self._scan_started) if self._scan_started else None
        stamp = vm.timestamp_text(snapshot.get("generated_at", ""))
        took = f" in {duration:.1f} s" if duration is not None else ""
        self._set_status(f"Snapshot collected at {stamp}{took}", busy=False)
        self._header_title.set_subtitle(vm.health(snapshot)["title"])

    def _on_scan_error(self, message: str) -> None:
        self._set_status(f"Scan failed: {message}", busy=False)
        self._header_title.set_subtitle("Scan failed")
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
        self._header_scan_button.set_sensitive(not busy)

    # -- teardown ----------------------------------------------------------
    def do_close_request(self, *args: object) -> bool:
        # do_close_request runs before widgets are torn down, unlike do_destroy.
        self.bridge.shutdown()
        return False  # False lets the default handler close the window

    # -- export ------------------------------------------------------------
    # install_action invokes handlers as (widget, action_name, parameter);
    # *_args keeps them usable from menus, buttons and tests alike.
    def _on_export_text(self, *_args: object) -> None:
        self._export("text")

    def _on_export_json(self, *_args: object) -> None:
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
