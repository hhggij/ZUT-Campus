#!/usr/bin/env python3
"""ZUT Windows campus login. Ported from macOS 2.17; credentials stay in Windows Credential Manager."""
import base64
import concurrent.futures
import contextlib
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode, urlparse, urljoin, parse_qs
from campus_metrics import MetricsStore
from notice_core import accepted as notice_accepted
from win_platform import ROOT, wifi_ip, keychain, system_proxy, file_lock

PREFS = ROOT / 'preferences-v2.json'
ENTRY = 'http://1.1.1.1:80/'
SUFFIXES = ('@cmcc', '@telecom', '@unicom')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) ZUTCampus/2.0.0'

def run(argv, **kw):
    if sys.platform == 'win32':
        kw.setdefault('creationflags', subprocess.CREATE_NO_WINDOW)
    return subprocess.run(argv, capture_output=True, timeout=kw.pop('timeout', 15), **kw)

def require_consent():
    if not notice_accepted(ROOT):
        raise RuntimeError('请先打开 ZUT Campus，阅读并同意《使用须知与免责声明》')

def defaults():
    return {'profile': 1, 'enabled': True, 'paused': False, 'configured': [False, False]}

def preferences():
    try:
        value = json.loads(PREFS.read_text(encoding='utf-8'))
        return dict(defaults(), **value)
    except (OSError, ValueError):
        return defaults()

