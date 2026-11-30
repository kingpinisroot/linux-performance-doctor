"""GTK-free tests for the navigation registry and the expanded view model.

These run on CLI-only hosts and in CI without GTK4/Libadwaita: navigation
behaviour and presentation logic are pure Python by design, so the tests that
pin them never need a display.
"""
from __future__ import annotations

import unittest

from linux_performance_doctor.gui import navigation
from linux_performance_doctor.gui import viewmodel as vm


def full_snapshot():
    """A snapshot shaped exactly like `cli.scan()` output with warnings."""
    data = {
        'schema_version': '1.1', 'generated_at': '2026-11-30T00:00:00+00:00',
        'sample_interval_seconds': 2.0,
        'tool': {'name': 'Linux Performance Doctor', 'version': '0.2.0'},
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
                                         'available_bytes': 1 << 30, 'inodes_available': 1000},
                                        {'mountpoint': '/home', 'filesystem': 'btrfs', 'device': '/dev/sda2',
                                         'used_percent': 34, 'inodes_used_percent': 12,
                                         'available_bytes': 5 << 30, 'inodes_available': 900}]},
        'io': {'status': 'ok', 'interval_seconds': 2.0,
               'devices': [{'device': 'sda', 'read_bytes_per_second': 1048576,
                            'write_bytes_per_second': 524288}], 'limitations': []},
        'sensors': {'status': 'ok', 'sensors': [{'name': 'cpu-thermal', 'temperature_c': 95.0},
                                               {'name': 'chassis', 'temperature_c': 41.0}]},
        'services': {'status': 'ok', 'services': [
            {'unit': 'bad.service', 'load': 'loaded', 'active': 'failed', 'sub': 'failed',
             'description': 'Broken unit'}]},
    }
    return data


class NavigationRegistryTests(unittest.TestCase):
    def test_registry_defines_five_unique_sections_in_product_order(self):
        self.assertEqual(navigation.section_count(), 5)
        keys = [section.key for section in navigation.SECTIONS]
        self.assertEqual(keys, ['dashboard', 'diagnostics', 'resources', 'services', 'reports'])
        self.assertEqual(len(set(keys)), len(keys))
        titles = navigation.labels()
        self.assertEqual(len(titles), 5)
        self.assertTrue(all(titles))
        self.assertTrue(all(section.icon_name for section in navigation.SECTIONS))

    def test_section_at_maps_valid_positions_and_rejects_invalid(self):
        self.assertIs(navigation.section_at(0), navigation.SECTIONS[0])
        self.assertIs(navigation.section_at(4), navigation.SECTIONS[4])
        for bad in (-1, 5, 99, 10 ** 9):
            self.assertIsNone(navigation.section_at(bad))
        for bad in (None, '0', 1.0, True):  # bool is an int but never a position
            self.assertIsNone(navigation.section_at(bad))

    def test_index_of_round_trips_every_key(self):
        for position, section in enumerate(navigation.SECTIONS):
            self.assertEqual(navigation.index_of(section.key), position)
            self.assertIs(navigation.section_at(navigation.index_of(section.key)), section)
        self.assertIsNone(navigation.index_of('nope'))
        self.assertIsNone(navigation.index_of(''))


class HealthAndDashboardTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = full_snapshot()
        self.snapshot['findings'] = [
            {'severity': 'warning', 'metric': 'CPU'},
            {'severity': 'unknown', 'metric': 'io'},
        ]

    def test_health_precedence_attention_incomplete_healthy(self):
        self.assertEqual(vm.health(self.snapshot)['status'], 'attention')
        self.snapshot['findings'] = [{'severity': 'unknown', 'metric': 'io'}]
        self.assertEqual(vm.health(self.snapshot)['status'], 'incomplete')
        self.snapshot['findings'] = []
        healthy = vm.health(self.snapshot)
        self.assertEqual(healthy['status'], 'healthy')
        self.assertEqual(healthy['title'], 'Healthy')
        self.assertEqual(healthy['subtitle'], 'No configured thresholds were exceeded')

    def test_health_carries_icon_and_css_for_each_state(self):
        for status, css, icon in (('attention', 'attention', 'dialog-warning-symbolic'),
                                  ('incomplete', 'incomplete', 'dialog-question-symbolic'),
                                  ('healthy', 'healthy', 'emblem-ok-symbolic')):
            snapshot = dict(self.snapshot)
            snapshot['findings'] = ([{'severity': 'warning'}] if status == 'attention'
                                    else [{'severity': 'unknown'}] if status == 'incomplete' else [])
            health = vm.health(snapshot)
            self.assertEqual(health['status'], status)
            self.assertEqual(health['css'], css)
            self.assertTrue(health['icon'])

    def test_summary_matches_health_and_keeps_timestamp(self):
        summary = vm.summary(self.snapshot)
        self.assertEqual(summary['title'], 'Attention needed')
        self.assertEqual(summary['status'], 'attention')
        self.assertEqual(summary['generated_at'], self.snapshot['generated_at'])

    def test_dashboard_gauges_carry_band_state(self):
        data = vm.dashboard(self.snapshot)
        states = {g['label']: g['state'] for g in data['gauges']}
        self.assertEqual(states['CPU'], 'critical')
        self.assertEqual(states['Memory'], 'critical')
        self.assertEqual(states['Swap'], 'critical')  # 90% is in the visual critical band

    def test_dashboard_storage_overview_selects_worst_filesystem(self):
        data = vm.dashboard(self.snapshot)
        self.assertTrue(data['storage']['available'])
        self.assertEqual(data['storage']['mountpoint'], '/')
        self.assertEqual(data['storage']['text'], '91.0%')
        self.assertEqual(data['storage']['state'], 'critical')
        self.assertIn('free', data['storage']['free_text'])

    def test_dashboard_temperature_overview_selects_hottest_sensor(self):
        data = vm.dashboard(self.snapshot)
        self.assertTrue(data['temperature']['available'])
        self.assertEqual(data['temperature']['name'], 'cpu-thermal')
        self.assertEqual(data['temperature']['text'], '95.0 °C')
        self.assertEqual(data['temperature']['state'], 'critical')

    def test_dashboard_collectors_summarise_all_modules(self):
        data = vm.dashboard(self.snapshot)
        tiles = {tile['key']: tile for tile in data['collectors']}
        self.assertEqual(len(tiles), 7)
        self.assertEqual(tiles['cpu']['status'], 'ok')
        self.snapshot['modules']['io'] = {'status': 'partial', 'limitations': ['x']}
        data = vm.dashboard(self.snapshot)
        tiles = {tile['key']: tile for tile in data['collectors']}
        self.assertEqual(tiles['io']['status'], 'partial')
        self.assertEqual(tiles['io']['status_label'], 'Partial')

    def test_dashboard_caps_findings_and_reports_totals(self):
        findings = [{'severity': 'warning', 'metric': f'w{i}'} for i in range(6)]
        findings.append({'severity': 'unknown', 'metric': 'io'})
        self.snapshot['findings'] = findings
        data = vm.dashboard(self.snapshot)
        self.assertLessEqual(len(data['findings']), 3)
        self.assertEqual(data['findings_total'], 7)
        self.assertEqual(data['warnings'], 6)
        self.assertEqual(data['unknowns'], 1)

    def test_dashboard_exposes_generated_at_text(self):
        from datetime import datetime
        data = vm.dashboard(self.snapshot)
        expected = datetime.fromisoformat(self.snapshot['generated_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
        self.assertEqual(data['generated_at_text'], expected)

    def test_dashboard_and_resources_memory_bands_agree(self):
        """The same reading must get the same band on both pages (93.6 % is
        elevated against the engine's 95 % memory threshold, not critical)."""
        self.snapshot['memory']['memory_used_percent'] = 93.6
        dashboard_states = {g['label']: g['state'] for g in vm.dashboard(self.snapshot)['gauges']}
        resources_states = {g['label']: g['state'] for g in vm.resources(self.snapshot)['gauges']}
        self.assertEqual(dashboard_states['Memory'], 'elevated')
        self.assertEqual(resources_states['Memory used'], 'elevated')
        self.snapshot['memory']['memory_used_percent'] = 96.0
        dashboard_states = {g['label']: g['state'] for g in vm.dashboard(self.snapshot)['gauges']}
        resources_states = {g['label']: g['state'] for g in vm.resources(self.snapshot)['gauges']}
        self.assertEqual(dashboard_states['Memory'], 'critical')
        self.assertEqual(resources_states['Memory used'], 'critical')


class UtilisationBandTests(unittest.TestCase):
    def test_bands_match_visual_thresholds(self):
        self.assertEqual(vm.utilisation_state(10), 'normal')
        self.assertEqual(vm.utilisation_state(60), 'elevated')
        self.assertEqual(vm.utilisation_state(75), 'elevated')
        self.assertEqual(vm.utilisation_state(90), 'critical')
        self.assertEqual(vm.utilisation_state(None), 'unknown')

    def test_memory_band_uses_higher_critical_threshold(self):
        data = vm.resources(full_snapshot())
        memory_gauge = data['gauges'][1]
        self.assertEqual(memory_gauge['state'], 'critical')  # 95% >= 95 threshold


class ResourcesViewModelTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = full_snapshot()

    def test_filesystem_rows_carry_numeric_and_text_readings(self):
        data = vm.resources(self.snapshot)
        root = data['filesystems'][0]
        self.assertEqual(root['space_value'], 91.0)
        self.assertTrue(root['space_available'])
        self.assertEqual(root['space_state'], 'critical')
        self.assertEqual(root['inodes_text'], '90.0%')
        home = data['filesystems'][1]
        self.assertEqual(home['space_state'], 'normal')

    def test_io_rows_carry_window_and_rates(self):
        data = vm.resources(self.snapshot)
        self.assertEqual(data['io_window_seconds'], 2.0)
        self.assertEqual(data['io'][0]['read'], '1.0 MiB/s')

    def test_history_note_is_explicit(self):
        self.assertIn('historical', vm.resources(self.snapshot)['history_note'])
        self.assertIn('not collected', vm.resources(self.snapshot)['history_note'])

    def test_sensor_states_flag_hot_readings(self):
        data = vm.resources(self.snapshot)
        self.assertEqual(data['temperatures'][0]['state'], 'critical')
        self.assertEqual(data['temperatures'][1]['state'], 'normal')


class ServicesViewModelTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = full_snapshot()

    def test_rows_keep_individual_states_plus_combined(self):
        data = vm.services(self.snapshot)
        row = data['rows'][0]
        self.assertEqual(row['load'], 'loaded')
        self.assertEqual(row['active'], 'failed')
        self.assertEqual(row['sub'], 'failed')
        self.assertEqual(row['state'], 'loaded / failed / failed')
        self.assertEqual(data['count'], 1)
        self.assertIn('1 failed unit', data['status_message'])

    def test_no_failures_reports_clean_message(self):
        self.snapshot['services'] = {'status': 'ok', 'services': []}
        data = vm.services(self.snapshot)
        self.assertEqual(data['rows'], [])
        self.assertEqual(data['status_message'], 'systemd reports no failed service units')

    def test_unavailable_collector_reports_explicit_message(self):
        self.snapshot['services'] = {'status': 'unavailable', 'services': None}
        self.snapshot['modules']['systemd_services'] = {'status': 'unavailable', 'limitations': []}
        data = vm.services(self.snapshot)
        self.assertEqual(data['status'], 'unavailable')
        self.assertIn('unavailable', data['status_message'])


class ReportMetaTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = full_snapshot()
        self.snapshot['findings'] = [{'severity': 'warning'}, {'severity': 'unknown'}]

    def test_meta_covers_identity_coverage_and_findings(self):
        from datetime import datetime
        meta = vm.report_meta(self.snapshot)
        self.assertEqual(meta['schema_version'], '1.1')
        self.assertEqual(meta['tool_name'], 'Linux Performance Doctor')
        self.assertEqual(meta['tool_version'], '0.2.0')
        self.assertEqual(meta['interval_seconds'], 2.0)
        expected = datetime.fromisoformat(self.snapshot['generated_at']).astimezone().strftime('%Y-%m-%d %H:%M:%S')
        self.assertEqual(meta['generated_at_text'], expected)
        self.assertEqual(meta['modules_total'], 7)
        self.assertEqual(meta['modules_ok'], 7)
        self.assertEqual(meta['findings_total'], 2)
        self.assertEqual(meta['warnings'], 1)
        self.assertEqual(meta['unknowns'], 1)

    def test_meta_counts_partial_modules(self):
        self.snapshot['modules']['io'] = {'status': 'partial', 'limitations': []}
        meta = vm.report_meta(self.snapshot)
        self.assertEqual(meta['modules_ok'], 6)
        self.assertEqual(meta['modules_total'], 7)


class FormattingTests(unittest.TestCase):
    def test_timestamp_formats_local_time_and_survives_garbage(self):
        from datetime import datetime
        iso = '2026-11-30T00:00:00+00:00'
        expected = datetime.fromisoformat(iso).astimezone().strftime('%Y-%m-%d %H:%M:%S')
        self.assertEqual(vm.timestamp_text(iso), expected)
        self.assertEqual(vm.timestamp_text('not-a-date'), 'not-a-date')
        self.assertEqual(vm.timestamp_text(''), 'unavailable')
        self.assertEqual(vm.timestamp_text(None), 'unavailable')
        self.assertEqual(vm.timestamp_text(42), 'unavailable')

    def test_percent_and_unit_text(self):
        self.assertEqual(vm.percent_text(91), '91.0%')
        self.assertEqual(vm.percent_text(None), 'unavailable')
        self.assertEqual(vm.percent_text(400), '100.0%')
        self.assertEqual(vm.unit_text(95.0, '°C'), '95.0 °C')
        self.assertEqual(vm.unit_text(None, '°C'), 'unavailable')


class EmptySnapshotRobustnessTests(unittest.TestCase):
    """Nothing collected at all: the view model must degrade, never raise."""

    def test_every_transform_tolerates_an_empty_snapshot(self):
        for transform in (vm.health, vm.summary, vm.dashboard, vm.diagnostics,
                          vm.resources, vm.services, vm.process_tables, vm.report_meta):
            result = transform({})
            self.assertIsNotNone(result, f'{transform.__name__} returned None')

    def test_dashboard_reports_explicit_unavailability(self):
        data = vm.dashboard({})
        self.assertFalse(data['storage']['available'])
        self.assertFalse(data['temperature']['available'])
        for tile in data['collectors']:
            self.assertEqual(tile['status'], 'unavailable')
        self.assertEqual(data['generated_at_text'], 'unavailable')

    def test_resources_gauges_read_unavailable(self):
        data = vm.resources({})
        self.assertFalse(data['gauges'][0]['available'])
        self.assertEqual(data['gauges'][0]['text'], 'unavailable')
        self.assertFalse(data['io_available'])

    def test_health_on_empty_is_incomplete_not_healthy(self):
        # No findings does not mean healthy: nothing was collected.
        self.assertEqual(vm.health({})['status'], 'incomplete')


if __name__ == '__main__':
    unittest.main()
