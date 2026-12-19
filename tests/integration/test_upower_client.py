"""UPowerClient against a fake UPower daemon (python-dbusmock) on a private system bus."""

from __future__ import annotations

import logging

import pytest
from mainloop import SignalLog, pump, wait_until
from upower_mock import UPowerMock, device_path

from battery_health.model import DeviceSnapshot, DeviceType, HistoryPoint, Props, State
from battery_health.upower import DeviceProxy, UPowerClient

BAT1_PATH = device_path("battery_BAT1")


def start_ready(client: UPowerClient) -> None:
    client.start()
    wait_until(lambda: client.status == "ready", message=lambda: f"status={client.status}")


def test_start_with_batteries_and_mouse(
    upower: UPowerMock, client: UPowerClient, bat0: Props, mouse_coarse: Props
) -> None:
    bat0_path = upower.add_device("battery_BAT0", bat0)
    bat1_path = upower.add_discharging_battery("battery_BAT1", percentage=61.0)
    mouse_path = upower.add_device("mouse_hidpp", mouse_coarse)
    statuses = SignalLog(client, "status-changed")

    start_ready(client)

    assert statuses.events == [("ready",)]
    assert client.available
    assert set(client.devices) == {bat0_path, bat1_path, mouse_path}
    assert client.devices[bat0_path].snapshot == DeviceSnapshot.from_props(bat0_path, bat0)
    assert client.devices[mouse_path].snapshot == DeviceSnapshot.from_props(
        mouse_path, mouse_coarse
    )
    bat1 = client.devices[bat1_path].snapshot
    assert bat1.type == DeviceType.BATTERY
    assert bat1.state == State.DISCHARGING
    assert bat1.percentage == 61.0
    assert bat1.time_to_empty == 7200


def test_device_added_after_ready(upower: UPowerMock, client: UPowerClient) -> None:
    start_ready(client)
    added = SignalLog(client, "device-added")

    path = upower.add_charging_battery("battery_BAT1", percentage=33.0)
    wait_until(lambda: len(added) == 1)
    pump(0.2)

    assert len(added) == 1
    (device,) = added.events[0]
    assert isinstance(device, DeviceProxy)
    assert device.path == path
    assert device.snapshot.state == State.CHARGING
    assert client.devices[path] is device


def test_device_removed(upower: UPowerMock, client: UPowerClient, bat0: Props) -> None:
    keep = upower.add_discharging_battery("battery_BAT1")
    gone = upower.add_device("battery_BAT0", bat0)
    start_ready(client)
    removed = SignalLog(client, "device-removed")

    upower.remove_device(gone)
    wait_until(lambda: len(removed) == 1)
    pump(0.2)

    assert removed.events == [(gone,)]
    assert set(client.devices) == {keep}


def test_property_change(upower: UPowerMock, client: UPowerClient) -> None:
    path = upower.add_charging_battery("battery_BAT1", percentage=40.0)
    start_ready(client)
    device = client.devices[path]
    changed = SignalLog(device, "changed")

    # The mock emits one PropertiesChanged signal per property, so wait for the final state.
    upower.set_props(path, {"Percentage": 55.5, "State": int(State.DISCHARGING)})
    wait_until(
        lambda: device.snapshot.percentage == 55.5 and device.snapshot.state == State.DISCHARGING,
        message=lambda: str(device.snapshot),
    )

    assert len(changed) >= 1


def test_on_battery_toggle(upower: UPowerMock, client: UPowerClient) -> None:
    upower.add_discharging_battery("battery_BAT1")
    start_ready(client)
    assert client.ac_online  # the mock starts with OnBattery=False
    ac = SignalLog(client, "ac-changed")

    upower.set_on_battery(True)
    wait_until(lambda: len(ac) == 1)
    assert ac.events == [(False,)]
    assert not client.ac_online

    upower.set_on_battery(False)
    wait_until(lambda: len(ac) == 2)
    assert ac.events == [(False,), (True,)]
    assert client.ac_online


@pytest.mark.usefixtures("system_bus")
def test_no_upower_on_bus(client: UPowerClient) -> None:
    client.start()
    wait_until(lambda: client.status == "unavailable", message=lambda: client.status)

    assert not client.available
    assert client.devices == {}


def test_daemon_stops_and_restarts(upower: UPowerMock, client: UPowerClient) -> None:
    first = upower.add_discharging_battery("battery_BAT1")
    start_ready(client)
    assert set(client.devices) == {first}
    removed = SignalLog(client, "device-removed")

    upower.stop()
    wait_until(lambda: client.status == "unavailable", message=lambda: client.status)
    assert client.devices == {}
    assert removed.events == [(first,)]

    upower.start()
    wait_until(lambda: client.status == "ready", message=lambda: client.status)
    assert client.devices == {}
    second = upower.add_charging_battery("battery_BAT2")
    wait_until(lambda: second in client.devices)
    assert client.available


def test_get_history(upower: UPowerMock, client: UPowerClient, bat0: Props) -> None:
    path = upower.add_device("battery_BAT0", bat0)
    # unsorted, with UPower's empty placeholder row (time 0)
    upower.patch_history(
        path,
        [(300, 70.0, int(State.DISCHARGING)), (100, 80.0, int(State.CHARGING)), (0, 0.0, 0)],
    )
    start_ready(client)
    result: list[list[HistoryPoint]] = []

    client.devices[path].get_history("charge", 3600, 100, result.append)
    wait_until(lambda: bool(result))

    assert result == [[(100, 80.0, State.CHARGING), (300, 70.0, State.DISCHARGING)]]
    assert upower.calls(path, "GetHistory") == [("charge", 3600, 100)]


def test_get_history_without_method(
    upower: UPowerMock, client: UPowerClient, bat0: Props, caplog: pytest.LogCaptureFixture
) -> None:
    path = upower.add_device("battery_BAT0", bat0)
    start_ready(client)
    result: list[list[HistoryPoint]] = []

    with caplog.at_level(logging.WARNING, logger="battery_health.upower"):
        client.devices[path].get_history("charge", 3600, 100, result.append)
        wait_until(lambda: bool(result))

    assert result == [[]]
    assert any("GetHistory" in record.getMessage() for record in caplog.records)