def save_preferences(value):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = PREFS.with_suffix('.%d.tmp' % os.getpid())
    with os.fdopen(os.open(str(tmp), os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'w', encoding='utf-8') as f:
        json.dump(value, f)
    os.replace(tmp, PREFS)

def result_snapshot(message, category='info', detail=''):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    value = dict(message=message, category=category, detail=detail, time=time.time())
    tmp = ROOT / ('result.%d.tmp' % os.getpid())
    with os.fdopen(os.open(str(tmp), os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False)
    os.replace(tmp, ROOT / 'result.json')
    return value

def log(message):
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = ROOT / 'windows-v2.log'
    if path.exists() and path.stat().st_size > 256000:
        os.replace(path, path.with_suffix('.old'))
    with os.fdopen(os.open(str(path), os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600), 'a', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + message + '\n')

def campus_ip(value):
    try:
        return ipaddress.ip_address(value) in ipaddress.ip_network('10.133.0.0/16')
    except ValueError:
        return False

def allowed_portal(url):
    try:
        u = urlparse(url)
        return u.scheme == 'http' and u.hostname == '1.1.1.1' and u.port in (None, 80, 801) and not u.username and not u.password
    except ValueError:
        return False

class Http:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='zut-session-')
        self.cookie = str(Path(self.tmp.name) / 'cookies')

    def close(self):
        self.tmp.cleanup()

    def fetch(self, url, body=None, timeout=8, route='direct', proxy=''):
        if allowed_portal(url) and (route != 'direct' or proxy):
            raise RuntimeError('认证请求必须直连，已停止')
        with tempfile.TemporaryDirectory(prefix='zut-request-') as directory:
            h, b = Path(directory) / 'headers', Path(directory) / 'body'
            cmd = [str(Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'curl.exe') if sys.platform == 'win32' else '/usr/bin/curl', '--disable', '--silent', '--show-error',
                   '--connect-timeout', '3', '--max-time', str(timeout),
                   '--proto', '=http,https', '--max-filesize', '2097152',
                   '--dump-header', str(h), '--output', str(b), '--write-out', '%{http_code}',
                   '--header', 'Cache-Control: no-cache, no-store', '--header', 'Pragma: no-cache',
                   '--user-agent', UA]
            if route == 'direct':
                ip = wifi_ip()
                if not campus_ip(ip):
                    raise RuntimeError('请先连接校园网络')
                cmd += ['--noproxy', '*', '--interface', ip]
            elif proxy:
                cmd += ['--proxy', proxy, '--noproxy', '']
            else:
                # Default route supports TUN-based proxies without binding fake IPs to en0.
                cmd += ['--noproxy', '*']
            if allowed_portal(url):
                cmd += ['--cookie', self.cookie, '--cookie-jar', self.cookie, '--referer', ENTRY]
            if body is not None:
                if not allowed_portal(url):
                    raise RuntimeError('认证地址不匹配，未发送账号密码')
                cmd += ['--header', 'Content-Type: application/x-www-form-urlencoded', '--data-binary', '@-']
            cmd += [url]
            try:
                p = run(cmd, input=body, timeout=timeout + 3)
            except subprocess.TimeoutExpired:
                raise RuntimeError('网络请求超时')
            if p.returncode:
                # Do not log curl's URL-containing diagnostics or server body.
                raise RuntimeError('校园网直连请求失败（%d）' % p.returncode)
            headers = {}
            for line in h.read_text(encoding='iso-8859-1').splitlines():
                if ':' in line:
                    key, val = line.split(':', 1)
                    headers[key.lower()] = val.strip()
            raw = b.read_bytes()
            text = None
            for encoding in ('utf-8', 'gb18030'):
                try:
                    text = raw.decode(encoding)
                    break
                except (UnicodeError, LookupError):
                    pass
            return {'status': int(p.stdout), 'body': text if text is not None else raw.decode('utf-8', 'replace'),
                    'url': url, 'location': headers.get('location', ''), 'stopped': False}

    def portal(self, url, body=None):
        for _ in range(5):
            if not allowed_portal(url):
                raise RuntimeError('认证地址不匹配，已停止')
            result = self.fetch(url, body)
            if result['status'] not in (301, 302, 303, 307, 308) or not result['location']:
                return result
            next_url = urljoin(url, result['location'])
            result['location'] = next_url
            if not allowed_portal(next_url):
                # Preserve error codes, without visiting HTTPS portals with invalid certificates.
                result['stopped'] = True
                return result
            if result['status'] in (301, 302, 303):
                body = None
            url = next_url
        raise RuntimeError('认证页跳转次数过多')

def connectivity():
    """TLS/content-verified success; request errors are unknown, not login failures."""
    targets = [('https://www.baidu.com/robots.txt', r'User-agent:\s*Baiduspider'),
               ('https://www.qq.com/robots.txt', r'User-agent:\s*\*'),
               ('https://www.apple.com/library/test/success.html', r'<body>\s*Success\s*</body>')]
    def check(target, route='direct', proxy=''):
        client = Http()
        try:
            kwargs = dict(timeout=4)
            if route != 'direct':
                kwargs.update(route=route, proxy=proxy)
            result = client.fetch(target[0] + '?zut=' + str(time.time_ns()), **kwargs)
            if result['status'] == 200 and not result['location'] and re.search(target[1], result['body'], re.I):
                return 'online' if route == 'direct' else 'online_proxy'
            return 'unknown'
        except (RuntimeError, OSError):
            return 'unknown'
        finally:
            client.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check, targets))
    if 'online' in results:
        return 'online'
    # HTTP can demonstrate a captive redirect, but cannot establish online success.
    client = Http()
    try:
        page = client.fetch('http://captive.apple.com/hotspot-detect.html?zut=' + str(time.time_ns()), timeout=3)
        redirected = page['status'] in (301, 302, 303, 307, 308) and urlparse(page['location']).hostname == '1.1.1.1'
        captive_body = re.search(r'Dr\.COMWebLoginID|/eportal/|AC认证', page['body'], re.I)
        if redirected or captive_body:
            return 'offline'
    except (RuntimeError, OSError):
        pass
    finally:
        client.close()
    proxy = system_proxy()
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda target: check(target, 'system', proxy), targets))
    return 'online_proxy' if 'online_proxy' in results else 'unknown'

def internet_reachable():
    return connectivity() in ('online', 'online_proxy')

def wait_connectivity(ip):
    state = 'unknown'
    for delay in (1, 2, 3):
        time.sleep(delay)
        if wifi_ip() != ip:
            raise RuntimeError('校园网卡已切换，停止检测')
        state = connectivity()
        if state in ('online', 'online_proxy'):
            return state
    return state

def recently_submitted(p, ip, index):
    last = p.get('last_submission') or {}
    age = time.time() - last.get('time', 0)
    return last.get('ip') == ip and last.get('profile') == index and 0 <= age < 900

def query(url):
    return {k: v[-1] for k, v in parse_qs(urlparse(url).query, keep_blank_values=True).items()}

