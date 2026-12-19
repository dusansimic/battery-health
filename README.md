# Battery Health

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

PyGObject is built from source, so these system packages are needed (Fedora):

```sh
sudo dnf install gtk4 libadwaita upower gobject-introspection-devel cairo-devel python3-devel
```

## Development

Run all tasks with mise. Run `mise tasks` to list them.

```sh
mise install        # one-time: install Python and uv
mise run run        # run the app
mise run run:debug  # run the app with BATTERY_HEALTH_DEBUG=1 (logs D-Bus snapshots)
mise run check      # lint, typecheck and test
```

| Task          | What it does                                                   |
| ------------- | -------------------------------------------------------------- |
| `run`         | Run the app.                                                   |
| `run:debug`   | Run the app and log D-Bus snapshots (`BATTERY_HEALTH_DEBUG=1`). |
| `check`       | Run `lint`, `typecheck` and `test`.                            |
| `lint`        | Check the code with ruff (lint and format check).              |
| `fmt`         | Fix lint findings and format the code.                         |
| `typecheck`   | Type check with basedpyright (recommended mode).               |
| `test`        | Run the tests with pytest.                                     |
| `outdated`    | Show dependencies that have newer versions.                    |
| `screenshots` | Render the README and AppStream screenshots.                   |
| `sync`        | Install dependencies from `uv.lock`. Other tasks run it first. |

`pyproject.toml` configures `pygobject-stubs` for GTK 4 (`[tool.uv.config-settings-package]`).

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

Until the repository is public, the linter reports these errors:
`appid-url-not-reachable`, `appstream-screenshots-not-mirrored-in-ostree` and
`appstream-external-screenshot-url`. The screenshot URLs in the metainfo point
at `data/screenshots/` on GitHub.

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

## License

BSD 2-Clause, see [LICENSE](LICENSE).
