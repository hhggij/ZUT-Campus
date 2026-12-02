"""Windows adapters, Credential Manager, file locks and per-user startup."""
import contextlib
import ctypes as C
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import sys

VERSION = '2.0.5'
REPOSITORY = 'https://github.com/hhggij/ZUT-Campus'
ROOT = Path(os.environ.get('ZUT_DATA_DIR', Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'ZUTCampus'))
ASSETS = Path(__file__).resolve().parent
U32, U64, PTR = C.c_uint32, C.c_uint64, C.c_void_p


def system_dark_mode():
    """Read the Windows app theme directly, including changes while running."""
    if sys.platform != 'win32':
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
            return not bool(winreg.QueryValueEx(key, 'AppsUseLightTheme')[0])
    except OSError:
        return None


def window_backdrop(handle, dark):
    """Enable Desktop Acrylic and extend its composition into the client area."""
    if sys.platform != 'win32' or sys.getwindowsversion().build < 22621:
        return False
    dwm = C.WinDLL('dwmapi')
    dwm.DwmSetWindowAttribute.argtypes = [PTR, U32, PTR, U32]
    dwm.DwmSetWindowAttribute.restype = C.c_long
    dwm.DwmExtendFrameIntoClientArea.argtypes = [PTR, PTR]
    dwm.DwmExtendFrameIntoClientArea.restype = C.c_long
    hwnd = PTR(handle)
    immersive_dark = C.c_int(dark)
    dwm.DwmSetWindowAttribute(hwnd, 20, C.byref(immersive_dark), C.sizeof(immersive_dark))
    material = C.c_int(3)  # DWMSBT_TRANSIENTWINDOW, Desktop Acrylic.
    result = dwm.DwmSetWindowAttribute(hwnd, 38, C.byref(material), C.sizeof(material))
    margins = (C.c_int * 4)(-1, -1, -1, -1)
    extended = dwm.DwmExtendFrameIntoClientArea(hwnd, C.byref(margins))
    return result == 0 and extended == 0


class SocketAddress(C.Structure):
    _fields_ = [('address', PTR), ('length', C.c_int)]


class Unicast(C.Structure):
    pass


Unicast._fields_ = [('alignment', U64), ('next', C.POINTER(Unicast)), ('socket', SocketAddress)]


class Adapter(C.Structure):
    pass


Adapter._fields_ = [('alignment', U64), ('next', C.POINTER(Adapter)), ('name', C.c_char_p),
                    ('unicast', C.POINTER(Unicast)), ('anycast', PTR), ('multicast', PTR),
                    ('dns', PTR), ('suffix', C.c_wchar_p), ('description', C.c_wchar_p),
                    ('friendly', C.c_wchar_p), ('physical', C.c_ubyte * 8), ('physical_length', U32),
                    ('flags', U32), ('mtu', U32), ('if_type', U32), ('oper_status', C.c_int)]


def campus_ip(value):
    try:
        return ipaddress.ip_address(value) in ipaddress.ip_network('10.133.0.0/16')
    except ValueError:
        return False


def choose_adapter(candidates):
    valid = [a for a in candidates if a['up'] and a['type'] in (71, 6) and campus_ip(a['ip'])
             and not re.search(r'virtual|vpn|tap-|tun\b|hyper-v|vmware|parallels', a.get('description', ''), re.I)]
    valid.sort(key=lambda a: (a['type'] != 71, a['name'], a['ip']))
    return valid[0] if valid else {}


def network_adapter():
    if sys.platform != 'win32':
        return {}
    dll = C.WinDLL('iphlpapi', use_last_error=True)
    fn = dll.GetAdaptersAddresses
    fn.argtypes = [U32, U32, PTR, PTR, C.POINTER(U32)]
    fn.restype = U32
    size = U32(16384)
    for _ in range(3):
        buffer = C.create_string_buffer(size.value)
        result = fn(socket.AF_INET, 14, None, buffer, C.byref(size))
        if result == 111:
            continue
        if result not in (0, 232):
            raise RuntimeError('无法读取 Windows 网卡状态（%d）' % result)
        if result == 232:
            return {}
        candidates = []
        item = C.cast(buffer, C.POINTER(Adapter))
        while item:
            a = item.contents
            u = a.unicast
            while u:
                address = u.contents.socket
                if address.address and address.length >= 16:
                    raw = C.string_at(address.address, 16)
                    if int.from_bytes(raw[:2], 'little') == socket.AF_INET:
                        candidates.append(dict(ip=socket.inet_ntoa(raw[4:8]), name=a.friendly or '',
                                               description=a.description or '', type=a.if_type,
                                               up=a.oper_status == 1))
                u = u.contents.next
            item = a.next
        return choose_adapter(candidates)
    raise RuntimeError('网卡状态正在变化，请稍后重试')


