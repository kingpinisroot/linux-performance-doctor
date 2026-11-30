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
from . import identity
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
    """Load the app stylesheet and accent overrides; missing files are not fatal."""
    display = Gdk.Display.get_default()
    if display is None:
        return
    css_path = Path(__file__).parent / "style.css"
    if css_path.exists():
        provider = Gtk.CssProvider()
        provider.load_from_file(Gio.File.new_for_path(str(css_path)))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    apply_accent(identity.DEFAULT_ACCENT)
    theme = Gtk.IconTheme.get_for_display(display)
    theme.add_search_path(str(identity.ICONS_DIR))


def apply_accent(accent_key: str) -> None:
    """Override Adwaita's accent named colours with the chosen palette."""
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(identity.accent_css(accent_key))
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)


class MainWindow(Adw.ApplicationWindow):
    __gtype_name__ = "LpDoctorMainWindow"

    def __init__(self, app: Adw.Application) -> None:
        super().__init__(application=app)
        self.app = app
        self.bridge = ScanBridge()
        self.snapshot: dict | None = None
        self.pages: dict[str, object] = {}
        self._scan_started: float | None = None

        self.set_title(identity.BRAND_NAME)
        self.set_default_size(identity.load_preferences().window_width,
                              identity.load_preferences().window_height)
        self.set_size_request(360, 480)
        self.set_default_icon_name(identity.APP_ID)

        load_css()
        self._apply_scheme(identity.load_preferences().scheme)
        self._build_layout()
        self._install_actions()
        self.select_section(0)
        if identity.load_preferences().maximized:
            self.maximize()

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
        """Sidebar page: brand block, section list and the scan control.

        The ToolbarView is constructed with both its top bar and its content
        and is then used as the NavigationPage child exactly once.
        """
        self.sidebar_header = Adw.HeaderBar()
        self.sidebar_header.set_title_widget(self._brand_widget(compact=True))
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
        page.set_title(identity.BRAND_NAME)
        return page

    def _brand_widget(self, compact: bool = False) -> Gtk.Widget:
        """The LPD brand block: pulse mark plus (optionally) product name.

        `compact` is the sidebar-header form (small mark + short name). The
        full block is available for future wider placements.
        """
        mark = Gtk.Image.new_from_file(str(identity.BRAND_MARK_ASSET))
        mark.set_pixel_size(24 if compact else 32)
        mark.add_css_class("brand-mark")
        mark.set_valign(Gtk.Align.CENTER)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.add_css_class("brand-box")
        box.append(mark)
        if compact:
            label = Gtk.Label(label=identity.BRAND_SHORT, xalign=0.0)
            label.add_css_class("brand-title")
            box.append(label)
        else:
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            title = Gtk.Label(label=identity.BRAND_NAME, xalign=0.0)
            title.add_css_class("brand-title")
            sub = Gtk.Label(label="System diagnostics", xalign=0.0)
            sub.add_css_class("brand-sub")
            column.append(title)
            column.append(sub)
            box.append(column)
        return box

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

        self.content_header.pack_end(self._appearance_button())

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.content_header)
        toolbar.add_bottom_bar(bottom)
        toolbar.set_content(self.stack)

        page = Adw.NavigationPage(child=toolbar)
        page.set_title(identity.BRAND_NAME)
        return page

    # -- appearance ----------------------------------------------------------
    def _appearance_button(self) -> Gtk.MenuButton:
        """Header control for the lightweight appearance preferences."""
        button = Gtk.MenuButton()
        button.set_icon_name("color-rotate-symbolic")
        button.add_css_class("flat")
        button.set_tooltip_text("Appearance")
        button.set_popover(self._appearance_popover())
        return button

    def _appearance_popover(self) -> Gtk.Popover:
        prefs = identity.load_preferences()
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.set_margin_top(12)
        panel.set_margin_bottom(12)
        panel.set_margin_start(12)
        panel.set_margin_end(12)

        panel.append(Gtk.Label(label="Style", xalign=0.0, halign=Gtk.Align.START))
        self._scheme_buttons = {}
        scheme_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                             spacing=6, homogeneous=True)
        for key, label in (("system", "System"), ("light", "Light"),
                           ("dark", "Dark")):
            b = Gtk.CheckButton(label=label)
            b.add_css_class("appearance-choice")
            if prefs.scheme == key:
                b.set_active(True)
            b.connect("toggled", self._on_scheme_toggled, key, scheme_row)
            scheme_row.append(b)
            self._scheme_buttons[key] = b
        panel.append(scheme_row)

        panel.append(Gtk.Label(label="Accent", xalign=0.0, halign=Gtk.Align.START))
        self._accent_buttons = {}
        accent_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                             spacing=6, homogeneous=True)
        for key in identity.ACCENTS:
            b = Gtk.CheckButton(label=identity.ACCENTS[key].label)
            b.add_css_class("appearance-choice")
            if prefs.accent == key:
                b.set_active(True)
            b.connect("toggled", self._on_accent_toggled, key, accent_row)
            accent_row.append(b)
            self._accent_buttons[key] = b
        panel.append(accent_row)

        hint = Gtk.Label(label="Preferences persist across sessions.",
                         xalign=0.0, wrap=True)
        hint.add_css_class("caption")
        hint.add_css_class("dim-label")
        panel.append(hint)
        return Gtk.Popover(child=panel)

    def _exclusive_select(self, row: Gtk.Box, chosen: Gtk.CheckButton) -> None:
        """Deactivate every sibling choice button except `chosen`.

        GTK 4.18 removed radio-button grouping APIs; segmented-choice pills
        keep exclusivity through this tiny handler-side invariant. Handlers
        return early on deactivation, so this cannot recurse.
        """
        child = row.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.CheckButton) and child is not chosen \
                    and child.get_active():
                child.set_active(False)
            child = child.get_next_sibling()

    def _on_scheme_toggled(self, button: Gtk.CheckButton, key: str,
                           row: Gtk.Box) -> None:
        if not button.get_active():
            return
        self._exclusive_select(row, button)
        self._apply_scheme(key)
        self._persist(scheme=key)

    def _apply_scheme(self, key: str) -> None:
        style = Adw.StyleManager.get_default()
        mapping = {"light": Adw.ColorScheme.FORCE_LIGHT,
                   "dark": Adw.ColorScheme.FORCE_DARK,
                   "system": Adw.ColorScheme.DEFAULT}
        style.set_color_scheme(mapping.get(key, Adw.ColorScheme.DEFAULT))

    def _on_accent_toggled(self, button: Gtk.CheckButton, key: str,
                           row: Gtk.Box) -> None:
        if not button.get_active():
            return
        self._exclusive_select(row, button)
        apply_accent(key)
        self._persist(accent=key)

    def _persist(self, **changes: object) -> None:
        prefs = identity.load_preferences()
        for field, value in changes.items():
            setattr(prefs, field, value)
        identity.save_preferences(prefs)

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
        self._save_window_state()
        self.bridge.shutdown()
        return False  # False lets the default handler close the window

    def _save_window_state(self) -> None:
        """Persist size/maximized state; non-critical failures are swallowed."""
        try:
            width, height = self.get_default_size()
            prefs = identity.load_preferences()
            prefs.window_width = max(width, 360)
            prefs.window_height = max(height, 480)
            prefs.maximized = self.is_maximized()
            identity.save_preferences(prefs)
        except Exception:  # noqa: BLE001 - never block close on preferences
            pass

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
