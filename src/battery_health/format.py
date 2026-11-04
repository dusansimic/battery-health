"""Human-readable formatting helpers."""

from __future__ import annotations

import time


def duration(seconds: int) -> str:
    if seconds <= 0:
        return "—"
    minutes = round(seconds / 60)
    if minutes < 1:
        return "< 1 m"
    hours, minutes = divmod(minutes, 60)
    if hours >= 24:
        days, hours = divmod(hours, 24)
        return f"{days} d {hours} h"
    if hours:
        return f"{hours} h {minutes} m"
    return f"{minutes} m"


def energy(wh: float) -> str:
    return f"{wh:.1f} Wh"


def power(w: float) -> str:
    return f"{w:.1f} W"


def voltage(v: float) -> str:
    return f"{v:.2f} V"


def percent(value: float, digits: int = 0) -> str:
    return f"{value:.{digits}f} %"


def ago(unix_ts: int, now: float | None = None) -> str:
    if unix_ts <= 0:
        return "never"
    delta = int((time.time() if now is None else now) - unix_ts)
    if delta < 5:
        return "just now"
    if delta < 60:
        return f"{delta} s ago"
    if delta < 3600:
        return f"{delta // 60} min ago"
    if delta < 86400:
        return f"{delta // 3600} h ago"
    return f"{delta // 86400} d ago"


def span(seconds: int) -> str:
    """Short label for a history range, e.g. 3600 -> '1 h'."""
    if seconds > 86400 and seconds % 86400 == 0:
        return f"{seconds // 86400} d"
    if seconds >= 3600:
        return f"{seconds // 3600} h"
    return f"{seconds // 60} min"
