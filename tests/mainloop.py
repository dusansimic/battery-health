"""Helpers to drive the GLib main loop from synchronous tests."""

from __future__ import annotations

import time
from collections.abc import Callable

from battery_health._gi import GLib, GObject


def pump(duration: float = 0.0) -> None:
    """Run all pending main loop work. With ``duration`` keep running for that many seconds."""
    context = GLib.MainContext.default()
    deadline = time.monotonic() + duration
    while True:
        while context.iteration(False):
            pass
        if time.monotonic() >= deadline:
            return
        time.sleep(0.005)


def wait_until(
    predicate: Callable[[], bool], timeout: float = 5.0, message: str | Callable[[], str] = ""
) -> None:
    """Iterate the default main context until ``predicate()`` is true.

    Raises ``TimeoutError`` after ``timeout`` seconds. ``message`` (or a callable that returns
    one) is added to the error to help debugging.
    """
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while True:
        while context.iteration(False):
            pass
        if predicate():
            return
        if time.monotonic() >= deadline:
            detail = message() if callable(message) else message
            raise TimeoutError(f"condition not met within {timeout} s. {detail}".strip())
        time.sleep(0.005)


class SignalLog:
    """Records every emission of one GObject signal as a tuple of arguments."""

    def __init__(self, obj: GObject.Object, signal: str) -> None:
        self.events: list[tuple[object, ...]] = []
        _ = obj.connect(signal, self._on_signal)

    def _on_signal(self, _obj: GObject.Object, *args: object) -> None:
        self.events.append(args)

    def __len__(self) -> int:
        return len(self.events)