def wifi_ip():
    return network_adapter().get('ip', '')


class FileTime(C.Structure):
    _fields_ = [('low', U32), ('high', U32)]


class Credential(C.Structure):
    _fields_ = [('flags', U32), ('type', U32), ('target', C.c_wchar_p), ('comment', C.c_wchar_p),
                ('written', FileTime), ('size', U32), ('blob', PTR), ('persist', U32),
                ('attribute_count', U32), ('attributes', PTR), ('alias', C.c_wchar_p), ('username', C.c_wchar_p)]


def keychain(index, value=None, *, _target_prefix='ZUTCampus/Windows/v2'):
    if index not in (1, 2):
        raise RuntimeError('无效配置')
    if sys.platform != 'win32':
        raise RuntimeError('账号保存功能需要在 Windows 上运行')
    dll = C.WinDLL('advapi32', use_last_error=True)
    target = _target_prefix + '/profile%d' % index
    if value is not None:
        blob = C.create_string_buffer(json.dumps(value, ensure_ascii=False).encode('utf-8'))
        entry = Credential(type=1, target=target, comment='ZUT Campus 校园网配置', size=len(blob.raw)-1,
                           blob=C.cast(blob, PTR), persist=2, username='profile%d' % index)
        dll.CredWriteW.argtypes = [C.POINTER(Credential), U32]
        dll.CredWriteW.restype = C.c_int
        if not dll.CredWriteW(C.byref(entry), 0):
            raise RuntimeError('保存到 Windows 凭据管理器失败（%d）' % C.get_last_error())
        return value
    found = C.POINTER(Credential)()
    dll.CredReadW.argtypes = [C.c_wchar_p, U32, U32, C.POINTER(C.POINTER(Credential))]
    dll.CredReadW.restype = C.c_int
    if not dll.CredReadW(target, 1, 0, C.byref(found)):
        code = C.get_last_error()
        if code == 1168:
            return None
        raise RuntimeError('读取 Windows 凭据管理器失败（%d）' % code)
    dll.CredFree.argtypes = [PTR]
    try:
        return json.loads(C.string_at(found.contents.blob, found.contents.size).decode('utf-8'))
    finally:
        dll.CredFree(found)


@contextlib.contextmanager
def file_lock(path, blocking=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        if path.stat().st_size == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        if sys.platform == 'win32':
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError('已有校园网操作正在运行') from exc
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
            except BlockingIOError as exc:
                raise RuntimeError('已有校园网操作正在运行') from exc
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def startup(enabled=None):
    if sys.platform != 'win32':
        return False
    import winreg
    key_path = r'Software\Microsoft\Windows\CurrentVersion\Run'
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        if enabled is None:
            try:
                winreg.QueryValueEx(key, 'ZUTCampus')
                return True
            except FileNotFoundError:
                return False
        if enabled:
            if not getattr(sys, 'frozen', False):
                raise RuntimeError('请安装打包版后开启登录启动')
            winreg.SetValueEx(key, 'ZUTCampus', 0, winreg.REG_SZ, '"%s" --tray' % sys.executable)
        else:
            try:
                winreg.DeleteValue(key, 'ZUTCampus')
            except FileNotFoundError:
                pass
    return bool(enabled)


def system_proxy():
    if sys.platform != 'win32':
        return ''
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\CurrentVersion\Internet Settings') as key:
            if not winreg.QueryValueEx(key, 'ProxyEnable')[0]:
                return ''
            value = winreg.QueryValueEx(key, 'ProxyServer')[0]
        choices = dict(part.split('=', 1) for part in value.split(';') if '=' in part)
        address = choices.get('https', choices.get('http', value))
        if re.fullmatch(r'(?:127\.0\.0\.1|localhost):[0-9]{1,5}', address):
            if 0 < int(address.rsplit(':', 1)[1]) < 65536:
                return 'http://' + address
    except (OSError, ValueError, TypeError):
        pass
    return ''
