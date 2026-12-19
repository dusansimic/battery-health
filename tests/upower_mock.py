"""python-dbusmock helper: a fake UPower daemon on a private system bus.

Shared by the integration, UI and e2e tests. All untyped ``dbus`` / ``dbusmock`` calls stay in
this file. It offers a typed API to the tests.

Order matters. The private system bus must exist, and ``DBUS_SYSTEM_BUS_ADDRESS`` must be set,
before anything uses the Gio system bus singleton. ``PrivateSystemBus.start()`` does both.
"""

# dbus and dbusmock have no type information.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
# pyright: reportUnknownParameterType=false, reportAny=false, reportExplicitAny=false
# pyright: reportUntypedFunctionDecorator=false, reportUnknownLambdaType=false

from __future__ import annotations

import subprocess
import time
from collections.abc import Mapping, Sequence
from typing import Any, Final, Self, cast

import dbus
from dbusmock import MOCK_IFACE
from dbusmock.testcase import BusType, PrivateDBus, SpawnedMock

from battery_health.model import Props

BUS_NAME: Final = "org.freedesktop.UPower"
MAIN_PATH: Final = "/org/freedesktop/UPower"
MAIN_IFACE: Final = "org.freedesktop.UPower"
DEVICE_IFACE: Final = "org.freedesktop.UPower.Device"
DEVICE_PREFIX: Final = "/org/freedesktop/UPower/devices/"

type HistoryRow = tuple[int, float, int]
"""One ``GetHistory`` row: (time, value, state)."""

# Property signatures from upstream dbus/org.freedesktop.UPower.Device.xml.
# "CapacityLevel" is not in the XML. The app reads it, so tests may set it as a string.
DEVICE_SIGNATURES: Final[dict[str, str]] = {
    "NativePath": "s",
    "Vendor": "s",
    "Model": "s",
    "Serial": "s",
    "UpdateTime": "t",
    "Type": "u",
    "PowerSupply": "b",
    "HasHistory": "b",
    "HasStatistics": "b",
    "Online": "b",
    "Energy": "d",
    "EnergyEmpty": "d",
    "EnergyFull": "d",
    "EnergyFullDesign": "d",
    "EnergyRate": "d",
    "Voltage": "d",
    "ChargeCycles": "i",
    "Luminosity": "d",
    "TimeToEmpty": "x",
    "TimeToFull": "x",
    "Percentage": "d",
    "Temperature": "d",
    "IsPresent": "b",
    "State": "u",
    "IsRechargeable": "b",
    "Capacity": "d",
    "Technology": "u",
    "WarningLevel": "u",
    "BatteryLevel": "u",
    "IconName": "s",
    "ChargeStartThreshold": "u",
    "ChargeEndThreshold": "u",
    "ChargeThresholdEnabled": "b",
    "ChargeThresholdSupported": "b",
    "ChargeThresholdSettingsSupported": "u",
    "ChargeStrategy": "u",
    "ChargeStrategiesSupported": "u",
    "VoltageMinDesign": "d",
    "VoltageMaxDesign": "d",
    "CapacityLevel": "s",
}

_WRAPPERS: Final[dict[str, Any]] = {
    "s": dbus.String,
    "u": dbus.UInt32,
    "t": dbus.UInt64,
    "i": dbus.Int32,
    "x": dbus.Int64,
    "b": dbus.Boolean,
    "d": dbus.Double,
}


def device_path(name: str) -> str:
    """Object path of the device ``name``, for example ``battery_BAT0``."""
    return DEVICE_PREFIX + name


def to_dbus_props(props: Props) -> dict[str, Any]:
    """Convert plain Python values to dbus-python types with the UPower signatures."""
    converted: dict[str, Any] = {}
    for key, value in props.items():
        try:
            wrapper = _WRAPPERS[DEVICE_SIGNATURES[key]]
        except KeyError:
            raise KeyError(f"unknown UPower device property {key!r}") from None
        converted[key] = wrapper(value)
    return dbus.Dictionary(converted, signature="sv")


def _plain(value: object) -> object:
    """Turn dbus-python values (str, int, float subclasses and containers) into builtins."""
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, str):
        return str(value)
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float):
        return float(value)
    if isinstance(value, Mapping):
        return {_plain(k): _plain(v) for k, v in value.items()}
    if isinstance(value, Sequence):
        return tuple(_plain(v) for v in value)
    return value


class PrivateSystemBus:
    """A private ``dbus-daemon`` used as the system bus. Needs the dbus-daemon binary."""

    def __init__(self) -> None:
        self._bus: PrivateDBus | None = None

    def start(self) -> None:
        bus = PrivateDBus(BusType.SYSTEM)
        bus.start()  # sets DBUS_SYSTEM_BUS_ADDRESS
        self._bus = bus
        # Import Gio here, not from battery_health._gi. That module loads Gtk 4, and dogtail
        # (e2e tests) needs Gtk 3 in the same process.
        import gi

        gi.require_version("Gio", "2.0")
        from gi.repository import Gio

        # First use of the Gio singleton, so it reads the variable we just set. Closing it
        # (bus stop) must not end the test process.
        Gio.bus_get_sync(Gio.BusType.SYSTEM, None).set_exit_on_close(False)

    def stop(self) -> None:
        if self._bus is not None:
            self._bus.stop()
            self._bus = None


