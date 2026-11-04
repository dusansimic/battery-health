"""Cairo line chart for UPower history (charge % or rate W)."""

from __future__ import annotations

import itertools
import math
import statistics
import time

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, PangoCairo  # noqa: E402

from .. import format as fmt  # noqa: E402
from ..model import HistoryPoint, State  # noqa: E402
from . import colors  # noqa: E402

PAD_LEFT = 60
PAD_RIGHT = 12
PAD_TOP = 12
PAD_BOTTOM = 26
GAP_FACTOR = 3

STATE_BANDS: dict[State, colors.RGB] = {
    State.CHARGING: colors.GREEN,
    State.DISCHARGING: colors.AMBER,
    State.FULLY_CHARGED: colors.BLUE,
}


def nice_ceiling(value: float) -> float:
    """Round up to 1/2/5 × 10^n so the axis gets readable ticks."""
    if value <= 0:
        return 1.0
    exp = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 5, 10):
        if value <= step * exp:
            return step * exp
    return 10 * exp


class HistoryGraph(Gtk.DrawingArea):
    def __init__(self, unit: str, y_max: float | None = None) -> None:
        super().__init__()
        self._unit = unit
        self._fixed_max = y_max
        self._points: list[HistoryPoint] = []
        self._span = 86400
        self._end = time.time()
        self.set_content_height(170)
        self.set_hexpand(True)
        self.set_draw_func(self._draw)

    def set_points(self, points: list[HistoryPoint], span_s: int) -> None:
        self._points = points
        self._span = span_s
        self._end = time.time()
        self.queue_draw()

    # --- drawing -------------------------------------------------------------

    def _text(self, cr: cairo.Context, text: str, x: float, y: float, align: str = "left") -> None:
        layout = PangoCairo.create_layout(cr)
        base = self.get_pango_context().get_font_description()
        desc = base.copy() if base is not None else None
        if desc is not None:
            desc.set_size(int(desc.get_size() * 0.8))
            layout.set_font_description(desc)
        layout.set_text(text, -1)
        w, h = layout.get_pixel_size()
        if align == "right":
            x -= w
        elif align == "center":
            x -= w / 2
        cr.move_to(x, y - h / 2)
        PangoCairo.show_layout(cr, layout)

    def _draw(self, _area: Gtk.DrawingArea, cr: cairo.Context, width: int, height: int) -> None:
        fg = colors.foreground(self)
        x0, x1 = PAD_LEFT, width - PAD_RIGHT
        y0, y1 = PAD_TOP, height - PAD_BOTTOM
        if x1 <= x0 or y1 <= y0:
            return
        t_end = self._end
        t_start = t_end - self._span
        points = [p for p in self._points if p[0] >= t_start - self._span * 0.05]

        values = [p[1] for p in points]
        y_max = self._fixed_max or nice_ceiling(max(values, default=0) * 1.1)

        def px(ts: float) -> float:
            return x0 + (ts - t_start) / self._span * (x1 - x0)

        def py(v: float) -> float:
            return y1 - max(0.0, min(v, y_max)) / y_max * (y1 - y0)

        cr.save()
        cr.rectangle(x0, y0, x1 - x0, y1 - y0)
        cr.clip()

        # state bands
        state = State.UNKNOWN
        for i, (ts, _v, st) in enumerate(points):
            if st != State.UNKNOWN:
                state = st
            band = STATE_BANDS.get(state)
            nxt = points[i + 1][0] if i + 1 < len(points) else t_end
            if band is not None:
                cr.set_source_rgba(*band, 0.10)
                cr.rectangle(px(ts), y0, px(nxt) - px(ts), y1 - y0)
                cr.fill()
        cr.restore()

        # grid + y labels
        cr.set_line_width(1)
        for i in range(5):
            v = y_max * i / 4
            y = round(py(v)) + 0.5
            cr.set_source_rgba(*fg, 0.25 if i == 0 else 0.08)
            cr.move_to(x0, y)
            cr.line_to(x1, y)
            cr.stroke()
            if i % 2 == 0:
                cr.set_source_rgba(*fg, 0.55)
                label = f"{v:g}"
                if i == 4:
                    label += f" {self._unit}"
                self._text(cr, label, x0 - 6, y, "right")

        # x labels
        cr.set_source_rgba(*fg, 0.55)
        self._text(cr, f"−{fmt.span(self._span)}", x0, height - PAD_BOTTOM / 2)
        self._text(cr, "now", x1, height - PAD_BOTTOM / 2, "right")
        self._text(
            cr, f"−{fmt.span(self._span // 2)}", (x0 + x1) / 2, height - PAD_BOTTOM / 2, "center"
        )

        if len(points) < 2:
            cr.set_source_rgba(*fg, 0.45)
            self._text(cr, "No history yet", (x0 + x1) / 2, (y0 + y1) / 2, "center")
            return

        # split into segments at large gaps
        deltas = [b[0] - a[0] for a, b in itertools.pairwise(points)]
        max_gap = max(statistics.median(deltas) * GAP_FACTOR, 60)
        segments: list[list[HistoryPoint]] = [[points[0]]]
        for prev, cur in itertools.pairwise(points):
            if cur[0] - prev[0] > max_gap:
                segments.append([])
            segments[-1].append(cur)

        accent = colors.accent()
        cr.save()
        cr.rectangle(x0, y0 - 2, x1 - x0, y1 - y0 + 4)
        cr.clip()
        for seg in segments:
            if len(seg) == 1:
                cr.set_source_rgb(*accent)
                cr.arc(px(seg[0][0]), py(seg[0][1]), 2, 0, 2 * math.pi)
                cr.fill()
                continue
            # area fill
            cr.move_to(px(seg[0][0]), y1)
            for ts, v, _st in seg:
                cr.line_to(px(ts), py(v))
            cr.line_to(px(seg[-1][0]), y1)
            cr.close_path()
            gradient = cairo.LinearGradient(0, y0, 0, y1)
            gradient.add_color_stop_rgba(0, *accent, 0.30)
            gradient.add_color_stop_rgba(1, *accent, 0.02)
            cr.set_source(gradient)
            cr.fill()
            # line
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            cr.set_line_width(2)
            cr.set_source_rgb(*accent)
            cr.move_to(px(seg[0][0]), py(seg[0][1]))
            for ts, v, _st in seg[1:]:
                cr.line_to(px(ts), py(v))
            cr.stroke()
        cr.restore()

        # last value marker
        ts, v, _ = points[-1]
        cr.set_source_rgb(*accent)
        cr.arc(px(ts), py(v), 3.5, 0, 2 * math.pi)
        cr.fill()
