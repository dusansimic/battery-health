"""Overview card for a single battery device."""

from __future__ import annotations

from typing import ClassVar

from .. import format as fmt
from .._gi import GObject, Gtk, Pango
from ..model import DeviceSnapshot, DeviceType, State
from ..upower import DeviceProxy
from .charge_bar import ChargeBar

HEALTH_CLASSES = ("health-good", "health-fair", "health-poor", "health-unknown")
STATE_CLASSES = (
    "state-charging",
    "state-discharging",
    "state-full",
    "state-empty",
    "state-pending",
)


def state_text(s: DeviceSnapshot) -> tuple[str, str]:
    """Label and CSS class for the state pill."""
    if s.type == DeviceType.BATTERY and not s.is_present:
        return "Not present", "state-empty"
    if s.state == State.PENDING_CHARGE and s.charge_threshold_enabled:
        return "Holding at limit", "state-pending"
    return s.state.label, s.state.css_class


def set_exclusive_class(widget: Gtk.Widget, classes: tuple[str, ...], active: str) -> None:
    for cls in classes:
        if cls != active:
            widget.remove_css_class(cls)
    widget.add_css_class(active)


class StatTile(Gtk.Box):
    def __init__(self, caption: str) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.add_css_class("stat-tile")
        self.set_hexpand(True)
        cap = Gtk.Label(label=caption.upper(), xalign=0)
        cap.add_css_class("stat-caption")
        self.value: Gtk.Label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.value.add_css_class("stat-value")
        self.append(cap)
        self.append(self.value)


class DeviceCard(Gtk.Button):
    __gsignals__: ClassVar[dict[str, tuple[GObject.SignalFlags, type | None, tuple[type, ...]]]] = {
        "open": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, device: DeviceProxy) -> None:
        super().__init__()
        self.device: DeviceProxy = device
        self.add_css_class("card")
        self.add_css_class("device-card")
        self.set_size_request(320, -1)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.set_margin_top(18)
        root.set_margin_bottom(18)
        root.set_margin_start(18)
        root.set_margin_end(18)
        self.set_child(root)

        # header: icon, name, state pill
        header = Gtk.Box(spacing=12)
        self.icon: Gtk.Image = Gtk.Image(pixel_size=32)
        self.icon.add_css_class("device-icon")
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.title: Gtk.Label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("heading")
        self.subtitle: Gtk.Label = Gtk.Label(xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.subtitle.add_css_class("caption")
        self.subtitle.add_css_class("dim-label")
        names.append(self.title)
        names.append(self.subtitle)
        self.pill: Gtk.Label = Gtk.Label(valign=Gtk.Align.CENTER)
        self.pill.add_css_class("state-pill")
        header.append(self.icon)
        header.append(names)
        header.append(self.pill)
        root.append(header)

        # level: big number + time / rate
        level = Gtk.Box(spacing=12)
        self.level: Gtk.Label = Gtk.Label(xalign=0)
        self.level.add_css_class("battery-level")
        self.detail: Gtk.Label = Gtk.Label(xalign=0, valign=Gtk.Align.END, hexpand=True, wrap=True)
        self.detail.set_margin_bottom(8)
        self.detail.add_css_class("dim-label")
        level.append(self.level)
        level.append(self.detail)
        root.append(level)

        self.bar: ChargeBar = ChargeBar()
        self.limit: Gtk.Label = Gtk.Label(xalign=1)
        self.limit.add_css_class("caption")
        self.limit.add_css_class("limit-label")
        bar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        bar_box.append(self.bar)
        bar_box.append(self.limit)
        root.append(bar_box)

        # stats
        stats = Gtk.Box(spacing=8, homogeneous=True)
        self.health: StatTile = StatTile("Health")
        self.cycles: StatTile = StatTile("Cycles")
        self.capacity: StatTile = StatTile("Full / design")
        for tile in (self.health, self.cycles, self.capacity):
            stats.append(tile)
        root.append(stats)

        self.connect("clicked", self._on_clicked)
        self._handler: int = device.connect("changed", lambda *_: self.update())
        self.update()

    def _on_clicked(self, _button: Gtk.Button) -> None:
        self.emit("open")

    def disconnect_device(self) -> None:
        if self._handler:
            self.device.disconnect(self._handler)
            self._handler = 0

    def update(self) -> None:
        s = self.device.snapshot
        self.icon.set_from_icon_name(s.icon_name or "battery-missing-symbolic")
        self.title.set_label(s.display_name)
        self.subtitle.set_label(s.subtitle or s.native_path or "")
        self.subtitle.set_visible(bool(self.subtitle.get_label()))

        pill_text, pill_class = state_text(s)
        self.pill.set_label(pill_text)
        set_exclusive_class(self.pill, STATE_CLASSES, pill_class)

        detail: list[str] = []
        if s.is_coarse:
            self.level.set_label(s.battery_level.label)
            self.bar.set_steps(s.battery_level.steps)
            detail.append("Approximate level")
        else:
            self.level.set_label(f"{s.percentage:.0f}%")
            limit = s.charge_end_threshold if s.charge_threshold_enabled else None
            self.bar.set_level(s.percentage, limit)
        if s.time_remaining_s > 0:
            detail.append(f"{fmt.duration(s.time_remaining_s)} {s.time_remaining_label}")
        if s.energy_rate > 0 and s.state in (State.CHARGING, State.DISCHARGING):
            detail.append(fmt.power(s.energy_rate))
        self.detail.set_label(" · ".join(detail))

        show_limit = s.charge_threshold_enabled and not s.is_coarse
        self.limit.set_visible(show_limit)
        if show_limit:
            self.limit.set_label(f"Charge limit {s.charge_end_threshold} %")

        health = s.health_pct
        if health is None:
            self.health.value.set_label("Unknown")
        else:
            self.health.value.set_label(f"{health:.0f} % {s.health_label}")
        set_exclusive_class(self.health, HEALTH_CLASSES, f"health-{s.health_grade}")

        self.cycles.set_visible(s.charge_cycles >= 0)
        self.cycles.value.set_label(str(s.charge_cycles))
        self.capacity.set_visible(s.has_design_data)
        if s.has_design_data:
            self.capacity.value.set_label(f"{s.energy_full:.1f} / {s.energy_full_design:.1f} Wh")

        level_text = s.battery_level.label if s.is_coarse else f"{s.percentage:.0f} percent"
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            [f"{s.display_name}, {level_text}, {pill_text}, health {s.health_label}"],
        )
