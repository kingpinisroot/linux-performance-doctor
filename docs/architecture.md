# Architecture Overview

Linux Performance Doctor is a read-only Linux diagnostic CLI. The implementation separates system collection from deterministic diagnosis and presentation.

## Components

- `src/linux_performance_doctor/collectors.py` reads CPU and process counters, memory and swap data, filesystem capacity and inode usage, block-device counters, thermal sensors, and failed systemd service units. Collectors report `ok`, `partial`, or `unavailable` status with limitations when data is incomplete.
- `src/linux_performance_doctor/cli.py` validates the `scan` command and interval, coordinates serial CPU/process and I/O sampling windows, assembles the report, and renders text or JSON. `report_text(data)` is the single human-readable renderer, shared by both the CLI `main()` and the desktop frontend so the two formats cannot drift.
- `src/linux_performance_doctor/diagnose.py` applies deterministic thresholds to the collected values. Findings carry evidence, explanation, suggestion, impact, and uncertainty. Any non-`ok` module produces an `unknown` finding rather than a healthy result.

## Data sources and safety boundary

The CLI reads `/proc`, `/sys`, and mount information. It invokes `systemctl` with a fixed environment and bounded output to query failed service units. It does not read journals, process command-line arguments, or environment variables; it does not write system state, control services, make network requests, or apply remediation.

## Output and sampling

Reports include schema version `1.1`, generation time, module statuses and limitations, measurements, and findings. `--json` emits the structured report. CPU/process counters are sampled over the selected interval, followed by a separate I/O sampling interval. The two windows are serial rather than concurrent.

## Desktop frontend

The optional GTK4 / Libadwaita frontend lives in `src/linux_performance_doctor/gui/` and is a thin presentation layer over the same CLI engine; it adds no diagnostic logic and no new data sources.

- `compat.py` — `have_gtk()` probes GTK4/Libadwaita typelibs without importing them; it is the only GUI import touched by the top-level package.
- `viewmodel.py` — pure dict→dict transforms. `summary`, `dashboard`, `diagnostics`, `resources`, `services`, `process_tables`, `report_text`. Runs without GTK, so its tests are unconditional.
- `backend.py` — `ScanBridge` runs `cli.scan(interval=2.0)` on a daemon `threading.Thread` and delivers the result back on the GTK main thread via `GLib.idle_add`. One strategy, no concurrent scans. `shutdown()` is called from the window's `do_close_request`, so a scan that finishes after the window closes never touches destroyed widgets.
- `pages/` — one `Adw.Bin` subclass per section (Dashboard, Diagnostics, System Resources, Services, Reports). Each exposes `populate(snapshot)`.
- `widgets.py` — `Adw.PreferencesGroup` / `Adw.ActionRow` / `Adw.ExpanderRow` / `Gtk.LevelBar` / `Gtk.ColumnView` builders. Only standard Adwaita style classes, so dark mode is automatic.
- `window.py` — `Adw.NavigationSplitView` with a `Gtk.ListView` sidebar and a `Gtk.Stack` content area; window actions `win.scan`, `win.export-text`, `win.export-json`.
- `app.py` — `Adw.Application` (`io.github.kingpinisroot.LinuxPerformanceDoctor`) plus `main()` / `run()`. Imports GTK only after `have_gtk()` succeeds.

Native system dependencies (Debian/Ubuntu names) are separate from the Python deps: `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`. The optional PyGObject build shim is exposed as the `desktop` extra in `pyproject.toml`.

Snapshot persistence was deferred: Reports only writes files on explicit export (text or JSON) through `Gtk.FileDialog`. There are no automatic disk writes and no scan history.

## Known limitations

Readings depend on host permissions and available kernel, hardware, mount, and systemd interfaces. Missing data remains explicit. Short samples can miss transient behavior; device counters are not latency measurements, and process visibility can be restricted by containers or namespaces. The tool is a snapshot aid, not continuous monitoring or a complete root-cause analysis.
