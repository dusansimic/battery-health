from __future__ import annotations

from collections.abc import Iterator

import pytest
from upower_mock import PrivateSystemBus

from battery_health.upower import UPowerClient


@pytest.fixture
def client(system_bus: PrivateSystemBus) -> Iterator[UPowerClient]:
    """A client that is not started yet. It is stopped after the test."""
    _ = system_bus
    c = UPowerClient()
    yield c
    c.stop()
