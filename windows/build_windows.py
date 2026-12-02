"""Build on Windows, run the frozen executable's UI smoke test, then package."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
from win_platform import VERSION


def run(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def main():
    if sys.platform != 'win32':
        raise SystemExit('EXE 必须在 Windows 上构建。可使用仓库内的 GitHub Actions。')
    os.chdir(HERE)
    from PIL import Image
    Image.open(HERE.parent/'macos/Icon.png').save(HERE/'Campus.ico', sizes=[(16,16), (32,32), (48,48), (64,64), (128,128), (256,256)])
    licenses = HERE/'third_party_licenses'
    licenses.mkdir(exist_ok=True)
    versions = {}
    for name in ['PySide6-Essentials', 'shiboken6', 'Pillow']:
        distribution = importlib.metadata.distribution(name)
        versions[name] = distribution.version
        for file in distribution.files or []:
            path = str(file).lower()
            if any(part in path for part in ['license', 'copying', 'copyright']) and file.suffix.lower() in ('.txt', '.md', '.rst', ''):
                origin = distribution.locate_file(file)
                if origin.is_file():
                    destination = licenses/name/str(file).replace('../', '').replace('..\\', '')
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(origin, destination)
    (licenses/'versions.json').write_text(json.dumps(versions, indent=2), encoding='utf-8')
    run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--onedir',
         '--name', 'ZUT-Campus', '--icon', HERE/'Campus.ico', '--add-data', 'notice.txt;.',
         '--add-data', 'THIRD_PARTY_NOTICES.txt;.', '--add-data', '../LICENSE;.',
         '--add-data', 'third_party_licenses;third_party_licenses', '--exclude-module', 'tkinter',
         '--exclude-module', 'PySide6.QtQml', '--exclude-module', 'PySide6.QtQuick', 'app.py'])
    app = HERE/'dist/ZUT-Campus'
    for name in ['LICENSE', 'windows/README.md', 'windows/THIRD_PARTY_NOTICES.txt', 'windows/notice.txt']:
        shutil.copy2(HERE.parent/name, app/Path(name).name)
    shutil.copytree(licenses, app/'third_party_licenses', dirs_exist_ok=True)
    output = HERE/'release'
    output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='zut-ci-smoke-') as temp:
        report = Path(temp)/'report.json'
        run([app/'ZUT-Campus.exe', '--preview', '--smoke-test'], timeout=40,
            env={**os.environ, 'ZUT_DATA_DIR':temp, 'ZUT_SMOKE_REPORT':str(report),
                 'ZUT_SMOKE_OUTPUT':str(output/'Windows-Settings.png')})
        if not report.exists() or not json.loads(report.read_text(encoding='utf-8')).get('passed'):
            raise RuntimeError('打包后的 Windows EXE 未通过界面检查')
        shutil.copy2(report, output/'smoke-report.json')
    shutil.make_archive(str(output/('ZUT-Campus-Windows-'+VERSION+'-Portable')), 'zip', HERE/'dist', 'ZUT-Campus')
    compiler = shutil.which('iscc') or r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    run([compiler, '/DMyAppVersion='+VERSION, HERE/'installer.iss'])
    artifacts = sorted(output.glob('*.exe')) + sorted(output.glob('*.zip'))
    if not any(p.suffix == '.exe' for p in artifacts):
        raise RuntimeError('没有生成安装 EXE')
    manifest = {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in artifacts}
    (output/'SHA256SUMS.txt').write_text(''.join(d+'  '+n+'\n' for n,d in manifest.items()), encoding='utf-8')
    print(json.dumps(manifest, indent=2))


if __name__ == '__main__':
    main()
