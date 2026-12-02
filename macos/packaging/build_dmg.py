#!/usr/bin/env python3
"""Build the existing Mac release as a self-contained, drag-to-Applications DMG."""
from pathlib import Path
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
from dmg_layout import write_layout, read_layout

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
WORKSPACE = SOURCE.parent
VERSION = '2.17'
VOLUME = 'ZUT Campus ' + VERSION
STAGE = WORKSPACE / 'dmg-build' / ('ZUT-Campus-Mac-' + VERSION)
OUTPUT = WORKSPACE / ('ZUT-Campus-Mac-' + VERSION + '.dmg')
FILES = ('campus.py', 'campus_metrics.py', 'notice_core.py', 'notice.txt', 'UsageNotice.swift', 'CampusUI.swift', 'Appearance.swift', 'CampusUI', 'install.py',
         'test_campus.py', 'test_metrics.py', 'test_install.py', 'AppearanceTests.swift', 'test_appearance.py',
         'ConsentTests.swift', 'test_consent.py', 'test_settings.py',
         '使用说明.txt', 'Campus.icns', 'Icon.png', 'build_icon.py')

def command(args):
    subprocess.run([str(a) for a in args], check=True)

def build():
    STAGE.mkdir(parents=True, exist_ok=True)
    contents = STAGE / 'ZUT Campus.app/Contents'
    binaries, resources = contents/'MacOS', contents/'Resources'
    payload = resources/'Payload'
    for path in (binaries, resources, payload):
        path.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        source = SOURCE/name
        if name != "CampusUI":  # Generated below, absent from a source checkout.
            shutil.copy2(source, payload/name)
    command(['/usr/bin/swiftc', '-parse-as-library', payload/'UsageNotice.swift', payload/'Appearance.swift', payload/'CampusUI.swift', '-o', payload/'CampusUI',
             '-target', 'arm64-apple-macos13.0', '-framework', 'AppKit', '-framework', 'QuartzCore', '-framework', 'CryptoKit',
             '-module-cache-path', '/tmp/zut-swift-module-cache'])
    command(['/usr/bin/codesign', '--force', '--sign', '-', payload/'CampusUI'])
    shutil.copy2(WORKSPACE/'LICENSE', resources/'LICENSE')
    hashes = {name: hashlib.sha256((payload/name).read_bytes()).hexdigest() for name in FILES}
    (resources/'Payload-SHA256.json').write_text(json.dumps(hashes, ensure_ascii=False, indent=2))
    shutil.copy2(SOURCE/'Campus.icns', resources/'Campus.icns')
    sources = resources/'BuildSource'
    sources.mkdir(exist_ok=True)
    for name in ('Installer.swift', 'build_dmg.py', 'DiskBackground.swift', 'dmg_layout.py'):
        shutil.copy2(HERE/name, sources/name)
    with (contents/'Info.plist').open('wb') as f:
        plistlib.dump(dict(CFBundleName='ZUT Campus', CFBundleDisplayName='ZUT Campus',
                           CFBundleIdentifier='com.zut.campus', CFBundleExecutable='Campus',
                           CFBundlePackageType='APPL', CFBundleShortVersionString=VERSION, CFBundleVersion=VERSION,
                           CFBundleIconFile='Campus.icns', LSMinimumSystemVersion='13.0',
                           NSHighResolutionCapable=True, LSUIElement=True), f)
    command(['/usr/bin/swiftc', '-parse-as-library', SOURCE/'UsageNotice.swift', HERE/'Installer.swift', '-o', binaries/'Campus',
             '-target', 'arm64-apple-macos13.0',
             '-framework', 'AppKit', '-framework', 'CryptoKit',
             '-module-cache-path', '/tmp/zut-swift-module-cache'])
    os.chmod(binaries/'Campus', 0o755)
    command(['/usr/bin/codesign', '--force', '--sign', '-', contents.parent])
    command(['/usr/bin/codesign', '--verify', '--deep', '--strict', contents.parent])
    command([binaries/'Campus', '--verify-only'])
    applications = STAGE/'应用程序'
    if not applications.is_symlink():
        applications.symlink_to('/Applications', target_is_directory=True)
    background = STAGE/'.background'
    background.mkdir(exist_ok=True)
    renderer = WORKSPACE/'dmg-build/RenderDiskBackground'
    command(['/usr/bin/swiftc', HERE/'DiskBackground.swift', '-o', renderer,
             '-framework', 'AppKit', '-module-cache-path', '/tmp/zut-swift-module-cache'])
    command([renderer, background/'install.png'])
    write_layout(STAGE, VOLUME)
    layout = read_layout(STAGE/'.DS_Store')
    assert ('ZUT Campus.app', 'Iloc') in layout and ('应用程序', 'Iloc') in layout
    assert sorted(p.name for p in STAGE.iterdir() if not p.name.startswith('.')) == ['ZUT Campus.app', '应用程序']
    # Build the HFS filesystem in user space, then wrap/compress it as UDIF.
    # This does not attach a disk device or require DiskManagement access.
    raw = WORKSPACE / ('dmg-build/ZUT-Campus-Mac-' + VERSION + '-hfs.dmg')
    command(['/usr/bin/hdiutil', 'makehybrid', '-hfs', '-hfs-volume-name', VOLUME, '-hfs-openfolder', STAGE,
             '-o', raw, '-ov', STAGE])
    command(['/usr/bin/hdiutil', 'convert', raw, '-format', 'UDZO', '-o', OUTPUT, '-ov'])
    command(['/usr/bin/hdiutil', 'verify', OUTPUT])
    print('Created:', OUTPUT)

if __name__ == '__main__':
    build()
