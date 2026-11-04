"""Detail page: all properties of one device plus history graphs."""

from __future__ import annotations

from collections.abc import Callable

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from .. import format as fmt  # noqa: E402
from ..model import DeviceSnapshot, Technology, WarningLevel  # noqa: E402
from ..upower import DeviceProxy  # noqa: E402
from .charge_bar import ChargeBar  # noqa: E402
from .device_card import HEALTH_CLASSES, set_exclusive_class, state_text  # noqa: E402
from .history_graph import HistoryGraph  # noqa: E402

Getter = Callable[[DeviceSnapshot], str | None]

RANGES = (3600, 6 * 3600, 86400, 7 * 86400)
DEFAULT_RANGE = 86400
HISTORY_REFRESH_S = 60


def _time_row(s: DeviceSnapshot) -> str | None:
    if s.time_remaining_s <= 0:
        return None
    return f"{fmt.duration(s.time_remaining_s)} {s.time_remaining_label}"


def _health(s: DeviceSnapshot) -> str | None:
    h = s.health_pct
    return None if h is None else f"{fmt.percent(h)} · {s.health_label}"


def _raw_ratio(s: DeviceSnapshot) -> str | None:
    r = s.raw_ratio
    return None if r is None else fmt.percent(r, 1)


def _design_voltage(s: DeviceSnapshot) -> str | None:
    lo, hi = s.voltage_min_design, s.voltage_max_design
    if lo > 0 and hi > 0:
        return f"{fmt.voltage(lo)} – {fmt.voltage(hi)}"
    if lo > 0:
        return f"min {fmt.voltage(lo)}"
    return None


def _nonempty(value: str) -> str | None:
    value = value.strip()
    return value or None


# (group title, [(row title, getter)])
SECTIONS: list[tuple[str, list[tuple[str, Getter]]]] = [
    (
        "Charge",
        [
            ("State", lambda s: state_text(s)[0]),
            ("Level", lambda s: s.battery_level.label if s.is_coarse else None),
            ("Percentage", lambda s: None if s.is_coarse else fmt.percent(s.percentage)),
            (
                "Energy",
                lambda s: (
                    f"{fmt.energy(s.energy)} of {fmt.energy(s.energy_full)}"
                    if s.energy_full > 0
                    else None
                ),
            ),
            (
                "Power",
                lambda s: fmt.power(s.energy_rate) if s.energy_rate > 0 else None,
            ),
            ("Voltage", lambda s: fmt.voltage(s.voltage) if s.voltage > 0 else None),
            ("Time", _time_row),
            (
                "Warning",
                lambda s: (
                    s.warning_level.label
                    if s.warning_level not in (WarningLevel.UNKNOWN, WarningLevel.NONE)
                    else None
                ),
            ),
        ],
    ),
    (
        "Health",
        [
            ("Health", _health),
            ("Full ÷ design (raw)", _raw_ratio),
            (
                "Full / design capacity",
                lambda s: (
                    f"{fmt.energy(s.energy_full)} / {fmt.energy(s.energy_full_design)}"
                    if s.has_design_data
                    else None
                ),
            ),
            ("Wear", lambda s: None if s.wear_wh is None else fmt.energy(s.wear_wh)),
            ("Charge cycles", lambda s: str(s.charge_cycles) if s.charge_cycles >= 0 else None),
            (
                "Capacity level",
                lambda s: (
                    s.capacity_level if s.capacity_level and s.capacity_level != "Unknown" else None
                ),
            ),
            (
                "Technology",
                lambda s: s.technology.label if s.technology != Technology.UNKNOWN else None,
            ),
            (
                "Temperature",
                lambda s: f"{s.temperature:.1f} °C" if s.temperature != 0 else None,
            ),
            ("Design voltage", _design_voltage),
        ],
    ),
    (
        "Charge Limits",
        [
            (
                "Start charging below",
                lambda s: (
                    fmt.percent(s.charge_start_threshold) if s.charge_threshold_supported else None
                ),
            ),
            (
                "Stop charging at",
                lambda s: (
                    fmt.percent(s.charge_end_threshold) if s.charge_threshold_supported else None
                ),
            ),
            (
                "Limits enabled",
                lambda s: (
                    ("Yes" if s.charge_threshold_enabled else "No")
                    if s.charge_threshold_supported
                    else None
                ),
            ),
        ],
    ),
    (
        "Device",
        [
            ("Vendor", lambda s: _nonempty(s.vendor)),
            ("Model", lambda s: _nonempty(s.model)),
            ("Serial", lambda s: _nonempty(s.serial)),
            ("Native path", lambda s: _nonempty(s.native_path)),
            ("D-Bus path", lambda s: s.object_path),
            ("Last update", lambda s: fmt.ago(s.update_time)),
        ],
    ),
]


