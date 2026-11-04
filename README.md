# Battery Health

GTK4 + libadwaita app that shows the charging state, charge level and health of
every battery UPower can see: laptop batteries, UPSes and peripherals (mice,
keyboards, headsets…). Includes charge and power history graphs.

Data comes from the UPower D-Bus API (`org.freedesktop.UPower` on the system
bus) through `Gio.DBusProxy`. Live updates come from `PropertiesChanged` and
`DeviceAdded`/`DeviceRemoved` signals.

## Requirements

PyGObject is built from source, so these system packages are needed (Fedora):

```sh
sudo dnf install gtk4 libadwaita upower gobject-introspection-devel cairo-devel python3-devel
```

## Development

```sh
uv sync
uv run battery-health                  # run the app
BATTERY_HEALTH_DEBUG=1 uv run battery-health   # log D-Bus snapshots

uv run pytest
uv run ruff check && uv run ruff format --check
uv run basedpyright
```

`pyproject.toml` configures `pygobject-stubs` for GTK 4 (`[tool.uv.config-settings-package]`).

## Install

### Flatpak

The manifest is `io.github.dusansimic.BatteryHealth.yml` (GNOME 51 runtime). The
runtime provides PyGObject and pycairo; the only extra module is the `uv_build`
backend, vendored as wheels in `flatpak/python3-uv-build.yaml`, so the build
runs offline. The sandbox gets the usual display permissions and
`--system-talk-name=org.freedesktop.UPower`, nothing else.

```sh
# one-time
flatpak install --user flathub org.flatpak.Builder org.gnome.Sdk//51 org.gnome.Platform//51

# build and install for your user
flatpak run org.flatpak.Builder --user --install --force-clean \
  --install-deps-from=flathub --repo=repo build-dir io.github.dusansimic.BatteryHealth.yml
flatpak run io.github.dusansimic.BatteryHealth

# Flathub linter
flatpak run --command=flatpak-builder-lint org.flatpak.Builder manifest io.github.dusansimic.BatteryHealth.yml
flatpak run --command=flatpak-builder-lint org.flatpak.Builder repo repo

# single-file bundle
flatpak build-bundle repo battery-health.flatpak io.github.dusansimic.BatteryHealth
```

Until the repository is public, the linter reports `appid-url-not-reachable`
and the screenshot errors (`appstream-missing-screenshots`,
`appstream-screenshots-not-mirrored-in-ostree`). The screenshot URLs in the
metainfo point at `data/screenshots/` on GitHub.

When the `uv_build` version range in `pyproject.toml` changes, regenerate the
vendored module with
[flatpak-pip-generator](https://github.com/flatpak/flatpak-builder-tools/tree/master/pip):

```sh
uv run --project <flatpak-builder-tools>/pip --with pyyaml \
  python <flatpak-builder-tools>/pip/flatpak-pip-generator.py \
  --runtime org.gnome.Sdk//51 --prefer-wheels=uv-build --build-only --yaml \
  -o flatpak/python3-uv-build 'uv_build>=0.11.32,<0.12.0'
```

### uv tool

```sh
uv tool install .
install -Dm644 data/io.github.dusansimic.BatteryHealth.desktop -t ~/.local/share/applications
install -Dm644 data/icons/io.github.dusansimic.BatteryHealth.svg -t ~/.local/share/icons/hicolor/scalable/apps
```

## Screenshots

`tools/screenshot.py` renders the window with the real UPower devices:

```sh
uv run python tools/screenshot.py --page overview -o data/screenshots/overview.png
uv run python tools/screenshot.py --page detail -o data/screenshots/detail.png
uv run python tools/screenshot.py --page history -o data/screenshots/history.png
```

## How health is calculated

- **Health** is UPower's `Capacity` (full ÷ design capacity, capped at 100 %).
- **Raw ratio** is the same value without the cap. Some batteries report a full
  capacity above their design value; the detail page tells you when this happens.
- Grades: **Good** ≥ 80 %, **Fair** 60–79 %, **Poor** < 60 %. If a device has no
  design capacity data (most peripherals), health is shown as unknown.
- Devices that only report a coarse level (`BatteryLevel`) show the level name
  (e.g. "High") and a 4-step bar instead of a percentage.

## License

BSD 2-Clause, see [LICENSE](LICENSE).
