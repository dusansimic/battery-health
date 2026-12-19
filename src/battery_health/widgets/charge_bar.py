"""Rounded charge bar with an optional charge-limit marker and a coarse (stepped) mode."""

from __future__ import annotations

import math

import cairo

from .._gi import Gtk
from . import colors

type CairoContext = cairo.Context[cairo.Surface]  # lazy: not subscriptable at runtime

BAR_HEIGHT = 10
COARSE_STEPS = 4
STEP_GAP = 6


def _rounded_rect(cr: CairoContext, x: float, y: float, w: float, h: float, r: float) -> None:
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class ChargeBar(Gtk.DrawingArea):
    def __init__(self) -> None:
        super().__init__()
        self._fraction: float = 0.0
        self._steps: int | None = None
        self._limit: float | None = None
        self.set_content_height(BAR_HEIGHT + 6)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def set_level(self, percentage: float, limit: float | None = None) -> None:
        self._fraction = max(0.0, min(1.0, percentage / 100.0))
        self._steps = None
        self._limit = limit
        self.queue_draw()

    def set_steps(self, steps: int) -> None:
        self._steps = max(0, min(COARSE_STEPS, steps))
        self._limit = None
        self.queue_draw()

    def _draw(self, _area: Gtk.DrawingArea, cr: CairoContext, width: int, height: int) -> None:
        fg = colors.foreground(self)
        y = (height - BAR_HEIGHT) / 2
        radius = BAR_HEIGHT / 2

        if self._steps is not None:
            step_w = (width - STEP_GAP * (COARSE_STEPS - 1)) / COARSE_STEPS
            color = colors.level_color(self._steps / COARSE_STEPS * 100 - 1)
            for i in range(COARSE_STEPS):
                _rounded_rect(cr, i * (step_w + STEP_GAP), y, step_w, BAR_HEIGHT, radius)
                if i < self._steps:
                    cr.set_source_rgb(*color)
                else:
                    cr.set_source_rgba(*fg, 0.12)
                cr.fill()
            return

        _rounded_rect(cr, 0, y, width, BAR_HEIGHT, radius)
        cr.set_source_rgba(*fg, 0.12)
        cr.fill()

        if self._fraction > 0:
            fill_w = max(BAR_HEIGHT, width * self._fraction)
            _rounded_rect(cr, 0, y, fill_w, BAR_HEIGHT, radius)
            cr.set_source_rgb(*colors.level_color(self._fraction * 100))
            cr.fill()

        if self._limit is not None and 0 < self._limit < 100:
            x = round(width * self._limit / 100) + 0.5
            cr.set_source_rgb(*colors.VIOLET)
            cr.set_line_width(2)
            cr.move_to(x, 0)
            cr.line_to(x, height)
            cr.stroke()
