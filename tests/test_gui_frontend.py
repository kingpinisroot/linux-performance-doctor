"""Frontend integration tests.

The view-model logic is pure Python and always runs. Widget-building tests are
skipped when GTK4/Libadwaita are unavailable (e.g. CI on the CLI matrix), but
execute locally so the native UI is still verified on GTK-capable hosts.

Set ``LPD_REQUIRE_GTK=1`` to make an unavailable GTK stack a hard error
instead of a skip. The dedicated CI GUI job sets it so a runner that silently
lost its typelibs cannot report a green, fully skipped suite.
"""
from __future__ import annotations
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

from linux_performance_doctor import cli
from linux_performance_doctor.gui import identity
from linux_performance_doctor.gui import viewmodel as vm
from linux_performance_doctor.gui.compat import have_gtk

GTK = have_gtk()
REQUIRE_GTK = os.environ.get("LPD_REQUIRE_GTK") == "1"
if REQUIRE_GTK and not GTK:
    raise RuntimeError(
        "LPD_REQUIRE_GTK=1 but GTK4/Libadwaita typelibs are unavailable. "
        "Install python3-gi, gir1.2-gtk-4.0 and gir1.2-adw-1, and run under "
        "a display or Xvfb (see .github/workflows/ci.yml).")


def sample_snapshot():
    """A snapshot shaped exactly like `cli.scan()` output with thresholds tripped."""
    data = {
        'schema_version': '1.1', 'generated_at': '2026-11-30T00:00:00+00:00',
        'sample_interval_seconds': 2.0,
        'modules': {name: {'status': 'ok', 'limitations': []} for name in (
            'cpu', 'processes', 'memory_swap', 'filesystems', 'io', 'sensors', 'systemd_services')},
        'cpu': {'cpu_percent': 91, 'interval_seconds': 2.0, 'process_count_sampled': 128,
                'process_status': 'ok', 'process_limitations': [],
                'processes_by_cpu': [{'pid': 123, 'name': 'worker', 'cpu_percent_one_core': 42.0, 'rss_bytes': 4096}],
                'processes_by_rss': [{'pid': 7, 'name': 'cache', 'rss_bytes': 2048}]},
        'memory': {'memory_total_bytes': 16000, 'memory_available_bytes': 800,
                   'memory_used_percent': 95, 'swap_total_bytes': 2000,
                   'swap_free_bytes': 200, 'swap_used_percent': 90,
                   'swap_pages_in': 2, 'swap_pages_out': 0},
        'filesystems': {'status': 'ok',
                        'filesystems': [{'mountpoint': '/', 'filesystem': 'ext4', 'device': '/dev/sda1',
                                         'used_percent': 91, 'inodes_used_percent': 90,
                                         'available_bytes': 1 << 30, 'inodes_available': 1000}]},
        'io': {'status': 'ok', 'interval_seconds': 2.0,
               'devices': [{'device': 'sda', 'read_bytes_per_second': 1048576,
                            'write_bytes_per_second': 524288}], 'limitations': []},
        'sensors': {'status': 'ok', 'sensors': [{'name': 'cpu-thermal', 'temperature_c': 95.0}]},
        'services': {'status': 'ok', 'services': [
            {'unit': 'bad.service', 'load': 'loaded', 'active': 'failed', 'sub': 'failed',
             'description': 'Broken unit'}]},
    }
    data['findings'] = cli.diagnose(data)
    return data


class ViewmodelTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = sample_snapshot()

    def test_summary_reports_attention_and_counts(self):
        summary = vm.summary(self.snapshot)
        self.assertEqual(summary['title'], 'Attention needed')
        self.assertIn('findings', summary['subtitle'])
        self.assertEqual(summary['generated_at'], self.snapshot['generated_at'])

    def test_summary_healthy_when_no_findings(self):
        self.snapshot['findings'] = []
        summary = vm.summary(self.snapshot)
        self.assertEqual(summary['title'], 'Healthy')

    def test_dashboard_gauges_are_normalised_and_labelled(self):
        data = vm.dashboard(self.snapshot)
        labels = {g['label']: g for g in data['gauges']}
        self.assertEqual(labels['CPU']['text'], '91.0%')
        self.assertEqual(labels['Memory']['text'], '95.0%')
        self.assertEqual(labels['Swap']['text'], '90.0%')
        # gauges now carry the raw 0-100 percent (widgets divide by 100).
        self.assertTrue(0 <= labels['CPU']['value'] <= 100)
        self.assertEqual(labels['CPU']['value'], 91.0)

    def test_dashboard_carries_top_findings_and_limitations(self):
        data = vm.dashboard(self.snapshot)
        self.assertLessEqual(len(data['findings']), 5)
        self.assertTrue(all({'severity_label', 'title', 'evidence'} <= set(f) for f in data['findings']))
        # Snapshot reports every module ok, so no limitations on the dashboard.
        self.assertEqual(data['limitations'], [])

    def test_dashboard_surfaces_limitations_when_present(self):
        self.snapshot['modules']['sensors'] = {'status': 'partial', 'limitations': ['one sensor unreadable']}
        self.snapshot['modules']['io'] = {'status': 'unavailable', 'limitations': ['diskstats unreadable']}
        data = vm.dashboard(self.snapshot)
        self.assertIn('one sensor unreadable', data['limitations'])
        self.assertIn('diskstats unreadable', data['limitations'])

    def test_diagnostics_groups_by_severity_warning_before_unknown(self):
        self.snapshot['findings'].append({
            'metric': 'io', 'severity': 'unknown', 'threshold': 'module status is ok',
            'evidence': 'unavailable', 'explanation': 'no data', 'suggestion': 'retry',
            'impact': 'cannot assess', 'uncertainty': 'partial'})
        groups = vm.diagnostics(self.snapshot)
        self.assertEqual([g['severity'] for g in groups], ['warning', 'unknown'])
        for group in groups:
            self.assertTrue(all('severity_label' in row and 'suggestion' in row for row in group['rows']))

    def test_diagnostics_empty_returns_no_groups(self):
        self.snapshot['findings'] = []
        self.assertEqual(vm.diagnostics(self.snapshot), [])

    def test_resources_lists_gauges_details_temperatures_and_filesystems(self):
        data = vm.resources(self.snapshot)
        self.assertEqual({g['label'] for g in data['gauges']},
                         {'CPU utilisation', 'Memory used', 'Swap used'})
        detail_labels = {label for label, _ in data['details']}
        self.assertIn('Processes sampled', detail_labels)
        self.assertIn('Swap pages in / out', detail_labels)
        self.assertEqual(data['temperatures'][0]['text'], '95.0 °C')
        self.assertEqual(data['filesystems'][0]['title'], '/')
        self.assertIn('space 91.0%', data['filesystems'][0]['space'])
        self.assertIn('inodes 90.0%', data['filesystems'][0]['inodes'])

    def test_resources_reports_unavailable_io_and_missing_temperatures(self):
        self.snapshot['io'] = {'status': 'unavailable', 'devices': None, 'interval_seconds': 2.0}
        self.snapshot['sensors'] = {'status': 'unavailable', 'sensors': [], 'limitations': ['none']}
        data = vm.resources(self.snapshot)
        self.assertFalse(data['io_available'])
        self.assertEqual(data['temperatures'], [])
        self.assertEqual(data['io'], [])

    def test_resources_handles_missing_values_without_raising(self):
        self.snapshot['memory'] = {}
        self.snapshot['filesystems'] = {'status': 'unavailable', 'filesystems': []}
        data = vm.resources(self.snapshot)
        self.assertEqual(data['gauges'][1]['text'], 'unavailable')
        self.assertEqual(data['filesystems'], [])

    def test_process_tables_shape_cpu_and_rss_rows(self):
        tables = vm.process_tables(self.snapshot)
        self.assertEqual(tables['by_cpu'][0]['name'], 'worker')
        self.assertEqual(tables['by_cpu'][0]['cpu'], '42.0%')
        self.assertEqual(tables['by_rss'][0]['rss'], '2.0 KiB')

    def test_services_page_shape_for_failed_units(self):
        data = vm.services(self.snapshot)
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['rows'][0]['unit'], 'bad.service')
        self.assertEqual(data['rows'][0]['state'], 'loaded / failed / failed')

    def test_services_reports_unavailable_when_systemd_missing(self):
        self.snapshot['services'] = {'status': 'unavailable', 'services': None,
                                     'limitations': ['systemctl not found']}
        self.snapshot['modules']['systemd_services'] = {'status': 'unavailable', 'limitations': ['systemctl not found']}
        data = vm.services(self.snapshot)
        self.assertEqual(data['status'], 'unavailable')
        self.assertEqual(data['rows'], [])
        self.assertIn('systemctl not found', data['limitations'])

    def test_report_text_renders_version_findings_and_suggestions(self):
        text = vm.report_text(self.snapshot)
        self.assertIn('Linux Performance Doctor', text)
        # GUI report now matches the CLI's canonical format byte-for-byte.
        self.assertIn('CPU: 91% busy', text)
        self.assertIn('Sample windows:', text)
        self.assertIn('Module status:', text)
        self.assertIn('[WARNING] CPU', text)
        self.assertIn('Suggestion:', text)

    def test_bytes_formatting_covers_common_units(self):
        self.assertEqual(vm._bytes(None), 'unavailable')
        self.assertEqual(vm._bytes(0), '0.0 B')
        self.assertEqual(vm._bytes(2 * 1024), '2.0 KiB')
        self.assertEqual(vm._bytes(3 * 1024 ** 3), '3.0 GiB')


