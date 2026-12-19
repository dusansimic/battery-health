"""Fixtures for end-to-end tests: a hermetic desktop session and the real app process."""

# dogtail has no type information, and it is not installed in the default environment.
# pyright: reportMissingImports=false, reportMissingTypeStubs=false
# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
# pyright: reportUnknownParameterType=false, reportUnknownArgumentType=false
# pyright: reportMissingParameterType=false, reportAny=false
# pyright: reportUntypedFunctionDecorator=false, reportUnusedImport=false

from __future__ import annotations

import logging
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from dogtail.hermetic.fixtures import hermetic_session  # noqa: F401
from dogtail.hermetic.session import HermeticSession, missing_binaries
from dogtail_ui import APP_NAME, AppLauncher, Element, desktop_app_names, poll, to_element
from upower_mock import PrivateSystemBus, UPowerMock

# dogtail logs every AT-SPI call at DEBUG level. That floods the failure output.
logging.getLogger("__dogtail_logger__").setLevel(logging.WARNING)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Skip, not fail, when mutter or the other session binaries are not installed."""
    missing = missing_binaries()
    if missing:
        skip = pytest.mark.skip(reason=f"hermetic session needs {', '.join(missing)}")
        for item in items:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def session(
    system_bus: PrivateSystemBus,
    hermetic_session: HermeticSession,  # noqa: F811
) -> HermeticSession:
    """The hermetic session. The private system bus starts first, so its address is in the env."""
    _ = system_bus
    return hermetic_session


@pytest.fixture
def launch_app(session: HermeticSession, upower: UPowerMock) -> Iterator[AppLauncher]:
    """Start the app against the fake UPower. Add the fake devices before you call it.

    Returns the dogtail application node. The process is killed at teardown.
    """
    _ = upower
    processes: list[subprocess.Popen[bytes]] = []

    def launch() -> Element:
        process = session.launch(
            [str(Path(sys.executable).parent / "battery-health")],
            extra_environment={
                "DBUS_SYSTEM_BUS_ADDRESS": os.environ["DBUS_SYSTEM_BUS_ADDRESS"],
                "GSK_RENDERER": "cairo",
            },
        )
        processes.append(process)
        return to_element(session.wait_for_app(APP_NAME))

    yield launch

    for process in processes:
        process.terminate()
    for process in processes:
        try:
            _ = process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            _ = process.wait()
    # Wait until the app left the accessibility bus, so the next test sees a clean desktop.
    _ = poll(
        desktop_app_names,
        lambda names: APP_NAME not in names,
        lambda: "app still on the accessibility bus",
        timeout=10,
    )
