"""End-to-end smoke tests: the real app in a hermetic desktop (mutter, AT-SPI), fake UPower."""

from __future__ import annotations

from dogtail_ui import BUTTON, FRAME, WINDOW_TITLE, AppLauncher, Element, poll
from upower_mock import UPowerMock


def cards(app: Element) -> list[Element]:
    """Device cards. Only they have an accessible name with a state and health."""
    return app.find(BUTTON, lambda name: "health" in name)


def back_buttons(app: Element) -> list[Element]:
    return app.find(BUTTON, lambda name: name == "Back")


def test_startup_shows_one_card_per_battery(upower: UPowerMock, launch_app: AppLauncher) -> None:
    _ = upower.add_discharging_battery("BAT0", 60.0)
    _ = upower.add_charging_battery("BAT1", 40.0)
    app = launch_app()

    _ = poll(
        lambda: app.find(FRAME),
        lambda frames: any(f.name == WINDOW_TITLE for f in frames),
        app.dump,
    )
    found = poll(lambda: cards(app), lambda c: len(c) == 2, app.dump)
    names = [c.name for c in found]
    assert sum("Discharging" in n and "60 percent" in n for n in names) == 1, app.dump()
    assert sum("Charging" in n and "40 percent" in n for n in names) == 1, app.dump()


def test_card_text_follows_mock_percentage(upower: UPowerMock, launch_app: AppLauncher) -> None:
    path = upower.add_discharging_battery("BAT0", 60.0)
    app = launch_app()
    _ = poll(lambda: cards(app), lambda c: len(c) == 1 and "60 percent" in c[0].name, app.dump)

    upower.set_props(path, {"Percentage": 35.0})

    _ = poll(lambda: cards(app), lambda c: len(c) == 1 and "35 percent" in c[0].name, app.dump)
    assert app.find("label", lambda name: name == "35%"), app.dump()


def test_open_detail_page_and_go_back(upower: UPowerMock, launch_app: AppLauncher) -> None:
    _ = upower.add_discharging_battery("BAT0", 60.0)
    app = launch_app()
    (card,) = poll(lambda: cards(app), lambda c: len(c) == 1, app.dump)

    card.click()

    back = poll(lambda: back_buttons(app), lambda found: len(found) == 1, app.dump)
    back[0].click()

    _ = poll(
        lambda: (cards(app), back_buttons(app)),
        lambda result: len(result[0]) == 1 and not result[1],
        app.dump,
    )
