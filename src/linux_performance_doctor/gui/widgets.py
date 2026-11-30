"""Reusable widget builders for the GTK4/Libadwaita frontend.

Each helper returns an already-parented widget so pages stay declarative.
Only standard Adwaita style classes plus the small app stylesheet are used,
so light and dark modes render correctly without custom colour logic in
Python. Threshold bands on gauges come from the view model's ``state`` field
(``normal`` / ``elevated`` / ``critical`` / ``unknown``) and are coloured in
CSS, never here.
"""
from __future__ import annotations

from typing import Any, Sequence

from gi.repository import Adw, Gio, GObject, Gtk


def action_row(title: str, subtitle: str | None = None, value: str | None = None) -> Adw.ActionRow:
    """A single preferences row; `value` is shown as a trailing label."""
    row = Adw.ActionRow(title=title)
    if subtitle:
        row.set_subtitle(subtitle)
    if value is not None:
        label = Gtk.Label(label=value)
        label.add_css_class("dim-label")
        row.add_suffix(label)
    return row


def group(title: str | None = None, description: str | None = None) -> Adw.PreferencesGroup:
    group_box = Adw.PreferencesGroup()
    if title:
        group_box.set_title(title)
    if description:
        group_box.set_description(description)
    return group_box


def badge(text: str, css: str = "neutral") -> Gtk.Label:
    """A pill label used for severity / status chips.

    `css` selects a stylesheet class: ``warning``, ``error``, ``ok`` or
    ``neutral`` (anything unrecognised falls back to neutral).
    """
    label = Gtk.Label(label=text)
    label.add_css_class("caption")
    label.add_css_class("chip")
    label.add_css_class(css if css in ("warning", "error", "ok") else "neutral")
    return label


def state_css(state: str) -> str:
    """Map a view-model utilisation band to a badge/chip stylesheet class."""
    return {"critical": "error", "elevated": "warning", "normal": "ok"}.get(state, "neutral")


def gauge_row(label: str, value: float, text: str, available: bool = True,
              state: str = "normal") -> Adw.ActionRow:
    """A utilisation row backed by a fraction Gtk.ProgressBar; value is 0-100.

    The bar carries the band's stylesheet class (``calm`` / ``elevated`` /
    ``critical``), so the fill colour tracks severity in both themes without
    relying on LevelBar offset internals. Unavailable readings show an empty
    bar with the dimmed readout.
    """
    row = Adw.ActionRow(title=label)
    bar = Gtk.ProgressBar(fraction=(value / 100.0) if available else 0.0)
    bar.set_size_request(170, -1)
    bar.set_valign(Gtk.Align.CENTER)
    bar.add_css_class("util-bar")
    bar.add_css_class({"elevated": "elevated", "critical": "critical"}.get(state, "calm"))
    row.add_suffix(bar)
    value_label = Gtk.Label(label=text)
    value_label.add_css_class("dim-label")
    value_label.set_size_request(96, -1)
    value_label.set_xalign(1.0)
    row.add_suffix(value_label)
    return row


def status_hero(health: dict[str, Any]) -> Adw.Bin:
    """Dashboard headline card: status icon, title and one-line explanation.

    `health` is the view model's ``health()`` shape; the bin carries a
    ``hero-<css>`` class so the stylesheet can tint icon and wash per state.
    """
    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    box.set_margin_top(20)
    box.set_margin_bottom(20)
    box.set_margin_start(20)
    box.set_margin_end(20)
    icon = Gtk.Image(icon_name=health.get("icon", "dialog-question-symbolic"))
    icon.set_pixel_size(40)
    icon.add_css_class("hero-icon")
    icon.set_valign(Gtk.Align.CENTER)
    box.append(icon)
    labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    title = Gtk.Label(label=health.get("title", ""), xalign=0.0)
    title.add_css_class("title-2")
    labels.append(title)
    subtitle = Gtk.Label(label=health.get("subtitle", ""), xalign=0.0, wrap=True)
    subtitle.add_css_class("dim-label")
    labels.append(subtitle)
    box.append(labels)
    hero = Adw.Bin(child=box)
    hero.set_hexpand(True)
    hero.add_css_class("hero")
    hero.add_css_class(f"hero-{health.get('css', 'incomplete')}")
    return hero


