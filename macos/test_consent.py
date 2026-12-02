from pathlib import Path
import contextlib
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import campus
import notice_core


class ConsentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory(prefix='zut-consent-tests-')
        cls.base = Path(cls.workspace.name)
        source = Path(__file__).parent
        binary = cls.base/'ConsentTests'
        subprocess.run(['/usr/bin/swiftc', '-parse-as-library', str(source/'UsageNotice.swift'),
                        str(source/'ConsentTests.swift'), '-framework', 'AppKit', '-framework', 'CryptoKit',
                        '-module-cache-path', '/tmp/zut-swift-module-cache', '-o', str(binary)],
                       check=True, capture_output=True, text=True)
        cls.fixture = cls.base/'fixture'
        result = subprocess.run([str(binary), str(cls.fixture)], check=True, capture_output=True, text=True)
        print(result.stdout.strip())

    @classmethod
    def tearDownClass(cls):
        cls.workspace.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='zut-consent-copy-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'data'
        shutil.copytree(self.fixture, self.root)

    def test_swift_receipt_is_independently_verified_by_python(self):
        self.assertTrue(notice_core.accepted(self.root))
        record = json.loads((self.root/'consent.json').read_text())
        self.assertEqual(record['receiptSHA256'], notice_core.receipt_hash(record))
        self.assertEqual(record['documentSHA256'], hashlib.sha256((self.root/'notice.txt').read_bytes()).hexdigest())

    def test_modified_audit_fields_are_rejected(self):
        original = json.loads((self.root/'consent.json').read_text())
        for field, value in [('id', 'bad-id'), ('decision', 'exit'), ('schema', True),
                             ('acceptedAt', '2020-01-01T00:00:00.000Z'), ('documentSHA256', '0'*64),
                             ('documentText', original['documentText']+'changed'), ('receiptSHA256', '0'*64)]:
            with self.subTest(field=field):
                changed = dict(original, **{field: value})
                (self.root/'consent.json').write_text(json.dumps(changed))
                self.assertFalse(notice_core.accepted(self.root))

    def test_valid_native_receipt_allows_normal_operation(self):
        with patch.object(campus, 'ROOT', self.root), patch.object(campus, 'PREFS', self.root/'p.json'), \
             patch.object(campus, 'wifi_ip', return_value='10.133.18.109'), \
             patch.object(campus, 'connectivity', return_value='online'), patch.object(campus, 'keychain') as key, \
             patch.object(campus, 'Http') as http:
            self.assertEqual(campus.login(), '已联网')
            key.assert_not_called()
            http.assert_not_called()

    def test_changed_notice_requires_new_confirmation(self):
        with (self.root/'notice.txt').open('a') as file:
            file.write('A new clause.\n')
        self.assertFalse(notice_core.accepted(self.root))
        self.assertEqual(len(list((self.root/'consent-history').glob('*.json'))), 2)

    def test_flag_or_malformed_json_is_not_consent(self):
        for text in ('{"accepted":true}', 'broken json', '{}'):
            (self.root/'consent.json').write_text(text)
            self.assertFalse(notice_core.accepted(self.root))

    def test_no_consent_blocks_secrets_and_authentication(self):
        (self.root/'consent.json').unlink()
        with patch.object(campus, 'ROOT', self.root), patch.object(campus, 'keychain') as key, \
             patch.object(campus, 'Http') as http, patch.object(campus, 'wifi_ip') as ip:
            for operation in (campus.login, campus.logout, lambda: campus.switch_profile(2),
                              lambda: campus.configure(1), campus.migrate):
                with self.assertRaisesRegex(RuntimeError, '使用须知与免责声明'):
                    operation()
            key.assert_not_called()
            http.assert_not_called()
            ip.assert_not_called()

    def test_manual_actions_are_also_blocked(self):
        (self.root/'consent.json').unlink()
        with patch.object(campus, 'ROOT', self.root), patch.object(campus, 'PREFS', self.root/'p.json'), \
             patch.object(campus, 'Http') as http, patch.object(campus, 'keychain') as key:
            result = campus.perform_action('connect1')
            self.assertIn('使用须知与免责声明', result['message'])
            http.assert_not_called()
            key.assert_not_called()

    def test_watcher_waits_without_network_requests(self):
        (self.root/'consent.json').unlink()
        with patch.object(campus, 'ROOT', self.root), patch.object(campus.signal, 'signal'), \
             patch.object(campus, 'lock', return_value=contextlib.nullcontext()), patch.object(campus, 'log'), \
             patch.object(campus.time, 'sleep', side_effect=StopIteration), patch.object(campus, 'login') as login, \
             patch.object(campus, 'wifi_ip') as ip:
            with self.assertRaises(StopIteration):
                campus.watch()
            login.assert_not_called()
            ip.assert_not_called()


if __name__ == '__main__':
    unittest.main()