@unittest.skipUnless(GTK, 'GTK4/Libadwaita typelibs unavailable; skipping widget tests')
class PageWidgetTests(unittest.TestCase):
    def setUp(self):
        import gi
        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from gi.repository import Gtk, Adw
        if not Gtk.is_initialized():
            Gtk.init()
        if not Adw.is_initialized():
            Adw.init()
        self.snapshot = sample_snapshot()

    def _build(self, module, attr):
        from gi.repository import Adw
        page = getattr(module, attr)()
        page.populate(self.snapshot)
        self.assertTrue(isinstance(page, Adw.Bin))
        self.assertIsNotNone(page.get_child())
        return page

    def test_dashboard_page_populates(self):
        from linux_performance_doctor.gui.pages import dashboard
        self._build(dashboard, 'DashboardPage')

    def test_diagnostics_page_populates_and_groups(self):
        from linux_performance_doctor.gui.pages import diagnostics
        self._build(diagnostics, 'DiagnosticsPage')

    def test_resources_page_populates_tables_and_gauges(self):
        from linux_performance_doctor.gui.pages import resources
        self._build(resources, 'ResourcesPage')

    def test_services_page_handles_failed_and_unavailable(self):
        from linux_performance_doctor.gui.pages import services
        self._build(services, 'ServicesPage')
        snapshot = sample_snapshot()
        snapshot['services'] = {'status': 'unavailable', 'services': None, 'limitations': ['none']}
        snapshot['modules']['systemd_services'] = {'status': 'unavailable', 'limitations': ['none']}
        from linux_performance_doctor.gui.pages import services as svc
        page = svc.ServicesPage()
        page.populate(snapshot)
        self.assertIsNotNone(page.get_child())

    def test_reports_page_exports_text_and_json(self):
        from linux_performance_doctor.gui.pages import reports
        page = self._build(reports, 'ReportsPage')
        self.assertIn('Linux Performance Doctor', page.export_text(self.snapshot))
        parsed = json.loads(page.export_json(self.snapshot))
        self.assertEqual(parsed['schema_version'], self.snapshot['schema_version'])
        self.assertEqual(parsed['findings'][0]['severity'], 'warning')


@unittest.skipUnless(GTK, 'GTK4/Libadwaita typelibs unavailable; skipping backend loop test')
class ScanBridgeLoopTests(unittest.TestCase):
    def test_callback_delivered_on_main_thread_via_idle_add(self):
        from linux_performance_doctor.gui.backend import ScanBridge
        from gi.repository import GLib
        loop = GLib.MainLoop()

        bridge = ScanBridge(interval=0.1)
        delivered: dict = {}

        def success(snapshot):
            delivered['snapshot'] = snapshot
            delivered['thread'] = threading.current_thread()
            loop.quit()

        def error(message):
            delivered['error'] = message
            loop.quit()

        self.assertTrue(bridge.start(success, error))
        self.assertFalse(bridge.start(success, error))  # second start refused
        GLib.timeout_add(15000, loop.quit)  # watchdog so the suite cannot hang
        loop.run()
        self.assertIn('snapshot', delivered)
        # The callback must run on the main loop thread, never the worker.
        self.assertIsNot(delivered['thread'], bridge._thread)
        self.assertFalse(bridge.busy())

    def test_scan_runs_off_main_thread_and_failure_reaches_error_callback(self):
        from linux_performance_doctor.gui.backend import ScanBridge
        from gi.repository import GLib
        loop = GLib.MainLoop()
        delivered: dict = {}
        bridge = ScanBridge(interval=0.1)

        def run_bridge():
            def success(snapshot):
                delivered['ok'] = snapshot
                GLib.idle_add(loop.quit)
            def error(message):
                delivered['error'] = message
                GLib.idle_add(loop.quit)
            bridge.start(success, error)

        with patch.object(cli, 'scan', side_effect=RuntimeError('boom')):
            worker = threading.Thread(target=run_bridge, daemon=True)
            worker.start()
            GLib.timeout_add(15000, loop.quit)  # watchdog
            loop.run()
            worker.join(timeout=1.0)
        self.assertIn('error', delivered)
        self.assertIn('RuntimeError: boom', delivered['error'])
        # The worker thread (not the main thread) invoked cli.scan.
        self.assertIsNot(bridge._thread, threading.current_thread())

    def test_shutdown_cancels_a_pending_posted_callback(self):
        from linux_performance_doctor.gui.backend import ScanBridge
        from gi.repository import GLib
        loop = GLib.MainLoop()
        bridge = ScanBridge()
        delivered: dict = {}

        # A posted-but-not-yet-run callback, as if a scan had just finished.
        bridge._posted_id = GLib.idle_add(lambda: delivered.update(ok=True) or loop.quit())
        bridge.shutdown()
        bridge.shutdown()  # idempotent: a second call must not raise
        GLib.timeout_add(500, loop.quit)  # let the main loop run; nothing should fire
        loop.run()
        self.assertEqual(delivered, {})

        # A scan that completes after shutdown() is dropped, never delivered.
        late = ScanBridge(interval=0.1)
        late.shutdown()
        late.start(lambda s: delivered.update(ok=True), lambda m: delivered.update(err=m))
        late._thread.join(timeout=2.0)
        self.assertEqual(delivered, {})
        self.assertFalse(late.busy())