class UPowerMock:
    """The ``upower`` dbusmock template. One instance can be stopped and started again."""

    def __init__(self) -> None:
        self._mock: SpawnedMock | None = None
        self._connection: Any = None

    # --- daemon lifecycle ---------------------------------------------------

    @property
    def running(self) -> bool:
        return self._mock is not None

    def start(self, *, on_battery: bool = False) -> Self:
        """Start the fake daemon. It owns ``org.freedesktop.UPower`` when this returns."""
        assert self._mock is None, "already running"
        self._connection = BusType.SYSTEM.get_connection()
        self._mock = SpawnedMock.spawn_with_template(
            "upower",
            {"OnBattery": dbus.Boolean(on_battery)},
            BusType.SYSTEM,
            stdout=subprocess.DEVNULL,
            stderr=2,  # the test process stderr; pytest captures it
        )
        return self

    def stop(self) -> None:
        """Stop the daemon. Returns after the bus name is free."""
        mock, self._mock = self._mock, None
        if mock is None:
            return
        mock.terminate()
        deadline = time.monotonic() + 5.0
        while self._connection.name_has_owner(BUS_NAME):
            if time.monotonic() > deadline:
                raise TimeoutError(f"{BUS_NAME} still has an owner")
            time.sleep(0.01)
        self._connection.close()
        self._connection = None

    def _main(self) -> Any:
        assert self._mock is not None, "mock is not running"
        return self._mock.obj

    def _device(self, path: str) -> Any:
        assert self._connection is not None, "mock is not running"
        return self._connection.get_object(BUS_NAME, path)

    # --- manager ------------------------------------------------------------

    def set_on_battery(self, on_battery: bool) -> None:
        self._main().Set(
            MAIN_IFACE, "OnBattery", dbus.Boolean(on_battery), dbus_interface=dbus.PROPERTIES_IFACE
        )

    # --- devices ------------------------------------------------------------

    def add_device(self, name: str, props: Props) -> str:
        """Add any device with exactly ``props`` and emit ``DeviceAdded``. Returns its path."""
        path = device_path(name)
        main = self._main()
        main.AddObject(
            path,
            DEVICE_IFACE,
            to_dbus_props(props),
            dbus.Array([], signature="(ssss)"),
            dbus_interface=MOCK_IFACE,
        )
        main.EmitSignal(MAIN_IFACE, "DeviceAdded", "o", [path], dbus_interface=MOCK_IFACE)
        return path

    def add_charging_battery(
        self, name: str, percentage: float = 40.0, seconds_to_full: int = 3600
    ) -> str:
        """Add a battery with the template defaults (state charging)."""
        return str(
            self._main().AddChargingBattery(
                name,
                f"Model {name}",
                percentage,
                dbus.Int64(seconds_to_full),
                dbus_interface=MOCK_IFACE,
            )
        )

    def add_discharging_battery(
        self, name: str, percentage: float = 60.0, seconds_to_empty: int = 7200
    ) -> str:
        """Add a battery with the template defaults (state discharging)."""
        return str(
            self._main().AddDischargingBattery(
                name,
                f"Model {name}",
                percentage,
                dbus.Int64(seconds_to_empty),
                dbus_interface=MOCK_IFACE,
            )
        )

    def add_ac(self, name: str = "line_power_AC") -> str:
        return str(self._main().AddAC(name, "AC", dbus_interface=MOCK_IFACE))

    def set_props(self, path: str, props: Props) -> None:
        """Change device properties. The mock emits one ``PropertiesChanged`` per property."""
        self._main().SetDeviceProperties(path, to_dbus_props(props), dbus_interface=MOCK_IFACE)

    def remove_device(self, path: str) -> None:
        """Remove the device and emit ``DeviceRemoved``."""
        self._main().RemoveDevice(path, dbus_interface=MOCK_IFACE)

    # --- history and call log ------------------------------------------------

    def patch_history(self, path: str, rows: Sequence[HistoryRow]) -> None:
        """Make ``GetHistory`` of the device return ``rows`` for every call.

        Without this a device has no ``GetHistory`` method (UnknownMethod error).
        """
        code = f"ret = {[tuple(row) for row in rows]!r}"
        self._device(path).AddMethod(
            DEVICE_IFACE, "GetHistory", "suu", "a(udu)", code, dbus_interface=MOCK_IFACE
        )

    def calls(self, path: str, method: str) -> list[tuple[object, ...]]:
        """Arguments of all logged calls of ``method`` on the device, oldest first."""
        raw = self._device(path).GetMethodCalls(method, dbus_interface=MOCK_IFACE)
        return [cast("tuple[object, ...]", _plain(args)) for _timestamp, args in raw]

    def clear_calls(self, path: str) -> None:
        self._device(path).ClearCalls(dbus_interface=MOCK_IFACE)
