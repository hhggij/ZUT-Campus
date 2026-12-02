#!/usr/bin/env python3
"""Package the supplied icon artwork as a complete macOS ICNS (no dependencies)."""
from pathlib import Path
import subprocess
import struct
import tempfile

HERE = Path(__file__).resolve().parent

def build():
    with tempfile.TemporaryDirectory(prefix='zut-icon-') as temp:
        iconset = Path(temp) / 'Campus.iconset'
        iconset.mkdir()
        for points in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                size = points * scale
                name = 'icon_%dx%d%s.png' % (points, points, '@2x' if scale == 2 else '')
                subprocess.run(['/usr/bin/sips', '-z', str(size), str(size), str(HERE/'Icon.png'),
                                '--out', str(iconset/name)], check=True, stdout=subprocess.DEVNULL)
        # Modern ICNS records contain PNG payloads; package directly to avoid iconutil's
        # IconServices dependency, which is unavailable in restricted build environments.
        records = [('icp4',16,1), ('icp5',32,1), ('icp6',32,2), ('ic07',128,1),
                   ('ic08',256,1), ('ic09',512,1), ('ic10',512,2), ('ic11',16,2),
                   ('ic12',32,2), ('ic13',128,2), ('ic14',256,2)]
        chunks = []
        for tag, points, scale in records:
            name = 'icon_%dx%d%s.png' % (points, points, '@2x' if scale == 2 else '')
            data = (iconset/name).read_bytes()
            assert data.startswith(b'\x89PNG\r\n\x1a\n')
            chunks.append(tag.encode('ascii') + struct.pack('>I',len(data)+8) + data)
        payload = b''.join(chunks)
        (HERE/'Campus.icns').write_bytes(b'icns'+struct.pack('>I',len(payload)+8)+payload)

if __name__ == '__main__':
    build()
