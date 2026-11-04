from typing import Any

import pytest

BAT0: dict[str, Any] = {
    "NativePath": "BAT0",
    "Vendor": "BYD",
    "Model": "5B11H56369",
    "Serial": "12869",
    "Type": 2,
    "PowerSupply": True,
    "HasHistory": True,
    "IsPresent": True,
    "IsRechargeable": True,
    "State": 1,
    "Percentage": 22.0,
    "Energy": 13.0,
    "EnergyFull": 60.24,
    "EnergyFullDesign": 54.72,
    "EnergyRate": 26.642,
    "Voltage": 15.608,
    "ChargeCycles": 139,
    "TimeToFull": 6480,
    "TimeToEmpty": 0,
    "Capacity": 100.0,
    "Technology": 2,
    "BatteryLevel": 1,
    "WarningLevel": 1,
    "CapacityLevel": "Normal",
    "ChargeStartThreshold": 75,
    "ChargeEndThreshold": 80,
    "ChargeThresholdEnabled": True,
    "ChargeThresholdSupported": True,
    "VoltageMinDesign": 15.48,
    "IconName": "battery-low-charging-symbolic",
}


@pytest.fixture
def bat0() -> dict[str, Any]:
    return dict(BAT0)


@pytest.fixture
def worn() -> dict[str, Any]:
    return BAT0 | {"EnergyFull": 38.0, "Capacity": 38.0 / 54.72 * 100}


@pytest.fixture
def mouse_coarse() -> dict[str, Any]:
    return {"Type": 5, "Model": "MX Master 3", "BatteryLevel": 7, "Percentage": 0.0, "State": 2}


@pytest.fixture
def mouse_pct() -> dict[str, Any]:
    return {"Type": 5, "Model": "M720", "BatteryLevel": 1, "Percentage": 64.0, "State": 2}


@pytest.fixture
def ups() -> dict[str, Any]:
    return {"Type": 3, "Vendor": "APC", "Percentage": 100.0, "State": 4}


@pytest.fixture
def line_power() -> dict[str, Any]:
    return {"Type": 1, "Online": True, "PowerSupply": True}


@pytest.fixture
def garbage() -> dict[str, Any]:
    return {"Type": 99, "State": 42, "Technology": "x", "BatteryLevel": None, "Percentage": "n/a"}
