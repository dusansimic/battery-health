"""Application entry point."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import override

from . import APP_ID, WEBSITE, __version__
from ._gi import Adw, Gdk, Gio, Gtk
from .upower import DEBUG, UPowerClient
from .window import MainWindow


class BatteryHealthApp(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.client: UPowerClient = UPowerClient()

    @override
    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        Gtk.Window.set_default_icon_name(APP_ID)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path(__file__).with_name("style.css")))
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

        for name, callback in (("about", self._on_about), ("quit", self._on_quit)):
            action = Gio.SimpleAction(name=name)
            action.connect("activate", callback)
            self.add_action(action)
        self.set_accels_for_action("app.quit", ["<Control>q"])
        self.set_accels_for_action("win.refresh", ["<Control>r", "F5"])
        self.set_accels_for_action("window.close", ["<Control>w"])

        self.client.start()

    @override
    def do_activate(self) -> None:
        window = self.get_active_window() or MainWindow(self, self.client)
        window.present()

    @override
    def do_shutdown(self) -> None:
        try:
            self.client.stop()
        finally:
            Adw.Application.do_shutdown(self)

    def _on_quit(self, *_args: object) -> None:
        self.quit()

    def _on_about(self, *_args: object) -> None:
        about = Adw.AboutDialog(
            application_name="Battery Health",
            application_icon=APP_ID,
            developer_name="Dušan Simić",
            version=__version__,
            comments="Charge state, level and health of every battery UPower can see.",
            license_type=Gtk.License.BSD,
            website=WEBSITE,
            issue_url=f"{WEBSITE}/issues",
        )
        about.present(self.get_active_window())


def main() -> int:
    logging.basicConfig(
        level=logging.DEBUG if DEBUG else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    return BatteryHealthApp().run(sys.argv)
