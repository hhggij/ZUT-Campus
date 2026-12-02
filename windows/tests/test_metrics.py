import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
import campus_metrics as mm

IP = '10.133.1.2'

def page(minutes='26', flow='309787', uid='test@telecom', ip=IP):
    # Sanitized fixture from this school's actual online page. flow is KiB, time is minutes.
    text = "<html><script>time='%s        ';flow='%s    ';fsele=1;fee='0';\n" % (minutes, flow)
    text += "flow0=flow%%1024;flow1=flow-flow0;uid='%s';pwd='';v4ip='%s';olmac='001122334455';" % (uid, ip)
    text += "</script><body>已使用时间 Used time : 26 Min<br>已使用流量 Used flux : 302.526 MByte</body></html>"
    return dict(status=200, stopped=False, body=text)

class MetricsTests(unittest.TestCase):
    def test_observed_units_and_opaque_account_key(self):
        value = mm.parse_usage(page(), IP)
        self.assertEqual(value['duration_seconds'], 26 * 60)
        self.assertNotIn('traffic_bytes', value)
        self.assertNotIn('test@telecom', json.dumps(value))

    def test_nonzero_user_required(self):
        with self.assertRaises(mm.NotOnline):
            mm.parse_usage(page(uid=''), IP)

    def test_wrong_interface_or_invalid_values_rejected(self):
        for value in (page(ip='10.133.1.3'), page(minutes='-1'), page(minutes='NaN'), page(minutes='9'*30)):
            with self.assertRaises(ValueError):
                mm.parse_usage(value, IP)

    def test_sampling_interval_and_manual_force(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                store.refresh()
            with patch.object(mm.time, 'time', return_value=1119):
                store.refresh()
            self.assertEqual(fetch.call_count, 1)
            with patch.object(mm.time, 'time', return_value=1120):
                store.refresh()
            self.assertEqual(fetch.call_count, 2)
            with patch.object(mm.time, 'time', return_value=1121):
                store.refresh(force=True)
            self.assertEqual(fetch.call_count, 3)

    def test_failure_keeps_last_sample_and_never_invents_zero(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                old = store.refresh()
            fetch.side_effect = RuntimeError('network unavailable')
            with patch.object(mm.time, 'time', return_value=1120):
                value = store.refresh()
            self.assertFalse(value['fresh'])
            self.assertNotIn('traffic_bytes', value)
            self.assertEqual(value['duration_seconds'], old['duration_seconds'])
            self.assertEqual(value['sampled_at'], 1000)

    def test_server_resets_correct_local_estimates_and_account(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                old = store.refresh()
            fetch.return_value = page(minutes='1', flow='7', uid='second@cmcc')
            with patch.object(mm.time, 'time', return_value=1120):
                value = store.refresh()
            self.assertEqual(value['duration_seconds'], 60)
            self.assertNotIn('traffic_bytes', value)
            self.assertNotEqual(value['session_key'], old['session_key'])

    def test_offline_freezes_once_and_rejoin_fetches_immediately(self):
        with tempfile.TemporaryDirectory() as directory:
            current_ip = [IP]
            store = mm.MetricsStore(directory, lambda: current_ip[0], Mock(return_value=page()))
            with patch.object(mm.time, 'time', return_value=1000):
                store.refresh()
            current_ip[0] = ''
            with patch.object(mm.time, 'time', return_value=1030):
                value = store.refresh()
            self.assertEqual(value['duration_seconds'], 1590)
            self.assertFalse(value['connected'])
            with patch.object(mm.time, 'time', return_value=1060):
                self.assertEqual(store.refresh()['duration_seconds'], 1590)
            current_ip[0] = IP
            with patch.object(mm.time, 'time', return_value=1061):
                value = store.refresh()
            self.assertTrue(value['fresh'])
            self.assertEqual(value['duration_seconds'], 1560)

    def test_logged_out_page_stops_time(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                store.refresh()
            fetch.return_value = page(minutes='0', flow='0', uid='')
            with patch.object(mm.time, 'time', return_value=1030):
                value = store.refresh(force=True)
            self.assertFalse(value['connected'])
            self.assertNotIn('traffic_bytes', value)
            self.assertEqual(value['duration_seconds'], 1590)

    def test_refresh_never_fetches_outside_campus_network(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            value = mm.MetricsStore(directory, lambda: '192.168.1.3', fetch).refresh(force=True)
            fetch.assert_not_called()
            self.assertNotIn('traffic_bytes', value)

    def test_overlapping_refresh_is_coalesced(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                store.refresh()
                store.refresh(force=True)
            self.assertEqual(fetch.call_count, 1)

    def test_local_clock_continues_beyond_two_minutes_and_freezes_once(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page())
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                store.observe(True, IP)
            with patch.object(mm.time, 'time', return_value=1500):
                store.observe(True, IP)
                frozen = store.observe(False, IP)
            self.assertEqual(frozen['duration_seconds'], 500)
            with patch.object(mm.time, 'time', return_value=2000):
                self.assertEqual(store.observe(False, IP)['duration_seconds'], 500)
                reset = store.observe(True, IP)
            self.assertEqual(reset['duration_seconds'], 0)
            self.assertEqual(reset['sampled_at'], 2000)
            fetch.assert_not_called()

    def test_check_corrects_local_clock_to_server_and_new_login_resets_it(self):
        with tempfile.TemporaryDirectory() as directory:
            fetch = Mock(return_value=page(minutes='26'))
            store = mm.MetricsStore(directory, lambda: IP, fetch)
            with patch.object(mm.time, 'time', return_value=1000):
                store.observe(True, IP)
            with patch.object(mm.time, 'time', return_value=1500):
                value = store.refresh(force=True)
            self.assertEqual(value['duration_seconds'], 1560)
            with patch.object(mm.time, 'time', return_value=1700):
                value = store.observe(True, IP, reset=True)
            self.assertEqual(value['duration_seconds'], 0)
            self.assertNotIn('traffic_bytes', value)
            self.assertEqual(fetch.call_count, 1)

    def test_duration_does_not_depend_on_removed_traffic_fields(self):
        for flow in ('NaN', '9'*30):
            self.assertEqual(mm.parse_usage(page(flow=flow), IP)['duration_seconds'], 1560)
        without_flow = page()
        without_flow['body'] = without_flow['body'].replace("flow='309787    ';", '')
        self.assertEqual(mm.parse_usage(without_flow, IP)['duration_seconds'], 1560)

    def test_legacy_traffic_cache_is_not_returned_or_saved(self):
        with tempfile.TemporaryDirectory() as directory:
            store = mm.MetricsStore(directory, lambda: IP, Mock())
            store.path.write_text(json.dumps(dict(duration_seconds=60, traffic_bytes=12345)))
            value = store.read()
            self.assertNotIn('traffic_bytes', value)
            store.write(dict(value, traffic_bytes=12345))
            self.assertNotIn('traffic_bytes', json.loads(store.path.read_text()))

if __name__ == '__main__':
    unittest.main()
