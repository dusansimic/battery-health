import pytest

from battery_health import format as fmt


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(0, "—"), (-5, "—"), (20, "< 1 m"), (600, "10 m"), (6480, "1 h 48 m"), (90000, "1 d 1 h")],
)
def test_duration(seconds: int, text: str) -> None:
    assert fmt.duration(seconds) == text


@pytest.mark.parametrize(
    ("delta", "text"),
    [(2, "just now"), (30, "30 s ago"), (300, "5 min ago"), (7200, "2 h ago"), (172800, "2 d ago")],
)
def test_ago(delta: int, text: str) -> None:
    assert fmt.ago(1_000_000 - delta, now=1_000_000) == text


def test_ago_never():
    assert fmt.ago(0) == "never"


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (1800, "30 min"),
        (3600, "1 h"),
        (21600, "6 h"),
        (43200, "12 h"),
        (86400, "24 h"),
        (604800, "7 d"),
    ],
)
def test_span(seconds: int, text: str) -> None:
    assert fmt.span(seconds) == text


def test_units():
    assert fmt.energy(60.24) == "60.2 Wh"
    assert fmt.power(26.642) == "26.6 W"
    assert fmt.voltage(15.608) == "15.61 V"
    assert fmt.percent(22.4) == "22 %"
