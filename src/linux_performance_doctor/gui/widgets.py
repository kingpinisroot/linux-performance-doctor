"""Small shared widget builders for the GTK4/Libadwaita frontend.

Each helper returns an already-parented widget so pages stay declarative. Only
standard Adwaita classes are used so light and dark modes both render without
custom colour rules.
"""
from __future__ import annotations
from typing import Any

from gi.repository import Gtk, Adw, Gio, GObject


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


def badge(text: str, css: str = "dim-label") -> Gtk.Label:
    """A pill label used for severity / status."""
    label = Gtk.Label(label=text)
    label.add_css_class("caption")
    label.add_css_class("badge")
    label.add_css_class(css)
    return label


def gauge_row(label: str, value: float, text: str) -> Adw.ActionRow:
    """A utilisation row backed by a 0..1 Gtk.LevelBar; value is a 0-100 percent."""
    row = Adw.ActionRow(title=label)
    bar = Gtk.LevelBar(min_value=0.0, max_value=1.0, value=value / 100.0)
    bar.set_size_request(180, -1)
    bar.add_css_class("low")
    row.add_suffix(bar)
    value_label = Gtk.Label(label=text)
    value_label.add_css_class("dim-label")
    value_label.set_size_request(96, -1)
    value_label.set_xalign(1.0)
    row.add_suffix(value_label)
    return row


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


def table(columns: list[str], rows: list[list[str]]) -> Gtk.ScrolledWindow:
    """A read-only Gtk.ColumnView over a Gio.ListStore (non-deprecated table)."""
    store = Gio.ListStore(item_type=_Row)
    for row in rows:
        store.append(_Row(row))
    view = Gtk.ColumnView(model=Gtk.NoSelection(model=store))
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
    scroll.set_min_content_height(160)
    return scroll


def status_page(title: str, description: str = "", icon: str = "") -> Adw.StatusPage:
    """Loading / empty / error state presentation."""
    page = Adw.StatusPage(title=title, description=description)
    if icon:
        page.set_icon_name(icon)
    return page


def scrolled(child: Any) -> Gtk.ScrolledWindow:
    scroll = Gtk.ScrolledWindow()
    scroll.set_child(child)
    scroll.set_vexpand(True)
    return scroll