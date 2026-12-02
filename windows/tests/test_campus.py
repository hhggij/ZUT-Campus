import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from urllib.parse import parse_qs, urlparse

spec = importlib.util.spec_from_file_location('campus', Path(__file__).parents[1]/'campus.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class CampusTests(unittest.TestCase):
    def setUp(self):
        # Existing protocol tests describe an already-authorized user session.
        consent = patch.object(m, 'require_consent')
        consent.start()
        self.addCleanup(consent.stop)

    def test_ip_gate(self):
        for value in ('10.133.0.1', '10.133.255.254'):
            self.assertTrue(m.campus_ip(value))
        for value in ('10.133.400.1', '10.10.9.200', '192.168.1.1', '198.18.0.1', ''):
            self.assertFalse(m.campus_ip(value))

    def test_allowed_hosts(self):
        for url in ('http://1.1.1.1/a70.htm', 'http://1.1.1.1:801/eportal/?a=Login'):
            self.assertTrue(m.allowed_portal(url))
        for url in ('https://1.1.1.1/a70.htm', 'http://1.1.1.1.attacker.com/', 'http://attacker@1.1.1.1/', 'http://1.1.1.1:999/'):
            self.assertFalse(m.allowed_portal(url))

    def test_exact_form_and_encoding(self):
        class Capture:
            def portal(self, url, body):
                self.url, self.body = url, body
        cli = Capture()
        m.login_request(cli, dict(wlanuserip='10.133.18.109', wlanacip='null', wlanacname='null', session='null'),
                        dict(account='123456', suffix='@telecom', password='a+&=%中'))
        q = parse_qs(urlparse(cli.url).query)
        body = parse_qs(cli.body.decode(), keep_blank_values=True)
        self.assertEqual(q['port'], ['80'])
        self.assertEqual(q['iTermType'], ['2'])
        self.assertEqual(body['DDDDD'], [',1,123456@telecom'])
        self.assertEqual(body['upass'], ['a+&=%中'])
        self.assertEqual(body['R6'], ['1'])
        self.assertEqual(len(body), 16)
        self.assertNotIn('123456', cli.url)

    def test_https_redirect_never_followed(self):
        client = m.Http()
        calls = []
        def fetch(url, body=None):
            calls.append((url, body))
            return dict(status=302, body='', url=url, location='https://1.1.1.1/2.htm?ACLogOut=5&ErrorMsg=NTEy')
        try:
            with patch.object(client, 'fetch', fetch):
                page = client.portal('http://1.1.1.1:801/eportal/', b'test')
            self.assertTrue(page['stopped'])
            self.assertEqual(len(calls), 1)
            self.assertEqual(m.response_text(page)[1:], ('5', '512'))
        finally:
            client.close()

    def test_post_becomes_get_on_302(self):
        client = m.Http()
        calls = []
        def fetch(url, body=None):
            calls.append(body)
            return dict(status=302 if len(calls) == 1 else 200, body='', url=url, location='/2.htm' if len(calls) == 1 else '')
        try:
            with patch.object(client, 'fetch', fetch):
                client.portal('http://1.1.1.1:801/eportal/', b'secret')
            self.assertEqual(calls, [b'secret', None])
        finally:
            client.close()

    def test_ac_error_then_real_online_success(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.18.109'), patch.object(m, 'keychain', return_value={}), \
                 patch.object(m, 'connectivity', return_value='offline'), patch.object(m, 'wait_connectivity', side_effect=['offline', 'online']), \
                 patch.object(m, 'context', return_value={'wlanuserip':'10.133.18.109'}), \
                 patch.object(m, 'login_request', return_value=dict(body='AC认证失败', location='', url=m.ENTRY)) as submit, \
                 patch.object(m.time, 'sleep'), patch.object(m, 'keychain', return_value={'account':'123456','password':'mock','suffix':'@telecom'}):
                self.assertEqual(m.login(), '连接成功')
                self.assertEqual(submit.call_count, 2)

    def test_already_online_never_submits(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.18.109'), patch.object(m, 'connectivity', return_value='online'), \
                 patch.object(m, 'login_request') as submit, patch.object(m, 'keychain') as key:
                self.assertEqual(m.login(), '已联网')
                submit.assert_not_called()
                key.assert_not_called()

    def test_auto_pause_no_network_or_secrets(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), paused=True))
            with patch.object(m, 'wifi_ip') as network, patch.object(m, 'keychain') as key:
                self.assertEqual(m.login(automatic=True), '自动连接已暂停')
                network.assert_not_called()
                key.assert_not_called()

    def test_logout_pauses_even_off_campus(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='192.168.0.2'):
                m.logout()
                self.assertTrue(m.preferences()['paused'])

    def test_different_portal_ip_rejected(self):
        class Fake:
            def portal(self, url):
                return dict(status=200, url=url, body="<script>ss5='10.133.1.2';</script>", stopped=False)
        with self.assertRaisesRegex(RuntimeError, '不一致'):
            m.context(Fake(), '10.133.1.3')

    def test_one_verified_https_is_sufficient(self):
        def fake_fetch(client, url, body=None, timeout=8, **kwargs):
            if 'www.baidu.com' in url:
                return dict(status=200, location='', body='User-agent: Baiduspider')
            raise RuntimeError('Wi-Fi 直连请求失败（6）')
        with patch.object(m.Http, 'fetch', fake_fetch):
            self.assertEqual(m.connectivity(), 'online')

    def test_plain_http_success_never_proves_online(self):
        def fake_fetch(client, url, body=None, timeout=8, **kwargs):
            if url.startswith('https:'):
                raise RuntimeError('Wi-Fi 直连请求失败（6）')
            return dict(status=200, location='', body='<body>Success</body>')
        with patch.object(m.Http, 'fetch', fake_fetch):
            self.assertEqual(m.connectivity(), 'unknown')

    def test_captive_redirect_proves_offline(self):
        def fake_fetch(client, url, body=None, timeout=8, **kwargs):
            if url.startswith('https:'):
                raise RuntimeError('Wi-Fi 直连请求失败（60）')
            return dict(status=302, location='http://1.1.1.1/a70.htm', body='')
        with patch.object(m.Http, 'fetch', fake_fetch):
            self.assertEqual(m.connectivity(), 'offline')

    def test_delayed_connection_succeeds_without_resubmission(self):
        with patch.object(m, 'wifi_ip', return_value='10.133.18.109'), \
             patch.object(m, 'connectivity', side_effect=['unknown', 'unknown', 'online']), \
             patch.object(m.time, 'sleep') as sleep:
            self.assertEqual(m.wait_connectivity('10.133.18.109'), 'online')
            self.assertEqual([c.args[0] for c in sleep.call_args_list], [1, 2, 3])

    def test_unknown_probe_does_not_mark_failure_or_repeat_submit(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.18.109'), patch.object(m, 'connectivity', return_value='unknown'), \
                 patch.object(m, 'wait_connectivity', return_value='unknown'), \
                 patch.object(m, 'context', return_value={'wlanuserip':'10.133.18.109'}), \
                 patch.object(m, 'login_request', return_value=dict(body='AC认证失败', location='', url=m.ENTRY)) as submit, \
                 patch.object(m, 'keychain', return_value={'account':'123456','password':'mock','suffix':'@telecom'}):
                self.assertEqual(m.login(), '认证已提交，联网检测暂不可用')
                self.assertEqual(m.login(automatic=True), '认证已提交，联网检测暂不可用')
                self.assertEqual(submit.call_count, 1)

    def test_proxy_online_is_distinguished_from_direct_wifi(self):
        def fake_fetch(client, url, body=None, timeout=8, **kwargs):
            if kwargs.get('route') == 'system' and 'baidu.com' in url:
                return dict(status=200, location='', body='User-agent: Baiduspider')
            raise RuntimeError('Wi-Fi 直连请求失败（6）')
        with patch.object(m.Http, 'fetch', fake_fetch), patch.object(m, 'system_proxy', return_value='http://127.0.0.1:1082'):
            self.assertEqual(m.connectivity(), 'online_proxy')

    def test_portal_never_uses_proxy(self):
        client = m.Http()
        try:
            with self.assertRaisesRegex(RuntimeError, '必须直连'):
                client.fetch(m.ENTRY, b'credential', route='system', proxy='http://127.0.0.1:1082')
        finally:
            client.close()

    def test_dashboard_unknown_is_warning_not_failure(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.18.109'), patch.object(m, 'connectivity', return_value='unknown'), \
                 patch.object(m, 'checked_usage', return_value=''):
                result = m.perform_action('check')
                self.assertEqual(result['category'], 'warning')
                self.assertEqual(result['message'], '联网检测暂不可用，不代表连接失败')

    def test_dashboard_busy_is_not_failure(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), configured=[True, True]))
            with patch.object(m, 'login', side_effect=RuntimeError('已有校园网操作正在运行')):
                result = m.perform_action('connect1')
                self.assertEqual(result['category'], 'info')
                self.assertEqual(result['message'], '后台正在认证，请稍候再试')

    def test_snapshot_never_requests_network_or_credentials(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'keychain') as key, patch.object(m, 'connectivity') as net:
                result = m.perform_action('snapshot')
                self.assertEqual(result['configured'], [False, False])
                key.assert_not_called()
                net.assert_not_called()

    def test_edit_keeps_existing_password_if_blank(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            old = dict(account='123456', password='old+pass', suffix='@telecom')
            edited = dict(account='123456', password='', suffix='@unicom')
            with patch.object(m, 'keychain', return_value=old) as key:
                self.assertTrue(m.save_profile(1, edited['account'], edited['password'], edited['suffix']))
                self.assertEqual(key.call_args.args[1]['password'], 'old+pass')
                self.assertEqual(key.call_args.args[1]['suffix'], '@unicom')

    def test_metrics_button_cannot_login_logout_or_read_passwords(self):
        store = Mock()
        store.refresh.return_value = {'duration_seconds':1560}
        with patch.object(m, 'metrics_store', return_value=store), patch.object(m, 'login') as login, \
             patch.object(m, 'logout') as logout, patch.object(m, 'keychain') as key:
            value = m.perform_action('metrics_force')
            self.assertIn('metrics', value)
            store.refresh.assert_called_once_with(force=True)
            login.assert_not_called()
            logout.assert_not_called()
            key.assert_not_called()

    def test_check_corrects_duration_without_traffic_display(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            store = Mock()
            store.refresh.return_value = dict(duration_seconds=1560, fresh=True)
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'connectivity', return_value='online'), \
                 patch.object(m, 'metrics_store', return_value=store), patch.object(m, 'login') as login:
                store.read.return_value = {}
                result = m.perform_action('check')
                self.assertEqual(result['message'], '已联网')
                self.assertEqual(result['detail'], '')
                store.refresh.assert_called_once_with(force=True)
                login.assert_not_called()

    def test_stats_failure_does_not_change_successful_connection_check(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            store = Mock()
            store.refresh.side_effect = RuntimeError('network')
            store.read.return_value = dict(duration_seconds=60)
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'connectivity', return_value='online'), \
                 patch.object(m, 'metrics_store', return_value=store):
                result = m.perform_action('check')
                self.assertEqual(result['category'], 'success')
                self.assertEqual(result['message'], '已联网')
                self.assertEqual(result['detail'], '')

    def test_select_profile_saves_default_without_logging_in_or_editing_credentials(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), configured=[True, True]))
            with patch.object(m, 'login') as login, patch.object(m, 'logout') as logout, \
                 patch.object(m, 'keychain') as key, patch.object(m, 'connectivity') as probe:
                self.assertEqual(m.perform_action('select2')['profile'], 2)
                self.assertEqual(m.preferences()['profile'], 2)
                self.assertEqual(m.perform_action('select1')['profile'], 1)
                login.assert_not_called()
                logout.assert_not_called()
                key.assert_not_called()
                probe.assert_not_called()

    def test_proxy_check_has_no_proxy_suffix_and_retains_internal_classification(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), \
                 patch.object(m, 'connectivity', return_value='online_proxy'), \
                 patch.object(m, 'checked_usage', return_value='') as usage:
                result = m.perform_action('check')
                self.assertEqual(result['message'], '网络可用')
                self.assertNotIn('系统代理', result['message'])
                usage.assert_called_once_with('online_proxy', '10.133.1.2')

    def test_switch_logs_out_then_forces_new_profile_login(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), configured=[True, True]))
            events = []
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'keychain', return_value={'account':'mock'}), \
                 patch.object(m, 'connectivity', return_value='online_proxy'), \
                 patch.object(m, 'logout', side_effect=lambda **kw: events.append('logout') or '已提交注销，自动连接已暂停') as logout, \
                 patch.object(m, 'login', side_effect=lambda index, **kw: events.append(('login', index, kw['force'])) or '连接成功'):
                self.assertEqual(m.switch_profile(2), '连接成功')
                self.assertEqual(events, ['logout', ('login', 2, True)])
                logout.assert_called_once_with(_locked=True)

    def test_switch_cancelled_configuration_does_not_disconnect(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'configure', return_value=False), patch.object(m, 'connectivity', return_value='online'), \
                 patch.object(m, 'logout') as logout, patch.object(m, 'login') as login:
                self.assertEqual(m.switch_profile(2), '已取消')
                logout.assert_not_called()
                login.assert_not_called()
                self.assertEqual(m.preferences()['profile'], 1)

    def test_switch_with_unconfirmed_logout_does_not_login_new_account(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), configured=[True, True]))
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'keychain', return_value={'account':'mock'}), \
                 patch.object(m, 'connectivity', return_value='online'), patch.object(m, 'logout', return_value='注销结果未确认'), \
                 patch.object(m, 'login') as login:
                with self.assertRaisesRegex(RuntimeError, '注销结果未确认'):
                    m.switch_profile(2)
                login.assert_not_called()
                self.assertEqual(m.preferences()['profile'], 1)

    def test_switch_current_profile_does_not_reconnect(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'login') as login, patch.object(m, 'logout') as logout, patch.object(m, 'wifi_ip') as ip:
                self.assertIsNone(m.switch_profile(1))
                login.assert_not_called()
                logout.assert_not_called()
                ip.assert_not_called()

    def test_switch_while_offline_only_selects_and_preserves_auto_pause(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            m.save_preferences(dict(m.defaults(), configured=[True, False], paused=True))
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'keychain') as key, \
                 patch.object(m, 'connectivity', return_value='offline'), patch.object(m, 'logout') as logout, \
                 patch.object(m, 'login') as login, patch.object(m, 'configure') as configure:
                self.assertIsNone(m.switch_profile(2))
                self.assertEqual(m.preferences()['profile'], 2)
                self.assertTrue(m.preferences()['paused'])
                logout.assert_not_called()
                login.assert_not_called()
                key.assert_not_called()
                configure.assert_not_called()

    def test_switch_outside_campus_selects_without_any_network_requests(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='192.168.1.1'), patch.object(m, 'connectivity') as net, \
                 patch.object(m, 'login') as login, patch.object(m, 'logout') as logout:
                self.assertIsNone(m.switch_profile(2))
                self.assertEqual(m.preferences()['profile'], 2)
                net.assert_not_called()
                login.assert_not_called()
                logout.assert_not_called()

    def test_switch_unknown_connection_does_not_disconnect_or_login(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'connectivity', return_value='unknown'), \
                 patch.object(m, 'login') as login, patch.object(m, 'logout') as logout:
                self.assertIsNone(m.switch_profile(2))
                self.assertEqual(m.preferences()['profile'], 2)
                login.assert_not_called()
                logout.assert_not_called()

    def test_force_login_submits_even_while_old_proxy_is_reachable(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'connectivity', return_value='online_proxy'), \
                 patch.object(m, 'wait_connectivity', return_value='online'), patch.object(m, 'context', return_value={}), \
                 patch.object(m, 'login_request', return_value=dict(body='', location='', url=m.ENTRY)) as submit, \
                 patch.object(m, 'keychain', return_value={'account':'123456','password':'mock','suffix':'@telecom'}):
                self.assertEqual(m.login(2, force=True), '连接成功')
                submit.assert_called_once()
                self.assertEqual(m.preferences()['profile'], 2)

    def test_force_switch_password_error_is_not_hidden_by_proxy_access(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(m, 'ROOT', Path(temp)), patch.object(m, 'PREFS', Path(temp)/'p.json'):
            with patch.object(m, 'wifi_ip', return_value='10.133.1.2'), patch.object(m, 'connectivity', return_value='online_proxy'), \
                 patch.object(m, 'wait_connectivity', return_value='online_proxy'), patch.object(m, 'context', return_value={}), \
                 patch.object(m, 'login_request', return_value=dict(body='密码错误', location='', url=m.ENTRY)), \
                 patch.object(m, 'keychain', return_value={'account':'123456','password':'mock','suffix':'@telecom'}):
                with self.assertRaisesRegex(RuntimeError, '密码错误'):
                    m.login(2, force=True)

if __name__ == '__main__':
    unittest.main()
