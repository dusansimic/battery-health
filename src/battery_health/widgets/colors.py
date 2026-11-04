"""Shared drawing colors (RGB tuples) for cairo-drawn widgets."""

from __future__ import annotations

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

RGB = tuple[float, float, float]

GREEN: RGB = (0.20, 0.82, 0.48)
AMBER: RGB = (0.96, 0.72, 0.10)
RED: RGB = (0.93, 0.27, 0.27)
BLUE: RGB = (0.38, 0.65, 0.98)
VIOLET: RGB = (0.75, 0.52, 0.99)


def accent() -> RGB:
    rgba = Adw.StyleManager.get_default().get_accent_color_rgba()
    return (rgba.red, rgba.green, rgba.blue)


def foreground(widget: Gtk.Widget) -> RGB:
    rgba = widget.get_color()
    return (rgba.red, rgba.green, rgba.blue)


def level_color(percentage: float) -> RGB:
    if percentage < 15:
        return RED
    if percentage < 35:
        return AMBER
    return GREEN
