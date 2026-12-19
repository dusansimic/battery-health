"""Fixtures for widget tests. They need a display (Xvfb in CI) and a fake UPower."""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterator

import pytest
from mainloop import pump, wait_until
from upower_mock import PrivateSystemBus

from battery_health import APP_ID
from battery_health._gi import Gtk
from battery_health.app import BatteryHealthApp
from battery_health.window import MainWindow

# Gtk.init_check() is False without a display. It must run once before any widget is made.
_HAS_DISPLAY: bool = Gtk.init_check()


@pytest.fixture(autouse=True)
def _require_display() -> None:
    if not _HAS_DISPLAY:
        pytest.skip("no display (run with `mise run test:ui`)")
    settings = Gtk.Settings.get_default()
    assert settings is not None
    settings.props.gtk_enable_animations = False


_counter = itertools.count()

type WindowFactory = Callable[[], MainWindow]


@pytest.fixture
def app(system_bus: PrivateSystemBus) -> Iterator[BatteryHealthApp]:
    """An app that is not started yet. Use ``open_window`` to start it."""
    _ = system_bus
    application = BatteryHealthApp()
    # One app per test. A Gio application never unexports itself from the session bus, so each
    # one needs its own ID.
    application.set_application_id(f"{APP_ID}.Test{next(_counter)}")
    yield application
    for window in application.get_windows():
        window.destroy()
    application.client.stop()


@pytest.fixture
def open_window(app: BatteryHealthApp) -> WindowFactory:
    """Start the app, show the main window, and wait until the client left "connecting".

    Add the fake devices first. Start the fake UPower first, or not at all.
    """

    def open_() -> MainWindow:
        assert app.register(None)  # runs do_startup, which starts the client
        app.activate()
        (win,) = app.get_windows()
        assert isinstance(win, MainWindow)
        wait_until(lambda: app.client.status != "connecting", message=lambda: app.client.status)
        pump()
        return win

    return open_