def context(client, ip):
    page = client.portal(ENTRY + 'a70.htm')
    if page['status'] != 200 or page['stopped'] or not re.search(r'Dr\.COM|\bss5\s*=|\bv46ip\s*=', page['body'], re.I):
        raise RuntimeError('未取得校园认证页，未提交登录')
    q = query(page['url'])
    match = re.search(r'\b(?:ss5|v46ip)\s*=\s*[\'"]\s*(10\.133\.\d{1,3}\.\d{1,3})', page['body'])
    seen = q.get('wlanuserip') or q.get('ip') or (match.group(1) if match else ip)
    if seen != ip or not campus_ip(seen):
        raise RuntimeError('认证页 IP 与本机校园网卡 不一致，已停止')
    values = dict(wlanuserip=ip, wlanacip=q.get('wlanacip', 'null'), wlanacname=q.get('wlanacname', 'null'), session=q.get('session', 'null'))
    filled = dict(values, vlanid='0', ip=ip, ssid='null', areaID='null', mac='00-00-00-00-00-00')
    page = client.portal(ENTRY + 'a70.htm?' + urlencode(filled))
    if page['status'] != 200 or page['stopped']:
        raise RuntimeError('认证入口跳转异常，未提交登录')
    q = query(page['url'])
    for key in ('wlanacip', 'wlanacname', 'session'):
        values[key] = q.get(key, values[key])
    return values

def login_request(client, values, credentials):
    params = dict(values, c='ACSetting', a='Login', protocol='http:', hostname='1.1.1.1', port='80',
                  iTermType='2', mac='00-00-00-00-00-00', ip=values['wlanuserip'], redirect='null',
                  enAdvert='0', queryACIP='0', loginMethod='1')
    fields = dict(DDDDD=',1,' + credentials['account'] + credentials['suffix'], upass=credentials['password'],
                  R1='0', R2='', R3='0', R6='1', para='00', buttonClicked='', redirect_url='',
                  err_flag='', username='', password='', user='', cmd='', Login='')
    fields['0MKKey'] = '123456'
    return client.portal('http://1.1.1.1:801/eportal/?' + urlencode(params), urlencode(fields).encode('utf-8'))

def response_text(page):
    q = query(page.get('location') or page['url'])
    code = ''
    try:
        encoded = q.get('ErrorMsg', '')
        code = base64.b64decode(encoded + '=' * (-len(encoded) % 4)).decode('utf-8', 'replace')
    except (ValueError, TypeError):
        pass
    return page['body'] + '\n' + code, q.get('ACLogOut', ''), code

def lock(name):
    return file_lock(ROOT / name, blocking=False)

def check_credentials_response(page, index):
    text, _, _ = response_text(page)
    if re.search(r'password (?:is )?(?:wrong|incorrect)|incorrect password|密码(?:错误|不正确)', text, re.I):
        raise RuntimeError('密码错误，请修改配置%d' % index)
    if re.search(r'user(?:name)? (?:does not exist|not found)|account (?:does not exist|not found)|账号不存在|用户不存在', text, re.I):
        raise RuntimeError('账号或运营商错误，请修改配置%d' % index)

def login(index=1, automatic=False, *, force=False, _locked=False):
    require_consent()
    with contextlib.nullcontext() if _locked else lock('operation.lock'):
        p = preferences()
        if automatic and (p['paused'] or not p['enabled']):
            return '自动连接已暂停'
        if not automatic:
            p.update(profile=index, paused=False)
            save_preferences(p)
        ip = wifi_ip()
        if not campus_ip(ip):
            raise RuntimeError('请先连接 zut-stu 校园网络')
        state = connectivity()
        if state == 'online' and not force:
            observe_usage(True, ip)
            return '已联网'
        if state == 'online_proxy' and not force:
            observe_usage(True, ip)
            return '网络可用'
        if not force and state == 'unknown' and recently_submitted(p, ip, index):
            return '认证已提交，联网检测暂不可用'
        if state == 'offline':
            observe_usage(False, ip)
        credentials = keychain(index)
        if not credentials:
            raise RuntimeError('请先设置配置%d' % index)
        client = Http()
        try:
            values = context(client, ip)
            for attempt in range(2):
                if wifi_ip() != ip:
                    raise RuntimeError('校园网卡已切换，停止认证')
                page, error = None, None
                try:
                    page = login_request(client, values, credentials)
                except RuntimeError as exc:
                    error = exc
                if force and page:
                    check_credentials_response(page, index)
                state = wait_connectivity(ip)
                if state == 'online':
                    observe_usage(True, ip, reset=True)
                    log('配置%d：连接成功' % index)
                    return '连接成功'
                if state == 'online_proxy':
                    observe_usage(True, ip, reset=True)
                    return '网络可用，校园网认证暂未确认'
                if error:
                    p = preferences()
                    p['last_submission'] = dict(ip=ip, profile=index, time=time.time())
                    save_preferences(p)
                    log('提交后网络检测未确认；暂停重复提交15分钟')
                    return '认证结果暂未确认，请检查实际网络'
                text, ac, code = response_text(page)
                check_credentials_response(page, index)
                if state == 'unknown':
                    p = preferences()
                    p['last_submission'] = dict(ip=ip, profile=index, time=time.time())
                    save_preferences(p)
                    log('认证已提交；联网检测暂不可用，暂停重复提交15分钟')
                    return '认证已提交，联网检测暂不可用'
                retry = bool(re.search(r'inuse\s*,?\s*login again|重新登[录陆]|AC认证失败|AC authentication fail', text, re.I)) or (ac == '5' and code in ('512', '1', ''))
                if attempt == 0 and retry:
                    time.sleep(3)
                    values = context(client, ip)
                    continue
                raise RuntimeError('未确认联网，请检查配置或稍后重试')
        finally:
            client.close()