@unittest.skipUnless(GTK, 'GTK4/Libadwaita required')
class WindowIntegrationTests(unittest.TestCase):
    """Exercises the real MainWindow wiring: sidebar action -> scan -> pages."""

    @classmethod
    def setUpClass(cls):
        import gi
        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from gi.repository import Gtk, Adw, Gio, GLib
        if not Gtk.is_initialized():
            Gtk.init()
        if not Adw.is_initialized():
            Adw.init()
        cls.Gio = Gio
        cls.GLib = GLib
        from linux_performance_doctor.gui.window import MainWindow
        cls.MainWindow = MainWindow
        cls.app = Adw.Application(
            application_id='io.github.kingpinisroot.LinuxPerformanceDoctor.Tests',
            flags=Gio.ApplicationFlags.NON_UNIQUE)

    def test_scan_action_populates_every_page_and_reports(self):
        win = self.MainWindow(self.app)
        win.present()
        win.activate_action('win.scan', None)
        deadline = time.monotonic() + 15.0
        while win.snapshot is None and time.monotonic() < deadline:
            # drive the main loop until the bridge posts its result
            self.GLib.main_context_default().iteration(may_block=True)
        self.assertIsNotNone(win.snapshot)
        for key, page in win.pages.items():
            self.assertIsNotNone(page.get_child(), f'{key} page is empty')
        reports = win.pages['reports']
        self.assertIn('Linux Performance Doctor', reports.export_text(win.snapshot))
        self.assertEqual(
            json.loads(reports.export_json(win.snapshot))['schema_version'],
            win.snapshot['schema_version'])
        self.assertTrue(win.status.get_text().startswith('Snapshot collected'))
        # every sidebar section can be selected without raising; selection,
        # stack and header must agree afterwards
        from linux_performance_doctor.gui import navigation
        for position in range(len(win.sidebar_selection.get_model())):
            win.select_section(position)
            self.assertEqual(win.stack.get_visible_child_name(),
                             navigation.section_at(position).key)

    def test_navigation_selection_drives_stack_and_header(self):
        from linux_performance_doctor.gui import navigation
        win = self.MainWindow(self.app)
        for position, section in enumerate(navigation.SECTIONS):
            win.sidebar_selection.set_selected(position)
            self.assertEqual(win.stack.get_visible_child_name(), section.key)
            self.assertEqual(win._header_title.get_title(), section.title)

    def test_select_section_ignores_invalid_positions(self):
        win = self.MainWindow(self.app)
        win.select_section(1)
        before = win.stack.get_visible_child_name()
        for bad in (99, -1, 10 ** 6):
            win.select_section(bad)
        self.assertEqual(win.stack.get_visible_child_name(), before)
        win.select_section_by_key('reports')
        self.assertEqual(win.stack.get_visible_child_name(), 'reports')
        win.select_section_by_key('no-such-section')
        self.assertEqual(win.stack.get_visible_child_name(), 'reports')

    def test_goto_section_action_accepts_string_parameter(self):
        from gi.repository import GLib
        win = self.MainWindow(self.app)
        win.activate_action('win.goto-section', GLib.Variant.new_string('services'))
        self.assertEqual(win.stack.get_visible_child_name(), 'services')

    def test_export_save_failure_shows_error_status(self):
        from unittest.mock import MagicMock
        win = self.MainWindow(self.app)
        win.snapshot = sample_snapshot()
        win.pages["reports"].populate(sample_snapshot())
        # Stub the dialog so save_finish raises OSError, simulating a bad path.
        dialog = MagicMock()
        dialog.save_finish.side_effect = OSError("disk full")
        win._on_save_response(dialog, None, ("content", "text"))
        self.assertIn("Could not save report", win.status.get_text())
        self.assertIn("disk full", win.status.get_text())


