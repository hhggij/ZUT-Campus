import ctypes
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import campus
import consent
import notice_core
import win_platform as platform
from scheduler import Scheduler


class WindowsTests(unittest.TestCase):
    def test_adapter_selection_avoids_vpn_and_prefers_wifi(self):
        def adapter(name, kind, ip='10.133.1.2', description='', up=True):
            return dict(name=name, type=kind, ip=ip, description=description, up=up)
        values = [adapter('VPN', 6, description='TAP-Windows Virtual'), adapter('Ethernet', 6),
                  adapter('Wi-Fi', 71), adapter('Home', 71, ip='192.168.1.3')]
        self.assertEqual(platform.choose_adapter(values)['name'], 'Wi-Fi')
        self.assertFalse(platform.choose_adapter([values[0], values[3], adapter('Wi-Fi', 71, up=False)]))

    def test_receipt_changed_notice_and_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertFalse(consent.current(root))
            saved = consent.accept(root)
            self.assertTrue(consent.current(root))
            self.assertEqual(saved['receiptSHA256'], notice_core.receipt_hash(saved))
            self.assertEqual(len(list((root / 'consent-history').glob('*.json'))), 1)
            with (root/'notice.txt').open('a') as stream:
                stream.write('changed')
            self.assertFalse(consent.current(root))
            consent.accept(root)
            self.assertEqual(len(list((root / 'consent-history').glob('*.json'))), 2)
            data = json.loads((root/'consent.json').read_text(encoding='utf-8'))
            data['appVersion'] = 'fake'
            (root/'consent.json').write_text(json.dumps(data), encoding='utf-8')
            self.assertFalse(consent.current(root))

    def test_no_consent_blocks_credentials_and_authentication(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(campus, 'ROOT', Path(temp)), \
                patch.object(campus, 'keychain') as key, patch.object(campus, 'Http') as http:
            for fn in [campus.login, campus.logout, lambda: campus.save_profile(1, '123', 'pass', '@cmcc')]:
                with self.assertRaisesRegex(RuntimeError, '使用须知'):
                    fn()
            key.assert_not_called()
            http.assert_not_called()

    def test_pause_never_resumes_on_network_change(self):
        scheduler = Scheduler()
        prefs = dict(enabled=True, paused=True, configured=[True, True], profile=1)
        self.assertFalse(scheduler.due(100, '10.133.1.2', prefs, False))
        self.assertFalse(scheduler.due(110, '', prefs, False))
        self.assertFalse(scheduler.due(120, '10.133.1.3', prefs, False))
        self.assertFalse(scheduler.due(130, '10.133.1.3', prefs, False))
        prefs['paused'] = False
        self.assertTrue(scheduler.due(131, '10.133.1.3', prefs, False))
        self.assertFalse(scheduler.due(131, '10.133.1.3', prefs, True))
        scheduler.completed(131, failed=True)
        self.assertFalse(scheduler.due(250, '10.133.1.3', prefs, False))
        self.assertTrue(scheduler.due(251, '10.133.1.3', prefs, False))

    def test_operation_lock_excludes_second_operation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'operation.lock'
            with platform.file_lock(path, blocking=False):
                with self.assertRaisesRegex(RuntimeError, '已有校园网操作'):
                    with platform.file_lock(path, blocking=False):
                        pass


@unittest.skipUnless(sys.platform == 'win32', 'Native Windows API checks')
class NativeWindowsTests(unittest.TestCase):
    def test_native_adapter_abi(self):
        self.assertEqual(ctypes.sizeof(platform.Credential), 80)
        self.assertEqual(platform.Adapter.if_type.offset, 100)
        self.assertIsInstance(platform.network_adapter(), dict)

    def test_native_credential_roundtrip_does_not_touch_user_profiles(self):
        prefix = 'ZUTCampus/CI/' + str(uuid.uuid4())
        value = dict(account='123456', password='test+&中', suffix='@telecom')
        try:
            self.assertIsNone(platform.keychain(1, _target_prefix=prefix))
            platform.keychain(1, value, _target_prefix=prefix)
            self.assertEqual(platform.keychain(1, _target_prefix=prefix), value)
        finally:
            dll = ctypes.WinDLL('advapi32', use_last_error=True)
            dll.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
            dll.CredDeleteW(prefix + '/profile1', 1, 0)


if __name__ == '__main__':
    unittest.main()