def logout(*, _locked=False):
    require_consent()
    with contextlib.nullcontext() if _locked else lock('operation.lock'):
        p = preferences()
        p['paused'] = True  # Even on request failure, do not reconnect behind the user's back.
        p.pop('last_submission', None)
        save_preferences(p)
        ip = wifi_ip()
        observe_usage(False, ip)
        if not campus_ip(ip):
            return '已暂停自动连接；当前不在校园网'
        client = Http()
        try:
            values = context(client, ip)
            page = client.portal(ENTRY + '3.htm?' + urlencode(values))
            match = re.search(r'\bolmac\s*=\s*[\'"]([0-9a-fA-F:-]{12,17})', page['body'])
            params = dict(values, c='ACSetting', a='Logout', port='80', hostname='1.1.1.1', iTermType='2', queryACIP='0', mac=match.group(1) if match else '')
            result = client.portal('http://1.1.1.1:801/eportal/?' + urlencode(params), b'')
            _, ac, _ = response_text(result)
            accepted = ac == '1' or bool(re.search(r'\bMsg\s*=\s*14\s*;', result['body']))
            time.sleep(1)
            state = connectivity()
            if accepted and state == 'offline':
                log('已注销；自动连接暂停')
                return '已注销'
            if accepted and state == 'unknown':
                return '已提交注销，自动连接已暂停'
            if accepted and state == 'online_proxy':
                return '已提交注销，自动连接已暂停；代理仍可联网'
            return '已暂停自动连接；注销结果未确认'
        finally:
            client.close()

def switch_profile(index):
    require_consent()
    # Hold one operation lock through logout and login so the watcher cannot race the switch.
    with lock('operation.lock'):
        p = preferences()
        if p['profile'] == index:
            return None
        ip = wifi_ip()
        state = connectivity() if campus_ip(ip) else 'away'
        if state not in ('online', 'online_proxy'):
            # Choosing a profile while disconnected must not ask for credentials or start login.
            p['profile'] = index
            save_preferences(p)
            if state in ('offline', 'away'):
                observe_usage(False, ip)
            return None
        if not p['configured'][index-1] and not configure(index):
            return '已取消'
        # Resolve missing credentials before disconnecting the working account.
        if not keychain(index):
            raise RuntimeError('请先设置配置%d' % index)
        outcome = logout(_locked=True)
        if outcome != '已注销' and not outcome.startswith('已提交注销') and connectivity() != 'offline':
            raise RuntimeError('注销结果未确认，未切换配置，请刷新后重试')
        log('开始切换到配置%d' % index)
        # The public proxy may remain reachable after logout; still submit the new account.
        return login(index, force=True, _locked=True)

def configure(index):
    raise RuntimeError('请先在设置中填写配置%d' % index)


def save_profile(index, account, password, suffix):
    require_consent()
    if index not in (1, 2):
        raise RuntimeError('无效配置')
    account = account.strip()
    with lock('operation.lock'):
        if not password:
            password = (keychain(index) or {}).get('password', '')
        if not re.fullmatch(r'\d{1,16}', account) or not 1 <= len(password) <= 16 or suffix not in SUFFIXES:
            raise RuntimeError('学号须为1至16位数字，密码须为1至16位')
        keychain(index, dict(account=account, password=password, suffix=suffix))
        p = preferences()
        p['configured'][index-1] = True
        p.pop('last_submission', None)
        save_preferences(p)
    return snapshot()