class InfoRow(Adw.ActionRow):
    def __init__(self, title: str, getter: Getter) -> None:
        super().__init__(title=title)
        self.getter = getter
        self.value = Gtk.Label(
            xalign=1, selectable=True, ellipsize=Pango.EllipsizeMode.MIDDLE, max_width_chars=48
        )
        self.value.add_css_class("dim-label")
        self.add_suffix(self.value)

    def update(self, s: DeviceSnapshot) -> bool:
        text = self.getter(s)
        self.set_visible(text is not None)
        if text is not None:
            self.value.set_label(text)
            self.value.set_tooltip_text(text)
        return text is not None


class GraphCard(Gtk.Box):
    def __init__(self, title: str, graph: HistoryGraph) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.add_css_class("card")
        self.add_css_class("graph-card")
        label = Gtk.Label(label=title, xalign=0)
        label.add_css_class("heading")
        self.append(label)
        self.append(graph)


class DetailPage(Adw.NavigationPage):
    def __init__(self, device: DeviceProxy) -> None:
        super().__init__(title=device.snapshot.display_name, tag=device.path)
        self.device = device
        self._range = DEFAULT_RANGE
        self._timer = 0
        self._generation = 0

        view = Adw.ToolbarView()
        view.add_top_bar(Adw.HeaderBar())
        prefs = Adw.PreferencesPage()
        view.set_content(prefs)
        self.set_child(view)

        # hero
        hero_group = Adw.PreferencesGroup()
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero.add_css_class("detail-hero")
        top = Gtk.Box(spacing=16)
        self.icon = Gtk.Image(pixel_size=56)
        self.level = Gtk.Label(xalign=0)
        self.level.add_css_class("battery-level")
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
        self.subtitle = Gtk.Label(xalign=0)
        self.subtitle.add_css_class("dim-label")
        texts.append(self.level)
        texts.append(self.subtitle)
        self.health_badge = Gtk.Label(valign=Gtk.Align.CENTER)
        self.health_badge.add_css_class("health-badge")
        top.append(self.icon)
        top.append(texts)
        top.append(self.health_badge)
        self.bar = ChargeBar()
        self.exceeds = Gtk.Label(
            label="This battery reports more capacity than its design value. "
            "UPower caps health at 100 %.",
            xalign=0,
            wrap=True,
        )
        self.exceeds.add_css_class("caption")
        self.exceeds.add_css_class("dim-label")
        hero.append(top)
        hero.append(self.bar)
        hero.append(self.exceeds)
        hero_group.add(hero)
        prefs.add(hero_group)

        # property groups
        self.groups: list[tuple[Adw.PreferencesGroup, list[InfoRow]]] = []
        for title, rows in SECTIONS:
            group = Adw.PreferencesGroup(title=title)
            info_rows = [InfoRow(row_title, getter) for row_title, getter in rows]
            for row in info_rows:
                group.add(row)
            prefs.add(group)
            self.groups.append((group, info_rows))

        # history
        self.history_group = Adw.PreferencesGroup(title="History")
        toggles = Adw.ToggleGroup(valign=Gtk.Align.CENTER)
        toggles.add_css_class("round")
        for span in RANGES:
            toggles.add(Adw.Toggle(label=fmt.span(span), name=str(span)))
        toggles.set_active_name(str(self._range))
        toggles.connect("notify::active-name", self._on_range_changed)
        self.history_group.set_header_suffix(toggles)
        self.charge_graph = HistoryGraph("%", y_max=100)
        self.rate_graph = HistoryGraph("W")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(GraphCard("Charge", self.charge_graph))
        box.append(GraphCard("Power", self.rate_graph))
        legend = Gtk.Box(spacing=16, halign=Gtk.Align.CENTER)
        for text, css in (
            ("Charging", "legend-charging"),
            ("Discharging", "legend-discharging"),
            ("Fully charged", "legend-full"),
        ):
            item = Gtk.Label(label=f"● {text}")
            item.add_css_class("caption")
            item.add_css_class(css)
            legend.append(item)
        box.append(legend)
        self.history_group.add(box)
        prefs.add(self.history_group)

        self._handler = device.connect("changed", lambda *_: self.update())
        self.connect("showing", lambda *_: self._start_history())
        self.connect("hidden", lambda *_: self._stop_history())
        self.update()

    # --- updates -------------------------------------------------------------

    def update(self) -> None:
        s = self.device.snapshot
        self.set_title(s.display_name)
        self.icon.set_from_icon_name(s.icon_name or "battery-missing-symbolic")
        pill, _ = state_text(s)
        if s.is_coarse:
            self.level.set_label(s.battery_level.label)
            self.bar.set_steps(s.battery_level.steps)
        else:
            self.level.set_label(f"{s.percentage:.0f}%")
            self.bar.set_level(
                s.percentage, s.charge_end_threshold if s.charge_threshold_enabled else None
            )
        sub = [pill]
        if s.time_remaining_s > 0:
            sub.append(f"{fmt.duration(s.time_remaining_s)} {s.time_remaining_label}")
        if s.subtitle:
            sub.append(s.subtitle)
        self.subtitle.set_label(" · ".join(sub))

        health = s.health_pct
        self.health_badge.set_label(
            "Health unknown" if health is None else f"{health:.0f} % {s.health_label}"
        )
        set_exclusive_class(self.health_badge, HEALTH_CLASSES, f"health-{s.health_grade}")
        self.exceeds.set_visible(s.exceeds_design)

        for group, rows in self.groups:
            visible = [row.update(s) for row in rows]
            group.set_visible(any(visible))
        self.history_group.set_visible(s.has_history)

    def _on_range_changed(self, toggles: Adw.ToggleGroup, _pspec: object) -> None:
        name = toggles.get_active_name()
        if name:
            self._range = int(name)
            self._fetch_history()

    def _start_history(self) -> None:
        self._fetch_history()
        if not self._timer:
            self._timer = GLib.timeout_add_seconds(HISTORY_REFRESH_S, self._on_timer)

    def _stop_history(self) -> None:
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        if self._handler:
            self.device.disconnect(self._handler)
            self._handler = 0

    def _on_timer(self) -> bool:
        self._fetch_history()
        return GLib.SOURCE_CONTINUE

    def _fetch_history(self) -> None:
        if not self.device.snapshot.has_history:
            return
        width = self.charge_graph.get_width() or 800
        resolution = max(50, min(400, width // 4))
        span = self._range
        self._generation += 1
        gen = self._generation

        def apply(graph: HistoryGraph) -> Callable[[list], None]:
            def cb(points: list) -> None:
                if gen == self._generation:  # drop stale responses
                    graph.set_points(points, span)

            return cb

        self.device.get_history("charge", span, resolution, apply(self.charge_graph))
        self.device.get_history("rate", span, resolution, apply(self.rate_graph))
