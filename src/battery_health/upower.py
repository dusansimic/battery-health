"""Asynchronous UPower client on top of Gio D-Bus.

UPowerGlib is deliberately not used: its Python bindings segfault in
``Client.get_devices2()``.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import ClassVar, cast

from ._gi import Gio, GLib, GObject
from .model import DeviceSnapshot, HistoryPoint, Props, clean_history

log = logging.getLogger(__name__)

BUS_NAME = "org.freedesktop.UPower"
MANAGER_PATH = "/org/freedesktop/UPower"
MANAGER_IFACE = "org.freedesktop.UPower"
DEVICE_IFACE = "org.freedesktop.UPower.Device"

DEBUG = os.environ.get("BATTERY_HEALTH_DEBUG") == "1"

HistoryCallback = Callable[[list[HistoryPoint]], None]


def _unpack(variant: GLib.Variant) -> object:
    """``GLib.Variant.unpack()`` is typed ``Any``; D-Bus data is untrusted, so use ``object``."""
    return cast("object", variant.unpack())


def _unpack_reply(variant: GLib.Variant) -> object:
    """Return the single value of a one-element reply tuple such as ``(as)``."""
    reply = _unpack(variant)
    items = cast("tuple[object, ...]", reply) if isinstance(reply, tuple) else ()
    if len(items) != 1:
        raise TypeError(f"unexpected D-Bus reply: {reply!r}")
    return items[0]


def _cached_props(proxy: Gio.DBusProxy) -> Props:
    props: Props = {}
    for name in proxy.get_cached_property_names() or []:
        value = proxy.get_cached_property(name)
        if value is not None:
            props[name] = _unpack(value)
    return props


class DeviceProxy(GObject.Object):
    """One UPower device. Emits ``changed`` whenever its properties change."""

    __gsignals__: ClassVar[dict[str, tuple[GObject.SignalFlags, type | None, tuple[type, ...]]]] = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, proxy: Gio.DBusProxy) -> None:
        super().__init__()
        self._proxy: Gio.DBusProxy = proxy
        self.path: str = proxy.get_object_path()
        self.snapshot: DeviceSnapshot = DeviceSnapshot.from_props(self.path, _cached_props(proxy))
        self._handler: int = proxy.connect("g-properties-changed", self._on_properties_changed)
        if DEBUG:
            log.debug("device %s: %s", self.path, self.snapshot)

    def _on_properties_changed(self, proxy: Gio.DBusProxy, *_args: object) -> None:
        self.snapshot = DeviceSnapshot.from_props(self.path, _cached_props(proxy))
        if DEBUG:
            log.debug(
                "changed %s: state=%s pct=%.1f rate=%.2f",
                self.path,
                self.snapshot.state.name,
                self.snapshot.percentage,
                self.snapshot.energy_rate,
            )
        self.emit("changed")

    def dispose(self) -> None:
        if self._handler:
            self._proxy.disconnect(self._handler)
            self._handler = 0

    def refresh(self) -> None:
        """Ask upowerd to re-read the device. Errors are ignored (method may be restricted)."""

        def done(proxy: Gio.DBusProxy, result: Gio.AsyncResult) -> None:
            try:
                proxy.call_finish(result)
            except GLib.Error as err:
                log.debug("Refresh(%s) failed: %s", self.path, err.message)

        self._proxy.call("Refresh", None, Gio.DBusCallFlags.NONE, -1, None, done)

    def get_history(
        self, kind: str, timespan_s: int, resolution: int, callback: HistoryCallback
    ) -> None:
        """Fetch ``kind`` ("charge" or "rate") history; callback gets sorted points."""

        def done(proxy: Gio.DBusProxy, result: Gio.AsyncResult) -> None:
            try:
                # GetHistory returns a(udu): (time, value, state) triples
                raw = cast("list[tuple[int, float, int]]", _unpack_reply(proxy.call_finish(result)))
            except GLib.Error as err:
                log.warning("GetHistory(%s, %s) failed: %s", self.path, kind, err.message)
                raw = []
            callback(clean_history(raw))

        self._proxy.call(
            "GetHistory",
            GLib.Variant("(suu)", (kind, timespan_s, resolution)),
            Gio.DBusCallFlags.NONE,
            -1,
            None,
            done,
        )


class UPowerClient(GObject.Object):
    """Tracks UPower devices and the daemon itself.

    Signals:
        device-added(DeviceProxy), device-removed(str path),
        ac-changed(bool online), status-changed(str status)

    ``status`` is one of "connecting", "ready" (initial devices loaded) or "unavailable".
    """

    __gsignals__: ClassVar[dict[str, tuple[GObject.SignalFlags, type | None, tuple[type, ...]]]] = {
        "device-added": (GObject.SignalFlags.RUN_FIRST, None, (GObject.Object,)),
        "device-removed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "ac-changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
        "status-changed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self) -> None:
        super().__init__()
        self.devices: dict[str, DeviceProxy] = {}
        self.status: str = "connecting"
        self.ac_online: bool = False
        self._manager: Gio.DBusProxy | None = None
        self._pending: set[str] = set()
        self._watch_id: int = 0

    @property
    def available(self) -> bool:
        return self.status == "ready"

    def start(self) -> None:
        self._set_status("connecting")
        self._watch_id = Gio.bus_watch_name(
            Gio.BusType.SYSTEM,
            BUS_NAME,
            Gio.BusNameWatcherFlags.NONE,
            self._on_name_appeared,
            self._on_name_vanished,
        )

    def stop(self) -> None:
        if self._watch_id:
            Gio.bus_unwatch_name(self._watch_id)
            self._watch_id = 0
        self._clear()

    def refresh_all(self) -> None:
        for device in self.devices.values():
            device.refresh()

    # --- daemon lifecycle -------------------------------------------------

    def _on_name_appeared(self, _conn: Gio.DBusConnection, _name: str, _owner: str) -> None:
        log.debug("UPower appeared")
        Gio.DBusProxy.new_for_bus(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            BUS_NAME,
            MANAGER_PATH,
            MANAGER_IFACE,
            None,
            self._on_manager_ready,
        )

    def _on_name_vanished(self, _conn: Gio.DBusConnection | None, _name: str) -> None:
        log.debug("UPower vanished")
        self._clear()
        self._set_status("unavailable")

    def _set_status(self, status: str) -> None:
        if status != self.status:
            self.status = status
            self.emit("status-changed", status)

    def _clear(self) -> None:
        self._pending.clear()
        for path in list(self.devices):
            self._remove_device(path)
        self._manager = None

    def _on_manager_ready(self, _source: object, result: Gio.AsyncResult) -> None:
        try:
            manager = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error as err:
            log.error("cannot connect to UPower: %s", err.message)
            self._set_status("unavailable")
            return
        self._manager = manager
        manager.connect("g-signal", self._on_manager_signal)
        manager.connect("g-properties-changed", self._on_manager_properties_changed)
        self._update_ac()
        manager.call(
            "EnumerateDevices", None, Gio.DBusCallFlags.NONE, -1, None, self._on_enumerated
        )

    def _on_manager_properties_changed(self, *_args: object) -> None:
        self._update_ac()

    def _update_ac(self) -> None:
        if self._manager is None:
            return
        on_battery = self._manager.get_cached_property("OnBattery")
        online = on_battery is not None and not _unpack(on_battery)
        if online != self.ac_online:
            self.ac_online = online
            self.emit("ac-changed", online)

    def _on_enumerated(self, proxy: Gio.DBusProxy, result: Gio.AsyncResult) -> None:
        try:
            paths = cast("list[str]", _unpack_reply(proxy.call_finish(result)))
        except GLib.Error as err:
            log.error("EnumerateDevices failed: %s", err.message)
            self._set_status("unavailable")
            return
        for path in paths:
            self._add_device(path)
        self._check_ready()

    def _check_ready(self) -> None:
        if not self._pending and self._manager is not None:
            self._set_status("ready")

    def _on_manager_signal(
        self, _proxy: Gio.DBusProxy, _sender: str, signal: str, params: GLib.Variant
    ) -> None:
        if signal not in ("DeviceAdded", "DeviceRemoved"):
            return
        path = cast("str", _unpack_reply(params))
        if signal == "DeviceAdded":
            self._add_device(path)
        else:
            self._remove_device(path)

    # --- devices ------------------------------------------------------------

    def _add_device(self, path: str) -> None:
        if path in self.devices or path in self._pending:
            return
        self._pending.add(path)
        Gio.DBusProxy.new_for_bus(
            Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.NONE,
            None,
            BUS_NAME,
            path,
            DEVICE_IFACE,
            None,
            self._on_device_ready,
            path,
        )

    def _on_device_ready(self, _source: object, result: Gio.AsyncResult, path: str) -> None:
        if path not in self._pending:  # removed while the proxy was being created
            return
        self._pending.discard(path)
        try:
            proxy = Gio.DBusProxy.new_for_bus_finish(result)
        except GLib.Error as err:
            log.warning("cannot create proxy for %s: %s", path, err.message)
        else:
            device = DeviceProxy(proxy)
            self.devices[path] = device
            self.emit("device-added", device)
        if self.status == "connecting":
            self._check_ready()

    def _remove_device(self, path: str) -> None:
        self._pending.discard(path)
        device = self.devices.pop(path, None)
        if device is not None:
            device.dispose()
            self.emit("device-removed", path)
