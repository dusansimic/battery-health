# Battery Health

[![CI](https://github.com/dusansimic/battery-health/actions/workflows/ci.yml/badge.svg)](https://github.com/dusansimic/battery-health/actions/workflows/ci.yml)

GTK4 + libadwaita app that shows the charging state, charge level and health of
every battery UPower can see: laptop batteries, UPSes and peripherals (mice,
keyboards, headsets…). Includes charge and power history graphs.

Data comes from the UPower D-Bus API (`org.freedesktop.UPower` on the system
bus) through `Gio.DBusProxy`. Live updates come from `PropertiesChanged` and
`DeviceAdded`/`DeviceRemoved` signals.

## Requirements

[Install mise](https://mise.jdx.dev/getting-started.html). Then run `mise install`
in the project directory. It installs these tools:

- Python 3.14. It matches the GNOME 51 Flatpak runtime.
- uv 0.14. uv uses the Python from mise. It never downloads its own.

PyGObject and dbus-python are built from source, so these system packages are
needed (Fedora).

Build and run:

```sh
sudo dnf install gtk4 libadwaita upower gobject-introspection-devel \
  cairo-devel cairo-gobject-devel python3-devel dbus-devel glib2-devel
```

Integration and UI tests (`test:integration`, `test:ui`):

```sh
sudo dnf install dbus-daemon dbus-tools xorg-x11-server-Xvfb
```

E2E tests (`test:e2e`):

```sh
sudo dnf install mutter at-spi2-core gtk3
```

Validation (`validate`):

```sh
sudo dnf install appstream desktop-file-utils
```

## Development

Run all tasks with mise. Run `mise tasks` to list them.

```sh
mise install        # one-time: install Python and uv
mise run run        # run the app
mise run run:debug  # run the app with BATTERY_HEALTH_DEBUG=1 (logs D-Bus snapshots)
mise run check      # lint, typecheck, validate and test
```

| Task               | What it does                                                    |
| ------------------ | --------------------------------------------------------------- |
| `run`              | Run the app.                                                    |
| `run:debug`        | Run the app and log D-Bus snapshots (`BATTERY_HEALTH_DEBUG=1`). |
| `check`            | Run `lint`, `typecheck`, `validate` and `test`.                 |
| `lint`             | Check the code with ruff (lint and format check).               |
| `fmt`              | Fix lint findings and format the code.                          |
| `typecheck`        | Type check with basedpyright (recommended mode).                |
| `test`             | Run the unit, integration and UI tests.                         |
| `test:unit`        | Run the unit tests.                                             |
| `test:integration` | Run the integration tests (mock UPower).                        |
| `test:ui`          | Run the UI tests on a virtual display (Xvfb).                   |
| `test:e2e`         | Run the end-to-end tests with dogtail. Not part of `test`.      |
| `validate`         | Validate the AppStream metainfo and the desktop file.           |
| `outdated`         | Show dependencies that have newer versions.                     |
| `screenshots`      | Render the README and AppStream screenshots.                    |
| `sync`             | Install dependencies from `uv.lock`. Other tasks run it first.  |

`pyproject.toml` configures `pygobject-stubs` for GTK 4 (`[tool.uv.config-settings-package]`).

### Tests

There are four tiers:

| Tier        | Directory           | What it tests                                  |
| ----------- | ------------------- | ---------------------------------------------- |
| Unit        | `tests/unit`        | Pure Python code (`model.py`, `format.py`).    |
| Integration | `tests/integration` | `UPowerClient` against a fake UPower.          |
| UI          | `tests/ui`          | `MainWindow` on a virtual display.             |
| E2E         | `tests/e2e`         | The running app, through the accessibility tree. |

Integration and UI tests use a fake UPower from python-dbusmock. It runs on a
private system bus. The code is in `tests/upower_mock.py`.

UI tests run on Xvfb. The windows do not show on your screen.

E2E tests use dogtail in hermetic mode. Each run starts its own mutter and
AT-SPI. The `test` task does not run them. Their dependencies are in the uv
group `e2e`. The default sync does not install this group.

### Code layout

Import GI namespaces from `battery_health._gi`. Do not call `gi.require_version`
in other modules. The modules `model.py` and `format.py` must not import `gi`.
This keeps them testable without GTK.

## Install

### Flatpak

The manifest is `io.github.dusansimic.BatteryHealth.yml` (GNOME 51 runtime). The
runtime provides PyGObject and pycairo. The only extra module is the `uv_build`
backend. It is vendored as wheels in `flatpak/python3-uv-build.yaml`, so the
build runs offline. The sandbox gets the usual display permissions and
`--system-talk-name=org.freedesktop.UPower`, nothing else.

The Flatpak tasks build and lint in the container
`ghcr.io/flathub-infra/flatpak-github-actions:gnome-51`. Flatpak is not needed
on the host. You need Podman. To use Docker, set `CONTAINER_ENGINE=docker`.

```sh
mise run flatpak:build    # build repo/ and the bundle battery-health.flatpak
mise run flatpak:lint     # run the Flathub linter (builds first)
mise run flatpak:install  # install the bundle for your user
flatpak run io.github.dusansimic.BatteryHealth
```

`flatpak:install` needs Flatpak on the host. It installs the bundle for your
user. If you use several worktrees, the last install wins.

`flatpak:build` also runs a small import test. It is a `test-commands` entry
in the manifest.

`flatpak-lint-exceptions.json` lists three accepted linter errors:

- `appid-url-not-reachable`: The linter builds the URL
  `github.com/dusansimic/batteryhealth` from the app ID. The repository is
  named `battery-health`.
- `appstream-external-screenshot-url` and
  `appstream-screenshots-not-mirrored-in-ostree`: Only Flathub can fix these
  two screenshot errors.

When the `uv_build` version range in `pyproject.toml` changes, regenerate the
vendored module:

```sh
mise run flatpak:vendor
```

The task reads the range from `pyproject.toml`. It runs
[flatpak-pip-generator](https://github.com/flatpak/flatpak-builder-tools/tree/master/pip)
in the container and writes `flatpak/python3-uv-build.yaml`.

### uv tool

```sh
uv tool install .
install -Dm644 data/io.github.dusansimic.BatteryHealth.desktop -t ~/.local/share/applications
install -Dm644 data/icons/io.github.dusansimic.BatteryHealth.svg -t ~/.local/share/icons/hicolor/scalable/apps
```

## Screenshots

`tools/screenshot.py` renders the window with the real UPower devices. The
`screenshots` task renders all three images into `data/screenshots/`:

```sh
mise run screenshots
```

## How health is calculated

- **Health** is UPower's `Capacity` (full ÷ design capacity, capped at 100 %).
- **Raw ratio** is the same value without the cap. Some batteries report a full
  capacity above their design value; the detail page tells you when this happens.
- Grades: **Good** ≥ 80 %, **Fair** 60–79 %, **Poor** < 60 %. If a device has no
  design capacity data (most peripherals), health is shown as unknown.
- Devices that only report a coarse level (`BatteryLevel`) show the level name
  (e.g. "High") and a 4-step bar instead of a percentage.

## CI

The GitHub Actions workflow is `.github/workflows/ci.yml`. It has these jobs:

- `lint`: ruff, basedpyright and `validate`.
- `unit`, `integration`, `ui`: the matching test tiers.
- `e2e`: the end-to-end tests. It does not block the workflow for now.
- `flatpak`: builds the Flatpak, runs the import check inside the GNOME 51
  runtime and runs `flatpak-builder-lint`.

The test jobs run in a `fedora:44` container. They call the same mise tasks as
local development. Dependabot updates the actions and the uv dependencies every
week.

## License

BSD 2-Clause, see [LICENSE](LICENSE).
