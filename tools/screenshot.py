"""Render the app window to a PNG for AppStream screenshots.

Uses the real UPower devices. Run with:

    uv run python tools/screenshot.py --page overview -o data/screenshots/overview.png
"""

from __future__ import annotations

import argparse

import gi

from battery_health._gi import Adw, Gio, GLib, Gtk
from battery_health.app import BatteryHealthApp
from battery_health.widgets.detail_page import DetailPage
from battery_health.window import MainWindow

gi.require_version("Graphene", "1.0")
from gi.repository import Graphene  # noqa: E402

SETTLE_MS = 1500
RENDER_MS = 3000
RETRY_MS = 250
MAX_TRIES = 20


class Args(argparse.Namespace):
    page: str = "overview"
    dark: bool = False
    output: str = ""


def snapshot(window: Gtk.Window, path: str) -> bool:
    width, height = window.get_width(), window.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(window).snapshot(snap, width, height)
    node = snap.to_node()
    renderer = window.get_renderer()
    if node is None or renderer is None:
        return False  # mid-transition; try again
    rect = Graphene.Rect().init(0, 0, width, height)
    return renderer.render_texture(node, rect).save_to_png(path)


def find_scroller(widget: Gtk.Widget) -> Gtk.ScrolledWindow | None:
    if isinstance(widget, Gtk.ScrolledWindow):
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = find_scroller(child)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def pin_to_end(adj: Gtk.Adjustment) -> None:
    adj.set_value(adj.get_upper())


def scroll_to_end(page: Gtk.Widget) -> None:
    scroller = find_scroller(page)
    if scroller is not None:
        # content keeps growing while history loads; stay pinned to the bottom
        adj = scroller.get_vadjustment()
        adj.connect("changed", pin_to_end)
        adj.set_value(adj.get_upper())


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the app window to a PNG.")
    parser.add_argument("--page", choices=("overview", "detail", "history"), default="overview")
    parser.add_argument("--dark", action="store_true", help="force the dark style")
    parser.add_argument("-o", "--output", required=True, help="PNG file to write")
    args = parser.parse_args(namespace=Args())

    app = BatteryHealthApp()
    app.set_flags(app.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)
    scheme = Adw.ColorScheme.FORCE_DARK if args.dark else Adw.ColorScheme.FORCE_LIGHT

    tries = 0

    def render() -> bool:
        nonlocal tries
        tries += 1
        if snapshot(window(), args.output):
            app.quit()
            return GLib.SOURCE_REMOVE
        if tries >= MAX_TRIES:
            app.quit()
            raise SystemExit("nothing to render")
        GLib.timeout_add(RETRY_MS, render)
        return GLib.SOURCE_REMOVE

    def window() -> MainWindow:
        win = app.get_active_window()
        assert isinstance(win, MainWindow)
        return win

    def settle() -> bool:
        win = window()
        if args.page in ("detail", "history"):
            cards = sorted(win.cards.values(), key=lambda c: c.device.snapshot.sort_key)
            if not cards:
                raise SystemExit("no battery devices to show")
            page = DetailPage(cards[0].device)
            win.nav.push(page)
            if args.page == "history":
                GLib.timeout_add(SETTLE_MS, lambda: scroll_to_end(page) or GLib.SOURCE_REMOVE)
        GLib.timeout_add(RENDER_MS, render)
        return GLib.SOURCE_REMOVE

    def on_activate(_app: Adw.Application) -> None:
        Adw.StyleManager.get_default().set_color_scheme(scheme)
        GLib.timeout_add(SETTLE_MS, settle)

    app.connect("activate", on_activate)
    app.run([])


if __name__ == "__main__":
    main()
