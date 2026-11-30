"""Off-main-thread scan bridge.

`cli.scan()` blocks for ~2x the sample interval (serial CPU/process then I/O
windows), so it must never run on the GTK main loop. One strategy is used
everywhere: a `threading.Thread` does the work and delivers exactly one result
back on the main thread through `GLib.idle_add`. No concurrent scans are
started; a scan already running is left alone.
"""
from __future__ import annotations
import threading
from typing import Any, Callable

# Fixed for the initial release, matching the CLI default (approved scope).
SCAN_INTERVAL = 2.0

ScanCallback = Callable[[Any], None]  # called with snapshot dict on success
ErrorCallback = Callable[[str], None]  # called with a human-readable message


class ScanBridge:
    """Runs `cli.scan` off-thread and posts one main-thread callback."""

    def __init__(self, interval: float = SCAN_INTERVAL) -> None:
        self.interval = interval
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._closed = False
        self._posted_id: int | None = None  # GLib source id of a pending callback

    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, on_success: ScanCallback, on_error: ErrorCallback) -> bool:
        """Start a scan. Returns False (and does nothing) if one is running."""
        with self._lock:
            if self.busy():
                return False
            self._thread = threading.Thread(
                target=self._run, name="lpdoctor-scan",
                args=(on_success, on_error), daemon=True)
            self._thread.start()
            return True

    def _run(self, on_success: ScanCallback, on_error: ErrorCallback) -> None:
        try:
            from .. import cli  # imported here so GUI-less hosts never load it
            snapshot = cli.scan(self.interval)
            # shortcut: window can still close between _run's check and
            # _post's idle_add; _post re-checks _closed to narrow the race.
            if self._closed:
                return  # window closed mid-scan; no widgets left to update
            self._post(lambda: on_success(snapshot))
        except Exception as exc:  # noqa: BLE001 - surfaced verbatim to the UI
            if self._closed:
                return
            message = f"{type(exc).__name__}: {exc}"
            self._post(lambda: on_error(message))

    def shutdown(self) -> None:
        """Stop delivering callbacks after the window closes. Idempotent."""
        self._closed = True
        if self._posted_id is not None:
            from gi.repository import GLib
            try:
                GLib.source_remove(self._posted_id)
            except (RuntimeError, ValueError):
                pass  # source already ran and was cleared; nothing to cancel
            self._posted_id = None

    def _post(self, fn: Callable[[], None]) -> None:
        """Marshal a worker result onto the GTK main loop, tracking its source."""
        from gi.repository import GLib
        if self._closed:
            return  # closed between the _run check and here; drop the callback

        def _delivered() -> bool:
            fn()
            self._posted_id = None  # source has fired; no longer cancellable
            return False  # do not repeat the idle

        self._posted_id = GLib.idle_add(_delivered)