def _find_descendant(root, gtype):
    """First descendant widget of `gtype` via a depth-first child walk."""
    child = root.get_first_child()
    while child is not None:
        if isinstance(child, gtype):
            return child
        found = _find_descendant(child, gtype)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def _find_by_gtype_name(root, name):
    """First descendant whose GType name matches, for internal Adw widgets."""
    child = root.get_first_child()
    while child is not None:
        if type(child).__gtype__.name == name:
            return child
        found = _find_by_gtype_name(child, name)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


@unittest.skipUnless(GTK, 'GTK4/Libadwaita required')
class WindowConfigurationTests(unittest.TestCase):
    """Pins the window structure: native controls, layout hierarchy, actions."""

    @classmethod
    def setUpClass(cls):
        import gi
        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from gi.repository import Gtk, Adw, Gio, GLib
        if not Gtk.is_initialized():
            Gtk.init()
        if not Adw.is_initialized():
            Adw.init()
        cls.Gtk = Gtk
        cls.Adw = Adw
        cls.GLib = GLib
        from linux_performance_doctor.gui.window import MainWindow
        cls.MainWindow = MainWindow
        # Geometry assertions must not depend on the developer's real
        # preferences file (a persisted "maximized": true would defeat the
        # narrow-layout breakpoint before the test can resize the window).
        cls._prefs_patch = patch(
            'linux_performance_doctor.gui.window.identity.load_preferences',
            return_value=identity.Preferences())
        cls._prefs_patch.start()
        cls.addClassCleanup(cls._prefs_patch.stop)
        cls.app = Adw.Application(
            application_id='io.github.kingpinisroot.LinuxPerformanceDoctor.Tests.Config',
            flags=Gio.ApplicationFlags.NON_UNIQUE)

    def test_window_is_native_application_window_with_sane_geometry(self):
        win = self.MainWindow(self.app)
        self.assertIsInstance(win, self.Adw.ApplicationWindow)
        self.assertEqual(win.get_default_size(), (1200, 780))
        self.assertEqual(win.get_size_request(), (360, 480))

    def test_sidebar_page_keeps_its_header_bar(self):
        """Regression: replacing the NavigationPage child used to discard the
        sidebar header bar, which silently removed the window controls."""
        win = self.MainWindow(self.app)
        self.assertIsInstance(win.split, self.Adw.NavigationSplitView)
        sidebar_page = win.split.get_sidebar()
        self.assertIsInstance(sidebar_page, self.Adw.NavigationPage)
        toolbar = sidebar_page.get_child()
        self.assertIsInstance(toolbar, self.Adw.ToolbarView)
        content = toolbar.get_content()
        self.assertIsNotNone(content)
        # ToolbarView has no top-bar getter; verify structurally that a real
        # header bar sits inside the sidebar page (the window-controls host).
        top_bar = _find_descendant(sidebar_page, self.Adw.HeaderBar)
        self.assertIs(top_bar, win.sidebar_header)
        # Wide layout: exactly one set of native window controls (content side).
        self.assertFalse(win.sidebar_header.get_show_start_title_buttons())
        self.assertFalse(win.sidebar_header.get_show_end_title_buttons())
        self.assertTrue(win.content_header.get_show_end_title_buttons())

    def test_content_page_holds_stack_between_header_and_status_bar(self):
        win = self.MainWindow(self.app)
        content_page = win.split.get_content()
        self.assertIsInstance(content_page, self.Adw.NavigationPage)
        toolbar = content_page.get_child()
        self.assertIsInstance(toolbar, self.Adw.ToolbarView)
        self.assertIs(toolbar.get_content(), win.stack)
        self.assertIs(_find_descendant(content_page, self.Adw.HeaderBar),
                      win.content_header)

    def test_window_actions_are_installed(self):
        # install_action() registers in the widget action muxer, which
        # lookup_action() does not expose; activation is the observable
        # contract (an unknown action raises GLib.Error).
        from gi.repository import GLib
        win = self.MainWindow(self.app)
        win.activate_action('win.goto-section', GLib.Variant.new_string('reports'))
        self.assertEqual(win.stack.get_visible_child_name(), 'reports')
        win.activate_action('win.export-text', None)  # no snapshot yet
        self.assertIn('Run a scan before exporting', win.status.get_text())
        win.activate_action('win.export-json', None)
        self.assertIn('Run a scan before exporting', win.status.get_text())
        # win.scan existence is covered by the integration test that runs it.

    def test_collapsed_layout_moves_window_controls_and_shows_helpers(self):
        win = self.MainWindow(self.app)
        win.split.set_collapsed(True)
        self.assertTrue(win.sidebar_header.get_show_start_title_buttons())
        self.assertTrue(win.sidebar_header.get_show_end_title_buttons())
        self.assertTrue(win._header_scan_button.get_visible())
        win.split.set_show_content(True)
        if win._back_button is not None:
            self.assertTrue(win._back_button.get_visible())
        win.split.set_collapsed(False)
        self.assertFalse(win.sidebar_header.get_show_start_title_buttons())
        self.assertFalse(win.sidebar_header.get_show_end_title_buttons())
        self.assertFalse(win._header_scan_button.get_visible())

    def test_narrow_window_collapses_split_and_exposes_sidebar_controls(self):
        """Behavioral narrow-layout test: the registered breakpoint must collapse
        the split below 700 px and hand native window controls to the sidebar."""
        win = self.MainWindow(self.app)
        win.present()
        context = self.GLib.main_context_default()
        deadline = time.monotonic() + 3.0
        win.set_default_size(500, 700)
        while not win.split.get_collapsed() and time.monotonic() < deadline:
            context.iteration(may_block=True)
        self.assertTrue(win.split.get_collapsed(), 'breakpoint did not collapse the split')
        self.assertTrue(win.sidebar_header.get_show_end_title_buttons())
        self.assertTrue(win._header_scan_button.get_visible())
        win.select_section(2)  # selecting a section reveals the content pane
        self.assertTrue(win.split.get_show_content())
        if win._back_button is not None:
            self.assertTrue(win._back_button.get_visible())
        else:
            # Adw >= 1.7 manages the back button itself (internal widget);
            # it must be present in the header.
            self.assertIsNotNone(_find_by_gtype_name(win.content_header,
                                                     'AdwBackButton'))
        win.set_default_size(1200, 780)
        deadline = time.monotonic() + 3.0
        while win.split.get_collapsed() and time.monotonic() < deadline:
            context.iteration(may_block=True)
        self.assertFalse(win.split.get_collapsed(), 'split did not expand again')
        self.assertFalse(win.sidebar_header.get_show_end_title_buttons())

    def test_busy_scan_state_reflected_in_controls(self):
        win = self.MainWindow(self.app)
        win._set_status('Scanning…', busy=True)
        self.assertTrue(win._spinner.get_visible())
        self.assertFalse(win._scan_button.get_sensitive())
        win._set_status('done', busy=False)
        self.assertFalse(win._spinner.get_visible())
        self.assertTrue(win._scan_button.get_sensitive())


@unittest.skipUnless(GTK, 'GTK4/Libadwaita required')
class EmptyStateTests(unittest.TestCase):
    """Pages must render explicit empty states for an empty snapshot."""

    @classmethod
    def setUpClass(cls):
        import gi
        gi.require_version('Gtk', '4.0')
        gi.require_version('Adw', '1')
        from gi.repository import Gtk, Adw
        if not Gtk.is_initialized():
            Gtk.init()
        if not Adw.is_initialized():
            Adw.init()

    def test_pages_populate_without_raising_on_empty_snapshot(self):
        from linux_performance_doctor.gui.pages import (dashboard, diagnostics,
                                                        resources, services, reports)
        for module, attr in ((dashboard, 'DashboardPage'),
                             (diagnostics, 'DiagnosticsPage'),
                             (resources, 'ResourcesPage'),
                             (services, 'ServicesPage'),
                             (reports, 'ReportsPage')):
            page = getattr(module, attr)()
            page.populate({})  # nothing collected at all
            self.assertIsNotNone(page.get_child(), f'{attr} has no child')


if __name__ == '__main__':
    unittest.main()