# Architecture Overview

Linux Performance Doctor is a read-only Linux diagnostic tool. The implementation separates system collection from deterministic diagnosis, from presentation. The CLI is the primary interface and never imports GTK; the desktop frontend is an optional, layered client of the same engine.

## Components

### Engine (GTK-free)

- `src/linux_performance_doctor/collectors.py` reads CPU and process counters, memory and swap data, filesystem capacity and inode usage, block-device counters, thermal sensors, and failed systemd service units. Collectors report `ok`, `partial`, or `unavailable` status with limitations when data is incomplete.
- `src/linux_performance_doctor/cli.py` validates the `scan` command and interval, coordinates serial CPU/process and I/O sampling windows, assembles the snapshot, and renders text or JSON. `report_text(data)` is the single human-readable renderer, shared verbatim by the CLI and the desktop frontend so the two formats cannot drift.
- `src/linux_performance_doctor/diagnose.py` applies deterministic thresholds to the collected values. Findings carry evidence, explanation, suggestion, impact, and uncertainty. Any non-`ok` module produces an `unknown` finding rather than a healthy result.

### Data sources and safety boundary

The engine reads `/proc`, `/sys`, and mount information. It invokes `systemctl` with a fixed environment and bounded output to query failed service units. It does not read journals, process command-line arguments, or environment variables; it does not write system state, control services, make network requests, or apply remediation.

### Output and sampling

Snapshots carry schema version `1.1`, generation time, module statuses and limitations, measurements, and findings. `--json` emits the structured report. CPU/process counters are sampled over the selected interval, followed by a separate I/O sampling interval; the two windows are serial rather than concurrent.

## Desktop frontend

The optional GTK4 / Libadwaita frontend lives in `src/linux_performance_doctor/gui/`. Its layering, from bottom to top:

- `compat.py` — `have_gtk()` probes GTK4/Libadwaita typelibs without importing them; it is the only GUI import touched by the top-level package.
- `format.py` — pure formatting helpers (bytes, rates, percent readouts, timestamp rendering). No GTK, no snapshot knowledge.
- `navigation.py` — the sidebar section registry (`Section(key, title, icon_name)` plus position/key mapping helpers). Pure Python so navigation behaviour is pinned by GTK-free tests; the window never hard-codes section order.
- `viewmodel.py` — pure snapshot→presentation transforms: `health`, `summary`, `dashboard` (gauges with visual bands, worst filesystem, hottest sensor, collector coverage, capped findings), `diagnostics` (severity groups), `resources`, `services`, `process_tables`, `report_meta`, `report_text`. This is the only place that interprets a snapshot for display; pages render these shapes verbatim and contain no diagnostic logic. Unavailable data becomes explicit empty states; colour bands are visual only and never add findings.
- `backend.py` — `ScanBridge` runs `cli.scan(interval=2.0)` on a daemon `threading.Thread` and delivers exactly one result back on the GTK main thread via `GLib.idle_add`. No concurrent scans; `shutdown()` (called from `do_close_request`) drops any pending callback so a scan finishing after the window closes touches nothing.
- `widgets.py` — reusable builders: threshold-banded `ProgressBar` gauge rows, the health hero card, severity chips, coverage tiles, tables in cards, empty states with actions, `Adw.Clamp` page shells.
- `pages/` — one `Adw.Bin` per section (Dashboard, Diagnostics, System Resources, Services, Reports). Each exposes `populate(snapshot)` and renders one view-model shape. Empty states carry a suggested "Run scan" action bound to `win.scan`.
- `window.py` — `Adw.ApplicationWindow` hosting an `Adw.NavigationSplitView`. Layout contract: each side is `Adw.NavigationPage(child=Adw.ToolbarView)` with that side's `Adw.HeaderBar` as the top bar; the NavigationPage child is set exactly once at construction (replacing it silently discards the header bar and with it the window controls — the bug that motivated this contract). Native window controls come from the header bars: the content header always shows them, the sidebar header shows them only while the split is collapsed, so exactly one set is visible. Actions: `win.scan`, `win.export-text`, `win.export-json`, `win.goto-section` (string parameter). A 700 px breakpoint collapses the split; a back button (explicit on libadwaita < 1.7, Adw-managed on newer) returns to the sidebar.
- `app.py` — `Adw.Application` (`io.github.kingpinisroot.LinuxPerformanceDoctor`) plus `main()` / `run()`. Imports GTK only after `have_gtk()` succeeds and installs accelerators (`Ctrl+R`/`F5` scan, `Ctrl+S`/`Ctrl+Shift+S` exports).
- `style.css` — the only custom CSS: gauge band colours, chip/hero styling and coverage tiles, all defined against theme symbolic colours so light and dark modes work without Python-side colour logic.

Native system dependencies (Debian/Ubuntu names) are separate from the Python deps: `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1` (libadwaita ≥ 1.4). PyGObject is the `desktop` extra in `pyproject.toml`.

Snapshot persistence is deliberately out of scope: Reports only writes files on explicit export (text or JSON) through `Gtk.FileDialog`. There are no automatic disk writes and no scan history.

### Verification

- `tests/` — collector, diagnose/CLI, package, navigation/view-model (GTK-free), and GUI tests. Widget, window-configuration, empty-state, scan-loop, and window-integration tests run when GTK and a display are available and are skipped otherwise; `scripts/run-tests.sh` wires this up, including under Xvfb.
- `scripts/gui-smoke.sh` — drives the real window through a real scan: navigation, window controls per layout, narrow collapse, dark style, icon coverage, and screenshots into a chosen directory.
- `scripts/verify-local.sh` — CI-style GTK-free checks (pytest, CLI text/JSON scan, schema shape, interval validation, no-GTK import).

## Known limitations

Readings depend on host permissions and available kernel, hardware, mount, and systemd interfaces. Missing data remains explicit. Short samples can miss transient behavior; device counters are not latency measurements, and process visibility can be restricted by containers or namespaces. The tool is a snapshot aid, not continuous monitoring or a complete root-cause analysis.