def stat_tile(label: str, value: str, state: str = "normal",
              available: bool = True) -> Gtk.FlowBoxChild:
    """One quick-stat tile: label, big readout, small state bar.

    The value text carries the band class (``ok`` / ``elevated`` /
    ``critical`` / ``unknown``) so colouring stays in the stylesheet.
    """
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    name = Gtk.Label(label=label.upper())
    name.add_css_class("caption")
    name.add_css_class("dim-label")
    name.add_css_class("numeric")
    box.append(name)
    readout = Gtk.Label(label=value if available else "n/a")
    readout.add_css_class("stat-value")
    readout.add_css_class("numeric")
    readout.add_css_class({"elevated": "elevated", "critical": "critical",
                           "normal": "ok"}.get(state if available else "", "unknown"))
    box.append(readout)
    tile = Adw.Bin(child=box)
    tile.add_css_class("stat-tile")
    child = Gtk.FlowBoxChild()
    child.set_child(tile)
    child.set_focusable(False)
    return child


def stat_row(tiles: Sequence[Gtk.FlowBoxChild], max_columns: int = 4) -> Gtk.FlowBox:
    """A wrapping row of ``stat_tile`` children."""
    flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True)
    flow.set_min_children_per_line(2)
    flow.set_max_children_per_line(max_columns)
    flow.set_column_spacing(8)
    flow.set_row_spacing(8)
    flow.set_halign(Gtk.Align.FILL)
    for tile in tiles:
        flow.append(tile)
    return flow


def caption(text: str) -> Gtk.Label:
    """Small dimmed explanatory text."""
    label = Gtk.Label(label=text, xalign=0.0, wrap=True)
    label.add_css_class("caption")
    label.add_css_class("dim-label")
    return label


def heading(text: str) -> Gtk.Label:
    """Section heading for content that sits outside a PreferencesGroup."""
    label = Gtk.Label(label=text, xalign=0.0)
    label.add_css_class("heading")
    return label


