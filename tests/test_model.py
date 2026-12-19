import subprocess
import sys

import pytest

from battery_health.model import (
    BatteryLevel,
    DeviceSnapshot,
    DeviceType,
    Props,
    State,
    Technology,
    clean_history,
    is_battery_device,
)

PATH = "/org/freedesktop/UPower/devices/test"


def snap(props: Props) -> DeviceSnapshot:
    return DeviceSnapshot.from_props(PATH, props)


def test_bat0_parsing(bat0: Props) -> None:
    s = snap(bat0)
    assert s.type is DeviceType.BATTERY
    assert s.state is State.CHARGING
    assert s.technology is Technology.LITHIUM_POLYMER
    assert s.is_system_battery
    assert s.display_name == "Laptop battery"
    assert s.subtitle == "BYD 5B11H56369 · Lithium polymer"
    assert not s.is_coarse


def test_bat0_health_exceeds_design(bat0: Props) -> None:
    s = snap(bat0)
    assert s.health_pct == 100.0
    assert s.raw_ratio == pytest.approx(110.09, abs=0.01)
    assert s.exceeds_design
    assert s.wear_wh == 0.0
    assert s.health_grade == "good"


def test_worn_battery_is_fair(worn: Props) -> None:
    s = snap(worn)
    assert s.health_pct == pytest.approx(69.4, abs=0.1)
    assert s.health_grade == "fair"
    assert s.wear_wh == pytest.approx(16.72)
    assert not s.exceeds_design


@pytest.mark.parametrize(
    ("capacity", "grade"),
    [(80.0, "good"), (79.9, "fair"), (60.0, "fair"), (59.9, "poor"), (5.0, "poor")],
)
def test_health_grade_boundaries(bat0: Props, capacity: float, grade: str) -> None:
    s = snap(bat0 | {"Capacity": capacity})
    assert s.health_grade == grade


def test_health_falls_back_to_ratio_without_capacity(bat0: Props) -> None:
    s = snap(bat0 | {"Capacity": 0.0, "EnergyFull": 27.36})
    assert s.health_pct == pytest.approx(50.0)


def test_no_design_data_is_unknown(bat0: Props) -> None:
    s = snap(bat0 | {"EnergyFullDesign": 0.0})
    assert s.health_pct is None
    assert s.raw_ratio is None
    assert s.wear_wh is None
    assert s.health_grade == "unknown"


def test_mouse_coarse(mouse_coarse: Props) -> None:
    s = snap(mouse_coarse)
    assert s.is_coarse
    assert s.battery_level is BatteryLevel.HIGH
    assert s.battery_level.steps == 3
    assert s.display_name == "Mouse"
    assert s.health_grade == "unknown"
    assert is_battery_device(s)


def test_mouse_exact_percentage(mouse_pct: Props) -> None:
    s = snap(mouse_pct)
    assert not s.is_coarse
    assert s.percentage == 64.0


def test_line_power_excluded(line_power: Props) -> None:
    assert not is_battery_device(snap(line_power))


def test_unknown_type_without_level_excluded() -> None:
    assert not is_battery_device(snap({"Type": 0}))
    assert is_battery_device(snap({"Type": 0, "Percentage": 50.0}))


def test_garbage_does_not_raise(garbage: Props) -> None:
    s = snap(garbage)
    assert s.type is DeviceType.UNKNOWN
    assert s.state is State.UNKNOWN
    assert s.technology is Technology.UNKNOWN
    assert s.battery_level is BatteryLevel.UNKNOWN
    assert s.percentage == 0.0


def test_missing_keys_use_defaults() -> None:
    s = snap({})
    assert s.charge_cycles == -1
    assert s.object_path == PATH


@pytest.mark.parametrize(
    ("state", "expected"),
    [(1, 6480), (2, 3600), (4, 0), (5, 0), (0, 0)],
)
def test_time_remaining_depends_on_state(bat0: Props, state: int, expected: int) -> None:
    s = snap(bat0 | {"State": state, "TimeToFull": 6480, "TimeToEmpty": 3600})
    assert s.time_remaining_s == expected


def test_sort_order(bat0: Props, ups: Props, mouse_pct: Props) -> None:
    snaps = [snap(mouse_pct), snap(ups), snap(bat0)]
    ordered = sorted(snaps, key=lambda s: s.sort_key)
    assert [s.type for s in ordered] == [DeviceType.BATTERY, DeviceType.UPS, DeviceType.MOUSE]


def test_clean_history_sorts_and_drops_placeholders() -> None:
    raw = [(300, 30.0, 1), (100, 10.0, 2), (200, 0.0, 0), (0, 5.0, 1), (400, 40.0, 0)]
    assert clean_history(raw) == [
        (100, 10.0, State.DISCHARGING),
        (300, 30.0, State.CHARGING),
        (400, 40.0, State.UNKNOWN),
    ]


def test_model_imports_without_gi() -> None:
    """The pure model must load without GObject Introspection."""
    code = "import sys, battery_health.model; assert 'gi' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True)