def message_category(message):
    if '暂' in message or '未确认' in message:
        return 'warning'
    if '代理' in message:
        return 'info'
    if message in ('连接成功', '已联网', '已注销', '已保存'):
        return 'success'
    return 'info'

def snapshot():
    p = preferences()
    result = {}
    try:
        result = json.loads((ROOT / 'result.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        pass
    return dict(auto=p['enabled'] and not p['paused'], profile=p['profile'], configured=p['configured'], result=result,
                metrics=metrics_store().read())

def metrics_store():
    def fetch(url):
        client = Http()
        try:
            return client.portal(url)
        finally:
            client.close()
    return MetricsStore(ROOT, wifi_ip, fetch)

def observe_usage(connected, ip, reset=False):
    # Local clock bookkeeping only; failure must never interrupt authentication.
    try:
        return metrics_store().observe(connected, ip, reset=reset)
    except (OSError, ValueError, RuntimeError):
        return {}

def checked_usage(state, ip):
    store = metrics_store()
    if state in ('offline', 'away'):
        observe_usage(False, ip)
    elif state in ('online', 'online_proxy'):
        observe_usage(True, ip)
    try:
        value = store.refresh(force=True)
    except (OSError, ValueError, RuntimeError):
        value = dict(store.read(), fresh=False)
    return ''

def perform_action(action):
    """Stable JSON bridge for the persistent native window; no confirmation popups."""
    detail = ''
    try:
        if action == 'snapshot':
            return snapshot()
        require_consent()
        if action in ('switch1', 'switch2'):
            message = switch_profile(int(action[-1]))
            if message is None:
                return snapshot()
            value = result_snapshot(message, message_category(message))
            return dict(snapshot(), message=value['message'], category=value['category'])
        if action in ('select1', 'select2'):
            with lock('operation.lock'):
                p = preferences()
                p['profile'] = int(action[-1])
                save_preferences(p)
            return snapshot()
        if action in ('metrics', 'metrics_force'):
            # Independent read-only action: no account lookup, auth submit, or result-popup changes.
            try:
                value = metrics_store().refresh(force=action == 'metrics_force')
            except (OSError, ValueError, RuntimeError):
                value = dict(metrics_store().read(), fresh=False, message='统计暂未更新')
            return {'metrics': value}
        if action in ('connect1', 'connect2'):
            index = int(action[-1])
            if not preferences()['configured'][index-1] and not configure(index):
                return dict(snapshot(), message='已取消', category='info')
            message = login(index)
        elif action == 'logout':
            message = logout()
        elif action in ('edit1', 'edit2'):
            with lock('operation.lock'):
                saved = configure(int(action[-1]))
            message = '已保存' if saved else '已取消'
        elif action == 'check':
            ip = wifi_ip()
            state = connectivity() if campus_ip(ip) else 'away'
            detail = checked_usage(state, ip)
            if state in ('offline', 'away'):
                observe_usage(False, ip)
            message = {'online': '已联网', 'online_proxy': '网络可用', 'offline': '需要认证',
                       'unknown': '联网检测暂不可用，不代表连接失败', 'away': '未连接校园网'}[state]
        elif action == 'toggle':
            with lock('operation.lock'):
                p = preferences()
                on = not (p['enabled'] and not p['paused'])
                p.update(enabled=on, paused=not on)
                save_preferences(p)
            message = '已恢复自动连接' if on else '已暂停自动连接'
        else:
            raise RuntimeError('未知操作')
        value = result_snapshot(message, message_category(message), detail)
    except Exception as exc:
        message = str(exc) if isinstance(exc, RuntimeError) else '操作暂未完成，请稍后重试'
        if '已有校园网操作' in message:
            message, category = '后台正在认证，请稍候再试', 'info'
        elif '密码错误' in message or '账号或运营商错误' in message:
            category = 'error'
        else:
            category = 'warning'
        log('手动操作：' + message)
        value = result_snapshot(message, category)
    return dict(snapshot(), message=value['message'], category=value['category'], detail=value.get('detail', ''))