def coverage_tile(label: str, icon_name: str, status_label: str, css: str = "neutral") -> Gtk.FlowBoxChild:
    """One per-collector status tile for the dashboard coverage grid."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.set_halign(Gtk.Align.CENTER)
    box.set_valign(Gtk.Align.CENTER)
    icon = Gtk.Image(icon_name=icon_name)
    icon.set_pixel_size(18)
    if css == "ok":
        icon.add_css_class("success-text")
    elif css == "warning":
        icon.add_css_class("warning-text")
    box.append(icon)
    name = Gtk.Label(label=label)
    name.add_css_class("caption")
    box.append(name)
    state = Gtk.Label(label=status_label)
    state.add_css_class("caption")
    state.add_css_class("dim-label")
    box.append(state)
    tile = Adw.Bin(child=box)
    tile.add_css_class("coverage-tile")
    if css == "neutral":
        tile.add_css_class("dimmed")
    child = Gtk.FlowBoxChild()
    child.set_child(tile)
    child.set_focusable(False)
    return child


def coverage_grid(tiles: Sequence[Gtk.FlowBoxChild]) -> Gtk.FlowBox:
    """A wrapping grid of ``coverage_tile`` children."""
    flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True)
    flow.set_min_children_per_line(3)
    flow.set_max_children_per_line(4)
    flow.set_column_spacing(8)
    flow.set_row_spacing(8)
    flow.set_halign(Gtk.Align.FILL)
    for tile in tiles:
        flow.append(tile)
    return flow


class _Row(GObject.Object):
    """One table row: an immutable list of cell strings for a ColumnView item."""

    __gtype_name__ = "LpDoctorRow"

    def __init__(self, cells: list[str]) -> None:
        super().__init__()
        self.cells = [str(cell) for cell in cells]


def _cell_setup(_factory: object, list_item: Gtk.ListItem) -> None:
    label = Gtk.Label(xalign=0.0)
    label.set_ellipsize(3)  # Pango.EllipsizeMode.END
    list_item.set_child(label)


def _cell_bind(index: int):
    """Bind handler factory: shows cell `index` of the row in the label."""
    def bind(_factory: object, list_item: Gtk.ListItem) -> None:
        item, child = list_item.get_item(), list_item.get_child()
        if item is not None and child is not None:
            child.set_text(item.cells[index])
    return bind


def table(columns: list[str], rows: list[list[str]], height: int = 160) -> Gtk.ScrolledWindow:
    """A read-only Gtk.ColumnView over a Gio.ListStore (non-deprecated table)."""
    store = Gio.ListStore(item_type=_Row)
    for row in rows:
        store.append(_Row(row))
    view = Gtk.ColumnView(model=Gtk.NoSelection(model=store))
    view.add_css_class("data-table")
    for index, column_title in enumerate(columns):
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", _cell_setup)
        factory.connect("bind", _cell_bind(index))
        column = Gtk.ColumnViewColumn()
        column.set_title(column_title)
        column.set_factory(factory)
        column.set_expand(index == len(columns) - 1)
        column.set_resizable(True)
        view.append_column(column)
    scroll = Gtk.ScrolledWindow()
    scroll.set_child(view)
    scroll.set_min_content_height(height)
    scroll.set_propagate_natural_height(True)
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
    return scroll


def table_card(columns: list[str], rows: list[list[str]], height: int = 160) -> Gtk.Widget:
    """A table wrapped in a rounded card so it sits flush beside preferences groups."""
    card = Adw.Bin(child=table(columns, rows, height=height))
    card.add_css_class("card")
    return card


def detail_expander(title: str, subtitle: str, badge_text: str | None = None,
                    badge_css: str = "neutral", detail_rows: Sequence[Adw.ActionRow] | None = None) -> Adw.ExpanderRow:
    """An expandable finding/inspection row with optional severity chip."""
    row = Adw.ExpanderRow(title=title, subtitle=subtitle)
    if badge_text:
        row.add_prefix(badge(badge_text, badge_css))
    for detail in detail_rows or ():
        row.add_row(detail)
    return row


def field_row(field: str, value: str) -> Adw.ActionRow:
    """A label/value detail row used inside expanders (value wraps in subtitle)."""
    return action_row(field, value)


def status_page(title: str, description: str = "", icon: str = "",
                action_label: str | None = None, action_name: str | None = None) -> Adw.StatusPage:
    """Loading / empty / error state presentation with optional action button."""
    page = Adw.StatusPage(title=title, description=description)
    if icon:
        page.set_icon_name(icon)
    if action_label and action_name:
        button = Gtk.Button(label=action_label)
        button.add_css_class("suggested-action")
        button.add_css_class("pill")
        button.set_action_name(action_name)
        button.set_halign(Gtk.Align.CENTER)
        button.set_margin_top(6)
        page.set_child(button)
    return page


def scrolled(child: Any) -> Gtk.ScrolledWindow:
    scroll = Gtk.ScrolledWindow()
    scroll.set_child(child)
    scroll.set_vexpand(True)
    return scroll


def clamped(child: Any, maximum: int = 860) -> Adw.Clamp:
    """Center and cap content width on very large windows."""
    clamp = Adw.Clamp(maximum_size=maximum, tightening_threshold=600)
    clamp.set_child(child)
    return clamp


def page_box() -> Gtk.Box:
    """Standard vertical page container with the app's content margins."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
    box.set_margin_top(18)
    box.set_margin_bottom(24)
    box.set_margin_start(18)
    box.set_margin_end(18)
    return box
