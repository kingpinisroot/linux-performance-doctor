# <h1 align="center">Linux Performance Doctor</h1>

<p align="center">
  <code>>_</code> Read-only CLI for Linux performance triage.
</p>

![CLI](https://img.shields.io/badge/_-CLI-black?style=flat-square&logo=gnometerminal)
[![CI](https://github.com/kingpinisroot/linux-performance-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/kingpinisroot/linux-performance-doctor/actions/workflows/ci.yml)
[![Python 3.10–3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Linux Performance Doctor is a local, read-only Linux diagnostic tool written in Python. It samples system state across several subsystems and reports measurements, limitations, and conservative findings in text or JSON.

![Dashboard after a scan](docs/screenshots/dashboard-real-scan.png)

A native GTK4 / Libadwaita desktop frontend is available for Linux systems with a graphical session. It is a presentation layer over the same engine and adds no diagnostic logic of its own.

## Safety and scope

The tool is designed to observe the host without changing it. It does not require `sudo`, make network or telemetry requests, read journals, query SMART data, or inspect process command-line arguments or environment variables. It reads from `/proc`, `/sys`, mount information, and performs a bounded `systemctl` query for failed service units. It does not apply fixes or take automatic action.

Missing or inaccessible measurements are reported as partial or unavailable. They are never treated as evidence that a subsystem is healthy.

## Install

Requires Linux and Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install .
```

This installs the `lpdoctor` command (and the equivalent `linux-performance-doctor` alias). The wheel ships the desktop stylesheet, brand assets, and icon-theme files, so a plain `pip install .` covers the CLI; the desktop app additionally needs the `desktop` extra and the system GTK packages described below.

## Usage

```bash
lpdoctor scan
lpdoctor scan --json
lpdoctor scan --interval 1
```

The interval must be between `0.1` and `10` seconds and defaults to `2` seconds. CPU and process counters are measured over one interval; I/O counters are sampled in a second, serial interval. A default scan therefore takes at least about four seconds, plus short reads.

The same commands are available through `python3 -m linux_performance_doctor.cli` when the package is on `PYTHONPATH`.

## Desktop app (optional)

A native GTK4 / Libadwaita frontend is available. It uses the same `cli.scan()` engine, runs scans on a background thread, and delivers results to the UI through the GLib main loop.

System packages (Debian/Ubuntu names):

```bash
sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1
```

Python extra:

```bash
pip install ".[desktop]"
```

Launch:

```bash
lpdoctor-gui
# or
python3 -m linux_performance_doctor.gui
```

The frontend requires libadwaita 1.4 or newer (it is built on `Adw.NavigationSplitView` and breakpoints).

### Visual identity and appearance (0.3.0)

The app carries its own identity: a graphite app icon with a violet diagnostic pulse trace and a teal sample node, a compact brand mark in the sidebar, and a violet/indigo accent system. Native window controls (minimize, maximize, close) are always provided by the header bars, and window size/maximized state is restored across sessions.

A lightweight appearance popover in the header offers style (system/light/dark via `Adw.StyleManager`) and three accent palettes (Violet, Teal, Graphite). Preferences persist to `~/.config/linux-performance-doctor/preferences.json`; failures to persist are never fatal. There is no custom theme engine — accents re-skin Adwaita by overriding its named accent colours.

### The five sections

| Section | Purpose |
| --- | --- |
| **Dashboard** | Answers "what is happening right now, and does anything need attention?" — health headline, utilisation gauges, storage/temperature overview, concise finding summaries, per-collector data coverage. |
| **Diagnostics** | Investigates: findings grouped by severity, each expandable to evidence, threshold, explanation, suggested action, impact, and the engine's uncertainty note. |
| **System Resources** | Resource analysis: CPU and top processes, memory and swap details, per-filesystem capacity bars, disk I/O rates, sensors. Snapshots are point-in-time; no history is invented. |
| **Services** | Failed systemd units with load/active/substate breakdowns and pointers to manual inspection. The app itself never touches services. |
| **Reports** | Snapshot metadata and coverage, text/JSON export, clipboard copy, and a monospace preview byte-identical to `lpdoctor scan`. |

Keyboard: `Ctrl+R` or `F5` runs a scan, `Ctrl+S` exports the text report, `Ctrl+Shift+S` exports JSON. The layout adapts below 700 px width: the sidebar collapses, window controls move to the visible header, and a back button returns to the sidebar.

The CLI remains fully usable without the desktop dependencies installed; importing the top-level package does not import GTK. The desktop app only writes files on explicit export (text or JSON) through `Gtk.FileDialog`. There are no automatic disk writes and no scan history.

### Screenshots

| | |
| --- | --- |
| ![Diagnostics](docs/screenshots/diagnostics-simulated.png) | ![System Resources](docs/screenshots/resources-real-scan.png) |
| ![Services](docs/screenshots/services-simulated.png) | ![Dark appearance](docs/screenshots/dashboard-dark.png) |
| ![Narrow layout](docs/screenshots/narrow-layout.png) | ![Reports](docs/screenshots/reports-simulated.png) |

Screenshots in `docs/screenshots/` come from a real scan inside a container (`*-real-scan`, hence the container-specific readings) or, where marked `*-simulated`, from a fully-loaded synthetic snapshot used to illustrate warning states.

## Measurements and findings

Collectors cover CPU utilization and processes, memory and swap, filesystems and inodes, block-device I/O, temperature sensors, and failed systemd service units. The text and JSON reports include per-module status and limitations. JSON output includes a schema version, timestamp, measurements, and deterministic findings with evidence, explanation, suggestion, impact, and uncertainty.

Findings use conservative thresholds: CPU at 90%, memory usage at 95%, filesystem space or inode usage at 90%, and temperature at 90°C. Swap activity and failed systemd services are also reported. A short CPU sample does not establish sustained load; any unavailable or partial module is represented as unknown in the findings. Gauge colour bands in the UI mirror these thresholds and are visual only.

## Limitations

Short samples can miss spikes or capture temporary fluctuations. Process visibility, sensors, systemd, and filesystem information vary by permissions, containers, namespaces, and hardware. I/O values are counter deltas, not latency measurements; device and partition counters may overlap. The tool is a snapshot diagnostic, not continuous monitoring or a full root-cause analysis.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
scripts/run-tests.sh
```

The tests use deterministic fixtures and mocks so they do not depend on live host readings. GTK-dependent widget, window, and scan-loop tests run automatically when GTK4/Libadwaita typelibs and a display are available (a virtual display via Xvfb works); otherwise they are skipped. `scripts/gui-smoke.sh` drives the real window through a real scan, checks navigation, window controls, narrow layout, dark style and icon coverage, and saves screenshots for review. `scripts/verify-local.sh` runs the GTK-free CI-style checks.

Useful commands:

```bash
python -m pytest -v                 # full suite (GTK tests skip without a display)
scripts/run-tests.sh                # full suite, starting Xvfb when needed
scripts/gui-smoke.sh /tmp/shots     # real-window smoke test + screenshots
scripts/verify-local.sh             # GTK-free checks
```

### Continuous integration

The GitHub Actions workflow (`.github/workflows/ci.yml`) has three jobs:

- **Tests (Python 3.10–3.13)** — the supported-version matrix, running the CLI and GTK-free logic. GTK tests are skipped here; the job summary states where they actually run.
- **GUI tests (GTK4, Libadwaita, Xvfb)** — installs `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, Xvfb, and ffmpeg on Ubuntu 24.04, verifies that GTK starts on the virtual display, and runs the full suite with `LPD_REQUIRE_GTK=1`. The job then parses the JUnit report and fails if any test was skipped, so skipped GTK tests can never be mistaken for GUI coverage. Finally it runs `scripts/gui-smoke.sh` and uploads the screenshots.
- **Build and verify wheel** — builds the sdist and wheel, checks every runtime resource with `scripts/verify-wheel.py`, installs the wheel into a clean virtualenv, and runs a real CLI scan.

### Packaging

```bash
python -m build
python scripts/verify-wheel.py dist/*.whl
```

The wheel contains `gui/style.css`, the SVG/PNG brand assets under `gui/assets/`, and the hicolor icon-theme tree under `gui/icons/`; the check fails if any of them is missing. CI runs the same verification on every push and pull request.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) for the design rules, local setup, and the pull-request checklist.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE).
