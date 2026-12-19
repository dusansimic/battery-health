"""UPower device data model. Pure Python, no gi imports, so it is unit-testable."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import IntEnum
from typing import Literal, Self

# D-Bus property values are dynamic; callers must treat them as untrusted.
Props = dict[str, object]

HealthGrade = Literal["good", "fair", "poor", "unknown"]

HEALTH_GOOD = 80.0
HEALTH_FAIR = 60.0


class _SafeIntEnum(IntEnum):
    @classmethod
    def parse(cls, value: object) -> Self:
        if not isinstance(value, int | float | str):
            return cls(0)
        try:
            return cls(int(value))
        except ValueError:
            return cls(0)


class DeviceType(_SafeIntEnum):
    UNKNOWN = 0
    LINE_POWER = 1
    BATTERY = 2
    UPS = 3
    MONITOR = 4
    MOUSE = 5
    KEYBOARD = 6
    PDA = 7
    PHONE = 8
    MEDIA_PLAYER = 9
    TABLET = 10
    COMPUTER = 11
    GAMING_INPUT = 12
    PEN = 13
    TOUCHPAD = 14
    MODEM = 15
    NETWORK = 16
    HEADSET = 17
    SPEAKERS = 18
    HEADPHONES = 19
    VIDEO = 20
    OTHER_AUDIO = 21
    REMOTE_CONTROL = 22
    PRINTER = 23
    SCANNER = 24
    CAMERA = 25
    WEARABLE = 26
    TOY = 27
    BLUETOOTH_GENERIC = 28

    @property
    def label(self) -> str:
        return _TYPE_LABELS.get(self, self.name.replace("_", " ").capitalize())


_TYPE_LABELS: dict[DeviceType, str] = {
    DeviceType.UNKNOWN: "Unknown device",
    DeviceType.LINE_POWER: "AC adapter",
    DeviceType.BATTERY: "Battery",
    DeviceType.UPS: "UPS",
    DeviceType.PDA: "PDA",
    DeviceType.BLUETOOTH_GENERIC: "Bluetooth device",
}


class State(_SafeIntEnum):
    UNKNOWN = 0
    CHARGING = 1
    DISCHARGING = 2
    EMPTY = 3
    FULLY_CHARGED = 4
    PENDING_CHARGE = 5
    PENDING_DISCHARGE = 6

    @property
    def label(self) -> str:
        return _STATE_LABELS[self]

    @property
    def css_class(self) -> str:
        return _STATE_CSS[self]


_STATE_LABELS: dict[State, str] = {
    State.UNKNOWN: "Unknown",
    State.CHARGING: "Charging",
    State.DISCHARGING: "Discharging",
    State.EMPTY: "Empty",
    State.FULLY_CHARGED: "Fully charged",
    State.PENDING_CHARGE: "Not charging",
    State.PENDING_DISCHARGE: "Pending discharge",
}

_STATE_CSS: dict[State, str] = {
    State.UNKNOWN: "state-pending",
    State.CHARGING: "state-charging",
    State.DISCHARGING: "state-discharging",
    State.EMPTY: "state-empty",
    State.FULLY_CHARGED: "state-full",
    State.PENDING_CHARGE: "state-pending",
    State.PENDING_DISCHARGE: "state-pending",
}


class Technology(_SafeIntEnum):
    UNKNOWN = 0
    LITHIUM_ION = 1
    LITHIUM_POLYMER = 2
    LITHIUM_IRON_PHOSPHATE = 3
    LEAD_ACID = 4
    NICKEL_CADMIUM = 5
    NICKEL_METAL_HYDRIDE = 6

    @property
    def label(self) -> str:
        return _TECH_LABELS[self]


_TECH_LABELS: dict[Technology, str] = {
    Technology.UNKNOWN: "Unknown",
    Technology.LITHIUM_ION: "Lithium-ion",
    Technology.LITHIUM_POLYMER: "Lithium polymer",
    Technology.LITHIUM_IRON_PHOSPHATE: "Lithium iron phosphate",
    Technology.LEAD_ACID: "Lead acid",
    Technology.NICKEL_CADMIUM: "Nickel cadmium",
    Technology.NICKEL_METAL_HYDRIDE: "Nickel metal hydride",
}


class BatteryLevel(_SafeIntEnum):
    UNKNOWN = 0
    NONE = 1  # device reports an exact percentage
    LOW = 3
    CRITICAL = 4
    NORMAL = 6
    HIGH = 7
    FULL = 8

    @property
    def label(self) -> str:
        return self.name.capitalize()

    @property
    def steps(self) -> int:
        """Coarse level as 0..4 bar steps."""
        return {
            BatteryLevel.CRITICAL: 1,
            BatteryLevel.LOW: 2,
            BatteryLevel.NORMAL: 3,
            BatteryLevel.HIGH: 3,
            BatteryLevel.FULL: 4,
        }.get(self, 0)


class WarningLevel(_SafeIntEnum):
    UNKNOWN = 0
    NONE = 1
    DISCHARGING = 2
    LOW = 3
    CRITICAL = 4
    ACTION = 5

    @property
    def label(self) -> str:
        return self.name.capitalize()


# D-Bus property name -> (field name, converter)
_PROPS: dict[str, tuple[str, Callable[..., object]]] = {
    "NativePath": ("native_path", str),
    "Vendor": ("vendor", str),
    "Model": ("model", str),
    "Serial": ("serial", str),
    "UpdateTime": ("update_time", int),
    "Type": ("type", DeviceType.parse),
    "PowerSupply": ("power_supply", bool),
    "HasHistory": ("has_history", bool),
    "Online": ("online", bool),
    "Energy": ("energy", float),
    "EnergyEmpty": ("energy_empty", float),
    "EnergyFull": ("energy_full", float),
    "EnergyFullDesign": ("energy_full_design", float),
    "EnergyRate": ("energy_rate", float),
    "Voltage": ("voltage", float),
    "ChargeCycles": ("charge_cycles", int),
    "TimeToEmpty": ("time_to_empty", int),
    "TimeToFull": ("time_to_full", int),
    "Percentage": ("percentage", float),
    "Temperature": ("temperature", float),
    "IsPresent": ("is_present", bool),
    "State": ("state", State.parse),
    "IsRechargeable": ("is_rechargeable", bool),
    "Capacity": ("capacity", float),
    "Technology": ("technology", Technology.parse),
    "WarningLevel": ("warning_level", WarningLevel.parse),
    "BatteryLevel": ("battery_level", BatteryLevel.parse),
    "IconName": ("icon_name", str),
    "ChargeStartThreshold": ("charge_start_threshold", int),
    "ChargeEndThreshold": ("charge_end_threshold", int),
    "ChargeThresholdEnabled": ("charge_threshold_enabled", bool),
    "ChargeThresholdSupported": ("charge_threshold_supported", bool),
    "VoltageMinDesign": ("voltage_min_design", float),
    "VoltageMaxDesign": ("voltage_max_design", float),
    "CapacityLevel": ("capacity_level", str),
}


@dataclass(frozen=True, slots=True)
class DeviceSnapshot:
    object_path: str
    native_path: str = ""
    vendor: str = ""
    model: str = ""
    serial: str = ""
    update_time: int = 0
    type: DeviceType = DeviceType.UNKNOWN
    power_supply: bool = False
    has_history: bool = False
    online: bool = False
    energy: float = 0.0
    energy_empty: float = 0.0
    energy_full: float = 0.0
    energy_full_design: float = 0.0
    energy_rate: float = 0.0
    voltage: float = 0.0
    charge_cycles: int = -1
    time_to_empty: int = 0
    time_to_full: int = 0
    percentage: float = 0.0
    temperature: float = 0.0
    is_present: bool = False
    state: State = State.UNKNOWN
    is_rechargeable: bool = False
    capacity: float = 0.0
    technology: Technology = Technology.UNKNOWN
    warning_level: WarningLevel = WarningLevel.UNKNOWN
    battery_level: BatteryLevel = BatteryLevel.UNKNOWN
    icon_name: str = ""
    charge_start_threshold: int = 0
    charge_end_threshold: int = 0
    charge_threshold_enabled: bool = False
    charge_threshold_supported: bool = False
    voltage_min_design: float = 0.0
    voltage_max_design: float = 0.0
    capacity_level: str = ""

    @classmethod
    def from_props(cls, object_path: str, props: Props) -> DeviceSnapshot:
        kwargs: dict[str, object] = {}
        for dbus_name, (field_name, convert) in _PROPS.items():
            if dbus_name not in props:
                continue
            try:
                kwargs[field_name] = convert(props[dbus_name])
            except TypeError, ValueError:
                continue
        return cls(object_path=object_path, **kwargs)  # pyright: ignore[reportArgumentType]

    # --- identity -------------------------------------------------------

    @property
    def display_name(self) -> str:
        if self.type == DeviceType.BATTERY and self.power_supply:
            return "Laptop battery"
        return self.type.label

    @property
    def subtitle(self) -> str:
        parts = [p for p in (self.vendor.strip(), self.model.strip()) if p]
        if self.technology != Technology.UNKNOWN:
            return f"{' '.join(parts) or 'Unknown model'} · {self.technology.label}"
        return " ".join(parts)

    @property
    def is_system_battery(self) -> bool:
        return self.type == DeviceType.BATTERY and self.power_supply

    @property
    def sort_key(self) -> tuple[int, str, str]:
        if self.is_system_battery:
            rank = 0
        elif self.type == DeviceType.UPS:
            rank = 1
        else:
            rank = 2
        return (rank, self.display_name.lower(), self.object_path)

    # --- charge ---------------------------------------------------------

    @property
    def is_coarse(self) -> bool:
        """True when the device only reports a coarse level, not an exact percentage."""
        return self.battery_level not in (BatteryLevel.UNKNOWN, BatteryLevel.NONE)

    @property
    def time_remaining_s(self) -> int:
        if self.state == State.CHARGING:
            return max(0, self.time_to_full)
        if self.state == State.DISCHARGING:
            return max(0, self.time_to_empty)
        return 0

    @property
    def time_remaining_label(self) -> str:
        if self.state == State.CHARGING:
            return "until full"
        if self.state == State.DISCHARGING:
            return "remaining"
        return ""

    # --- health ---------------------------------------------------------

    @property
    def has_design_data(self) -> bool:
        return self.energy_full_design > 0 and self.energy_full > 0

    @property
    def raw_ratio(self) -> float | None:
        """Full / design capacity in percent, not clamped."""
        if not self.has_design_data:
            return None
        return self.energy_full / self.energy_full_design * 100.0

    @property
    def health_pct(self) -> float | None:
        if not self.has_design_data:
            return None
        if self.capacity > 0:
            return min(100.0, self.capacity)
        ratio = self.raw_ratio
        return None if ratio is None else min(100.0, ratio)

    @property
    def exceeds_design(self) -> bool:
        ratio = self.raw_ratio
        return ratio is not None and ratio > 100.5

    @property
    def wear_wh(self) -> float | None:
        if not self.has_design_data:
            return None
        return max(0.0, self.energy_full_design - self.energy_full)

    @property
    def health_grade(self) -> HealthGrade:
        health = self.health_pct
        if health is None:
            return "unknown"
        if health >= HEALTH_GOOD:
            return "good"
        if health >= HEALTH_FAIR:
            return "fair"
        return "poor"

    @property
    def health_label(self) -> str:
        return {"good": "Good", "fair": "Fair", "poor": "Poor", "unknown": "Unknown"}[
            self.health_grade
        ]


def is_battery_device(snapshot: DeviceSnapshot) -> bool:
    """Whether the device belongs in the battery list (excludes AC adapters)."""
    if snapshot.type == DeviceType.LINE_POWER:
        return False
    if snapshot.type == DeviceType.UNKNOWN:
        return snapshot.percentage > 0 or snapshot.is_coarse
    return True


HistoryPoint = tuple[int, float, State]


def clean_history(raw: list[tuple[int, float, int]]) -> list[HistoryPoint]:
    """Sort history ascending by time and drop UPower's empty placeholder points."""
    points: list[HistoryPoint] = []
    for ts, value, state in raw:
        parsed = State.parse(state)
        if ts <= 0 or (parsed == State.UNKNOWN and value == 0):
            continue
        points.append((int(ts), float(value), parsed))
    points.sort(key=lambda p: p[0])
    return points
