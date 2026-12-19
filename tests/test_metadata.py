"""Packaging metadata stays consistent across pyproject, AppStream, desktop file and icons."""

from __future__ import annotations

import configparser
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import cast

import yaml

from battery_health import APP_ID, __version__

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def _metainfo() -> ET.Element:
    return ET.parse(DATA / f"{APP_ID}.metainfo.xml").getroot()


def _desktop() -> configparser.SectionProxy:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # pyright: ignore[reportAttributeAccessIssue]  # keys are case-sensitive
    parser.read(DATA / f"{APP_ID}.desktop", encoding="utf-8")
    return parser["Desktop Entry"]


def test_versions_match() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    release = _metainfo().find("releases/release")
    assert release is not None
    assert pyproject["project"]["version"] == __version__ == release.get("version")


def test_license_matches() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert pyproject["project"]["license"] == _metainfo().findtext("project_license")


def test_metainfo_ids() -> None:
    root = _metainfo()
    assert root.findtext("id") == APP_ID
    assert root.findtext("launchable") == f"{APP_ID}.desktop"


def test_desktop_icon() -> None:
    assert _desktop()["Icon"] == APP_ID


def test_icons_exist() -> None:
    assert (DATA / "icons" / f"{APP_ID}.svg").is_file()
    assert (DATA / "icons" / f"{APP_ID}-symbolic.svg").is_file()


def test_screenshots_exist() -> None:
    for image in _metainfo().iterfind("screenshots/screenshot/image"):
        assert image.text is not None
        name = image.text.rsplit("/", 1)[-1]
        assert (DATA / "screenshots" / name).is_file(), name


def test_manifest_id() -> None:
    manifest = cast("dict[str, object]", yaml.safe_load((ROOT / f"{APP_ID}.yml").read_text()))
    assert manifest["id"] == APP_ID
