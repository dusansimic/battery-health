"""Typed wrapper around dogtail for the end-to-end tests.

All untyped dogtail calls stay in this file. dogtail binds its AT-SPI root when ``dogtail.tree``
is first imported, and that must happen after the hermetic session booted. So every dogtail
import here is lazy. Importing this module does not need dogtail.
"""

# dogtail has no type information, and it is not installed in the default environment.
# pyright: reportMissingImports=false, reportMissingTypeStubs=false
# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false, reportUnknownParameterType=false
# pyright: reportAny=false, reportExplicitAny=false
# dogtail.tree.root is None until the first access (dogtail sets it up lazily).
# pyright: reportOptionalMemberAccess=false, reportAttributeAccessIssue=false

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, Final

BUTTON: Final = "button"
LABEL: Final = "label"
FRAME: Final = "frame"

WINDOW_TITLE: Final = "Battery Health"
# AT-SPI application name. It is the program name of the launched script.
APP_NAME: Final = "battery-health"


class Element:
    """One node of the accessibility tree."""

    def __init__(self, node: Any) -> None:
        self._node: Any = node

    @property
    def name(self) -> str:
        return str(self._node.name or "")

    def dump(self, max_depth: int = 12) -> str:
        """The tree below this node, one node per line. Put it in failure messages."""
        from dogtail.hermetic.session import dump_tree

        return str(dump_tree(self._node, max_depth=max_depth))

    def find(self, role: str, match: Callable[[str], bool] = lambda _name: True) -> list[Element]:
        """Descendants with the AT-SPI role name ``role`` whose name satisfies ``match``."""
        from dogtail.predicate import GenericPredicate

        found: list[Element] = []
        for node in self._node.find_children(GenericPredicate(role_name=role)):
            try:
                element = Element(node)
                if match(element.name):
                    found.append(element)
            except Exception:  # a node can die while we look at it
                continue
        return found

    def click(self) -> None:
        """Run the default ``click`` action. It does not move the pointer."""
        self._node.do_action_named("click")


type AppLauncher = Callable[[], Element]
"""Starts the app and returns its application node."""


def desktop_app_names() -> list[str]:
    """Names of all applications on the accessibility bus."""
    import dogtail.tree

    return [str(child.name or "") for child in dogtail.tree.root.children]


def to_element(node: Any) -> Element:
    return Element(node)


def poll[T](
    fetch: Callable[[], T],
    done: Callable[[T], bool],
    describe: Callable[[], str],
    timeout: float = 15.0,
) -> T:
    """Call ``fetch`` until ``done(result)`` is true. Raise ``AssertionError`` after ``timeout``.

    AT-SPI nodes can die between two calls, so errors from ``fetch`` count as "not yet".
    """
    deadline = time.monotonic() + timeout
    while True:
        try:
            result = fetch()
            if done(result):
                return result
        except Exception:
            pass
        if time.monotonic() >= deadline:
            raise AssertionError(f"condition not met within {timeout} s\n{describe()}")
        time.sleep(0.2)
