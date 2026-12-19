"""Widget state of the main window, the detail page and the app actions on a virtual display.

The tests assert widget state, never pixels. A fake UPower (python-dbusmock) feeds the app.
"""

from __future__ import annotations

from collections.abc import Callable

from mainloop import wait_until
from upower_mock import UPowerMock

from battery_health._gi import Adw
from battery_health.app import BatteryHealthApp
from battery_health.model import Props, State
from battery_health.widgets.detail_page import RANGES, DetailPage
from battery_health.window import MainWindow

OpenWindow = Callable[[], MainWindow]


def row_value(page: DetailPage, title: str) -> str:
    """Text of the info row ``title`` on a detail page."""
    for _group, rows in page.groups:
        for row in rows:
            if row.get_title() == title:
                return row.value.get_label()
    raise AssertionError(f"no row {title!r}")


def open_detail(win: MainWindow, path: str) -> DetailPage:
    win.cards[path].emit("clicked")
    wait_until(lambda: isinstance(win.nav.get_visible_page(), DetailPage))
    page = win.nav.get_visible_page()
    assert isinstance(page, DetailPage)
    return page


def test_startup_with_devices(
    upower: UPowerMock, open_window: OpenWindow, bat0: Props, mouse_coarse: Props
) -> None:
    upower.add_device("battery_BAT0", bat0)
    upower.add_discharging_battery("battery_BAT1")
    upower.add_device("mouse_hidpp", mouse_coarse)
    upower.add_ac()  # not a battery, no card

    win = open_window()

    assert win.stack.get_visible_child_name() == "list"
    assert len(win.cards) == 3
    assert win.get_title() == "Battery Health"


def test_no_upower_shows_status_page(open_window: OpenWindow) -> None:
    win = open_window()

    assert win.client.status == "unavailable"
    assert win.stack.get_visible_child_name() == "error"
    page = win.stack.get_visible_child()
    assert isinstance(page, Adw.StatusPage)
    assert page.get_title() == "UPower Is Not Available"
    assert page.get_mapped()
    assert win.cards == {}


def test_percentage_change_updates_card(
    upower: UPowerMock, open_window: OpenWindow, bat0: Props
) -> None:
    path = upower.add_device("battery_BAT0", bat0)
    win = open_window()
    card = win.cards[path]
    assert card.level.get_label() == "22%"

    upower.set_props(path, {"Percentage": 57.0, "State": int(State.DISCHARGING)})

    wait_until(
        lambda: card.level.get_label() == "57%" and card.pill.get_label() == "Discharging",
        message=lambda: f"{card.level.get_label()} / {card.pill.get_label()}",
    )


def test_device_removed_drops_card(upower: UPowerMock, open_window: OpenWindow) -> None:
    keep = upower.add_discharging_battery("battery_BAT1")
    gone = upower.add_charging_battery("battery_BAT2")
    win = open_window()
    assert set(win.cards) == {keep, gone}

    upower.remove_device(gone)

    wait_until(lambda: set(win.cards) == {keep})
    assert win.flow.get_child_at_index(0) is not None
    assert win.flow.get_child_at_index(1) is None
    assert win.stack.get_visible_child_name() == "list"


def test_open_detail_page_shows_health(
    upower: UPowerMock, open_window: OpenWindow, worn: Props
) -> None:
    path = upower.add_device("battery_BAT0", worn)  # 38 / 54.72 Wh = 69 %
    upower.patch_history(path, [])
    win = open_window()

    page = open_detail(win, path)

    assert page.device.path == path
    assert page.get_tag() == path
    health = row_value(page, "Health")
    assert health.startswith("69") and health.endswith("Fair")
    assert page.health_badge.get_label() == "69 % Fair"
    assert page.health_badge.has_css_class("health-fair")
    assert win.cards[path].health.value.get_label() == "69 % Fair"


def test_history_range_toggle_fetches_history(
    upower: UPowerMock, open_window: OpenWindow, bat0: Props
) -> None:
    path = upower.add_device("battery_BAT0", bat0)
    upower.patch_history(path, [(100, 80.0, int(State.CHARGING)), (200, 82.0, int(State.CHARGING))])
    win = open_window()

    page = open_detail(win, path)
    wait_until(lambda: len(upower.calls(path, "GetHistory")) == 2)  # charge and rate
    kinds = sorted(str(call[0]) for call in upower.calls(path, "GetHistory"))
    assert kinds == ["charge", "rate"]
    upower.clear_calls(path)

    toggles = page.history_group.get_header_suffix()
    assert isinstance(toggles, Adw.ToggleGroup)
    assert toggles.get_active_name() == "86400"
    toggles.set_active_name(str(RANGES[0]))

    wait_until(lambda: len(upower.calls(path, "GetHistory")) == 2)
    calls = upower.calls(path, "GetHistory")
    assert sorted((str(c[0]), c[1]) for c in calls) == [("charge", 3600), ("rate", 3600)]


def test_ac_indicator_follows_on_battery(upower: UPowerMock, open_window: OpenWindow) -> None:
    upower.add_discharging_battery("battery_BAT1")
    win = open_window()
    assert win.ac.get_label() == "⚡ On AC power"
    assert win.ac.get_visible()
    assert win.ac.has_css_class("ac-online")

    upower.set_on_battery(True)
    wait_until(lambda: win.ac.get_label() == "On battery")
    assert not win.ac.has_css_class("ac-online")

    upower.set_on_battery(False)
    wait_until(lambda: win.ac.get_label() == "⚡ On AC power")
    assert win.ac.has_css_class("ac-online")


def test_about_action_opens_dialog(
    upower: UPowerMock, open_window: OpenWindow, app: BatteryHealthApp
) -> None:
    upower.add_discharging_battery("battery_BAT1")
    win = open_window()
    assert win.get_visible_dialog() is None

    app.activate_action("about", None)

    wait_until(lambda: win.get_visible_dialog() is not None)
    dialog = win.get_visible_dialog()
    assert isinstance(dialog, Adw.AboutDialog)
    assert dialog.get_application_name() == "Battery Health"
    dialog.force_close()
