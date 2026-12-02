"""Read-only Dr.COM connection-duration sampling; never performs login or logout."""
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import time

INTERVAL = 120
# Prefer the exact online URL observed in this user's browser, then the known online template.
URLS = ('http://1.1.1.1:80/32', 'http://1.1.1.1:80/3.htm')

class NotOnline(ValueError):
    pass

def assignment(text, name):
    match = re.search(r'(?<![\w.])' + re.escape(name) + r'''\s*=\s*(['"])([^'"]*)\1''', text)
    return match.group(2).strip() if match else None

def parse_usage(page, expected_ip):
    if page.get('status') != 200 or page.get('stopped'):
        raise ValueError('认证统计页暂不可用')
    body = page.get('body', '')
    # Read literal variables only. Do not execute the school's JavaScript.
    scripts = '\n'.join(re.findall(r'<script\b[^>]*>(.*?)</script\s*>', body, re.I | re.S))
    scripts = re.sub(r'/\*.*?\*/', '', scripts, flags=re.S)
    scripts = re.sub(r'^\s*//.*$', '', scripts, flags=re.M)
    uid = assignment(scripts, 'uid')
    if uid == '':
        raise NotOnline('当前未认证')
    if not uid:
        raise ValueError('未找到在线统计字段')
    ip = assignment(scripts, 'v4ip') or assignment(scripts, 'v46ip')
    if not ip or ip != expected_ip:
        raise ValueError('统计页与当前 Wi-Fi IP 不一致')
    minutes = assignment(scripts, 'time')
    if minutes is None or not re.fullmatch(r'\d+', minutes):
        raise ValueError('时长字段暂不可用')
    seconds = int(minutes) * 60
    if seconds > 100 * 366 * 86400:
        raise ValueError('时长数值超出范围')
    session = hashlib.sha256((uid + '|' + ip + '|' + (assignment(scripts, 'olmac') or '')).encode()).hexdigest()
    return dict(duration_seconds=seconds,
                session_key=session, ip=ip, source='portal', connected=True)

def campus_ip(ip):
    try:
        return ipaddress.ip_address(ip) in ipaddress.ip_network('10.133.0.0/16')
    except ValueError:
        return False

def frozen(value, now):
    value = dict(value)
    if value.get('connected') and value.get('duration_seconds') is not None:
        value['duration_seconds'] += max(0, now - value.get('sampled_at', now))
        value['sampled_at'] = now
    value['connected'] = False
    return value

class MetricsStore:
    def __init__(self, root, get_ip, fetch):
        self.root, self.get_ip, self.fetch = Path(root), get_ip, fetch
        self.path = self.root / 'metrics.json'

    def read(self):
        try:
            value = json.loads(self.path.read_text())
            if not isinstance(value, dict):
                return {}
            value.pop('traffic_bytes', None)  # Ignore the removed feature's legacy cache.
            return value
        except (OSError, ValueError):
            return {}

    def write(self, value):
        value = dict(value)
        value.pop('traffic_bytes', None)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = self.path.with_suffix('.%d.tmp' % os.getpid())
        with os.fdopen(os.open(str(tmp), os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), 'w') as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        return value

    def observe(self, connected, ip, reset=False):
        """Maintain the local clock without HTTP requests or reading credentials."""
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.root / 'metrics.lock', 'a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            value, now = self.read(), time.time()
            if not connected:
                if value.get('connected'):
                    return self.write(dict(frozen(value, now), fresh=False))
                return value
            if reset or value.get('ip') != ip or not value.get('connected'):
                # New authentication starts a local estimate; only Check reads server usage.
                return self.write(dict(duration_seconds=0, sampled_at=now, ip=ip,
                                       connected=True, fresh=False, source='local'))
            return value

    def refresh(self, force=False):
        requested = time.time()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        with open(self.root / 'metrics.lock', 'a') as handle:
            # Separate from the authentication lock: usage reads never invoke authentication.
            fcntl.flock(handle, fcntl.LOCK_EX)
            cached = self.read()
            now, ip = time.time(), self.get_ip()
            if not campus_ip(ip):
                if cached.get('connected') is False and cached.get('message') == '未连接校园网络':
                    return cached
                return self.write(dict(frozen(cached, now), fresh=False, attempted_at=0,
                                       message='未连接校园网络'))
            same_ip = cached.get('ip') in (None, ip)
            age = now - cached.get('attempted_at', 0)
            if same_ip and not force and 0 <= age < INTERVAL:
                return cached
            # If another sampler just completed while this request waited, reuse its fresh result.
            if force and same_ip and cached.get('fresh') and cached.get('sampled_at', 0) >= requested:
                return cached
            if not same_ip:
                cached = {}
            message = '统计暂未更新'
            for url in URLS:
                try:
                    page = self.fetch(url + '?zut_stats=' + str(time.time_ns()))
                    value = parse_usage(page, ip)
                    # A network change during the HTTP request invalidates the captured session.
                    if self.get_ip() != ip:
                        raise ValueError('Wi-Fi 已切换，统计待刷新')
                    now = time.time()
                    return self.write(dict(value, sampled_at=now, attempted_at=now, fresh=True, message='已更新'))
                except NotOnline:
                    now = time.time()
                    return self.write(dict(frozen(cached, now), fresh=False, attempted_at=now,
                                           ip=ip, message='当前未认证'))
                except (ValueError, RuntimeError, OSError):
                    # Keep the last successful sample and its original timestamp; do not invent zeros.
                    message = '暂未更新，保留上次统计'
            return self.write(dict(cached, fresh=False, attempted_at=time.time(), ip=ip, message=message))
