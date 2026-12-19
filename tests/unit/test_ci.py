"""CI configuration stays consistent with the mise tasks."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import cast

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_flatpak_image_matches_mise() -> None:
    mise = tomllib.loads((ROOT / "mise.toml").read_text())
    workflow = cast(
        "dict[str, dict[str, dict[str, dict[str, str]]]]",
        yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text()),
    )
    image = workflow["jobs"]["flatpak"]["container"]["image"]
    assert image == mise["env"]["FLATPAK_IMAGE"]
