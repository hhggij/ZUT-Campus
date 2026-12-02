#!/usr/bin/env python3
"""Install/update the user's existing LaunchAgent. No root/admin password required."""
import datetime
import fcntl
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
HOME = Path.home()
ROOT = HOME / 'Library/Application Support/ZUTAutoLogin'
AGENT = HOME / 'Library/LaunchAgents/com.zut.camnet.plist'
UI_AGENT = HOME / 'Library/LaunchAgents/com.zut.campus.ui.plist'
LABEL = 'com.zut.camnet'
UI_LABEL = 'com.zut.campus.ui'
DOMAIN = 'gui/' + str(os.getuid())

def command(args, check=True):
    return subprocess.run(args, capture_output=True, text=True, check=check)

def install(create_desktop=True):
    if any(not (HERE / name).is_file() for name in ('CampusUI', 'campus.py', 'campus_metrics.py', 'notice_core.py', 'notice.txt', 'Campus.icns')):
        raise RuntimeError('安装文件不完整，请使用完整安装包')
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(ROOT, 0o700)
    backup = ROOT / ('backup-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    backup.mkdir(mode=0o700)
    for name in ('campus.py', 'campus_metrics.py', 'notice_core.py', 'notice.txt', 'CampusUI', 'Campus.icns', 'preferences-v2.json'):
        if (ROOT / name).exists():
            shutil.copy2(ROOT / name, backup / name)
    if AGENT.exists():
        shutil.copy2(AGENT, backup / 'com.zut.camnet.plist')
    if UI_AGENT.exists():
        shutil.copy2(UI_AGENT, backup / 'com.zut.campus.ui.plist')
    for name in ('campus.py', 'campus_metrics.py', 'notice_core.py', 'notice.txt', 'CampusUI', 'Campus.icns'):
        staged = ROOT / (name + '.new')
        shutil.copy2(HERE / name, staged)
        os.chmod(staged, 0o700)
        os.replace(staged, ROOT / name)
    # Migrate before stopping the working old agent. Errors leave old agent running.
    result = command(['/usr/bin/python3', str(ROOT / 'campus.py'), 'migrate'])
    print(result.stdout.strip())
    agent = dict(Label=LABEL, ProgramArguments=['/usr/bin/python3', str(ROOT / 'campus.py'), 'watch'],
                 RunAtLoad=True, KeepAlive=True, ThrottleInterval=30,
                 WorkingDirectory=str(ROOT),
                 StandardOutPath=str(ROOT / 'agent-v2.out'), StandardErrorPath=str(ROOT / 'agent-v2.err'))
    AGENT.parent.mkdir(parents=True, exist_ok=True)
    command(['/bin/launchctl', 'bootout', DOMAIN + '/' + LABEL], check=False)
    try:
        with open(AGENT, 'wb') as f:
            plistlib.dump(agent, f)
        os.chmod(AGENT, 0o600)
        command(['/bin/launchctl', 'bootstrap', DOMAIN, str(AGENT)])
    except Exception:
        saved = backup / 'com.zut.camnet.plist'
        if saved.exists():
            shutil.copy2(saved, AGENT)
            for name in ('campus.py', 'campus_metrics.py', 'notice_core.py', 'notice.txt', 'CampusUI', 'Campus.icns', 'preferences-v2.json'):
                if (backup / name).exists():
                    shutil.copy2(backup / name, ROOT / name)
            command(['/bin/launchctl', 'bootstrap', DOMAIN, str(AGENT)], check=False)
        raise
    if create_desktop:
        app = HOME / 'Desktop/ZUT Campus.app'
        contents = app / 'Contents'
        (contents / 'MacOS').mkdir(parents=True, exist_ok=True)
        (contents / 'Resources').mkdir(parents=True, exist_ok=True)
        shutil.copy2(HERE / 'Campus.icns', contents / 'Resources/Campus.icns')
        launcher = contents / 'MacOS/Campus'
        # ROOT is passed as a shell-quoted literal rather than evaluated user configuration.
        import shlex
        launcher.write_text('#!/bin/sh\nexec /usr/bin/python3 ' + shlex.quote(str(ROOT / 'campus.py')) + ' menu\n')
        os.chmod(launcher, 0o700)
        with open(contents / 'Info.plist', 'wb') as f:
            plistlib.dump(dict(CFBundleName='ZUT Campus', CFBundleDisplayName='ZUT Campus',
                               CFBundleIdentifier='com.zut.campus.menu', CFBundleExecutable='Campus',
                               CFBundlePackageType='APPL', CFBundleVersion='2.17',
                               CFBundleIconFile='Campus.icns', LSUIElement=True), f)
        os.utime(app, None)
    # The resident UI is independent of the authentication watcher. A normal Quit
    # stays quit; an unexpected nonzero exit may restart it.
    ui_agent = dict(Label=UI_LABEL, ProgramArguments=[str(ROOT / 'CampusUI'), 'tray'],
                    RunAtLoad=True, KeepAlive={'SuccessfulExit': False}, ThrottleInterval=10,
                    WorkingDirectory=str(ROOT),
                    StandardOutPath=str(ROOT / 'ui.out'), StandardErrorPath=str(ROOT / 'ui.err'))
    command(['/bin/launchctl', 'bootout', DOMAIN + '/' + UI_LABEL], check=False)
    # A dashboard opened directly can outlive its LaunchAgent and retain ui.lock.
    # Stop only this user's exact runtime path so it cannot keep showing old UI.
    pattern = '^' + re.escape(str(ROOT / 'CampusUI')) + r'( |$)'
    stopped = command(['/usr/bin/pkill', '-TERM', '-f', pattern], check=False)
    if getattr(stopped, 'returncode', 0) not in (0, 1):
        raise RuntimeError('旧版界面未能退出，请从菜单栏退出 ZUT Campus 后重新打开应用')
    # Wait for the old process to release the singleton lock before bootstrap.
    with (ROOT / 'ui.lock').open('a') as lock:
        deadline = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(lock, fcntl.LOCK_UN)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise RuntimeError('旧版界面尚未退出，请退出 ZUT Campus 后重新打开应用')
                time.sleep(0.05)
    try:
        with open(UI_AGENT, 'wb') as f:
            plistlib.dump(ui_agent, f)
        os.chmod(UI_AGENT, 0o600)
        command(['/bin/launchctl', 'bootstrap', DOMAIN, str(UI_AGENT)])
    except Exception:
        saved = backup / 'com.zut.campus.ui.plist'
        if saved.exists():
            shutil.copy2(saved, UI_AGENT)
            command(['/bin/launchctl', 'bootstrap', DOMAIN, str(UI_AGENT)], check=False)
        raise
    version_file = ROOT / 'app-version'
    version_file.write_text('2.17')
    os.chmod(version_file, 0o600)
    print('已安装：3秒检查校园网，登录及唤醒后自动工作。')
    print('已保留原有账号和默认配置。' if not create_desktop else '桌面入口：ZUT Campus.app；已保留原有账号和默认配置。')
    print('菜单栏图标已启用，关闭主窗口后继续驻留；登录系统后自动启动。')
    print('原服务备份：' + str(backup))
    return 0

if __name__ == '__main__':
    try:
        sys.exit(install(create_desktop='--no-desktop' not in sys.argv[1:]))
    except Exception as exc:
        print('安装未完成：' + (exc.stderr.strip() if isinstance(exc, subprocess.CalledProcessError) else str(exc)), file=sys.stderr)
        sys.exit(1)
