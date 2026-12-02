"""Write the small, fixed Finder layout for this DMG, using only the stdlib.

Format references (independent implementation):
https://metacpan.org/dist/Mac-Finder-DSStore/view/DSStoreFormat.pod
https://mac-alias.readthedocs.io/en/latest/alias_fmt.html
Chromium's generate_dsstore.py documents the portable, path-based alias strategy.
"""
from pathlib import Path
import plistlib
import struct

def u32(*values):
    return struct.pack('>' + 'I'*len(values), *values)

def alias_record(volume, relative_path):
    filename = relative_path.rsplit('/', 1)[-1]
    def pascal(value, width):
        data = value.encode('mac_roman', errors='replace')[:width-1]
        return (bytes([len(data)]) + data).ljust(width, b'\0')
    def tag(kind, data):
        return struct.pack('>hH', kind, len(data)) + data + b'\0'*(len(data) % 2)
    def unicode(value):
        data = value.encode('utf-16be')
        return struct.pack('>H', len(data)//2) + data
    header = bytearray(150)
    struct.pack_into('>4sHHH', header, 0, b'\0'*4, 0, 2, 0)
    header[10:38] = pascal(volume, 28)
    struct.pack_into('>I2sHI', header, 38, 3040351200, b'H+', 5, 0xffffffff)
    header[50:114] = pascal(filename, 64)
    struct.pack_into('>II4s4shhI', header, 114, 0xffffffff, 3040351200, b'\0'*4, b'\0'*4, -1, -1, 0)
    carbon_path = volume + ':' + relative_path.lstrip('/').replace('/', ':')
    extra = b''.join([
        tag(2, carbon_path.encode('utf-8')),
        tag(14, unicode(filename)), tag(15, unicode(volume)),
        tag(18, relative_path.encode('utf-8')),
        tag(19, ('/Volumes/' + volume).encode('utf-8')),
        struct.pack('>hH', -1, 0),
    ])
    struct.pack_into('>H', header, 4, len(header) + len(extra))
    return bytes(header) + extra

def record(filename, code, kind, value):
    name = filename.encode('utf-16be')
    prefix = u32(len(name)//2) + name + code.encode('ascii') + kind.encode('ascii')
    if kind == 'blob': return prefix + u32(len(value)) + value
    if kind == 'long': return prefix + u32(value)
    if kind == 'type': return prefix + value
    raise ValueError('Unsupported Finder record type')

def write_layout(folder, volume):
    folder = Path(folder)
    alias = alias_record(volume, '/.background/install.png')
    bounds = '{{240, 160}, {680, 452}}'
    window = dict(WindowBounds=bounds, ShowToolbar=False, ShowStatusBar=False,
                  ShowPathbar=False, ShowSidebar=False, ContainerShowSidebar=False,
                  ShowTabView=False, PreviewPaneVisibility=False, SidebarWidth=0)
    options = dict(viewOptionsVersion=1, backgroundType=2, backgroundImageAlias=alias,
                   backgroundColorRed=0.96, backgroundColorGreen=0.98, backgroundColorBlue=1.0,
                   gridOffsetX=0.0, gridOffsetY=0.0, scrollPositionX=0.0, scrollPositionY=0.0,
                   gridSpacing=100.0, arrangeBy='none', showIconPreview=True,
                   showItemInfo=False, labelOnBottom=True, textSize=13.0, iconSize=96.0)
    entries = [
        ('.', 'BKGD', 'blob', b'PctB' + u32(len(alias), 0)),
        ('.', 'bwsp', 'blob', plistlib.dumps(window, fmt=plistlib.FMT_BINARY)),
        ('.', 'icvl', 'type', b'icnv'),
        ('.', 'icvp', 'blob', plistlib.dumps(options, fmt=plistlib.FMT_BINARY)),
        ('.', 'pict', 'blob', alias),
        ('.', 'vSrn', 'long', 1),
        ('.', 'vstl', 'type', b'icnv'),
        ('ZUT Campus.app', 'Iloc', 'blob', u32(170, 210, 0xffffffff, 0xffff0000)),
        ('应用程序', 'Iloc', 'blob', u32(510, 210, 0xffffffff, 0xffff0000)),
    ]
    entries.sort(key=lambda item: (item[0].casefold(), item[1]))
    leaf = u32(0, len(entries)) + b''.join(record(*item) for item in entries)
    assert len(leaf) <= 4096
    # Block 0: allocator; block 1: B-tree master; block 2: a single 4K leaf.
    addresses = [4096 | 12, 32 | 5, 8192 | 12] + [0]*253
    allocator = u32(3, 0) + u32(*addresses) + u32(1) + b'\x04DSDB' + u32(1)
    free_lists = {power: [1 << power] for power in range(6, 12)}
    free_lists[12] = [12288]
    for power in range(14, 31): free_lists[power] = [1 << power]
    for power in range(32):
        offsets = free_lists.get(power, [])
        allocator += u32(len(offsets), *offsets)
    assert len(allocator) <= 4096
    data = bytearray(12292)
    data[:36] = u32(1) + b'Bud1' + u32(4096, 4096, 4096) + b'\0'*16
    data[36:56] = u32(2, 0, len(entries), 1, 4096)
    data[4100:4100+len(allocator)] = allocator
    data[8196:8196+len(leaf)] = leaf
    (folder/'.DS_Store').write_bytes(data)
    return entries

def read_layout(path):
    """Bounded independent record walk, used to verify the generated layout."""
    data = Path(path).read_bytes()
    assert data[:8] == b'\0\0\0\1Bud1'
    metadata, size, duplicate = struct.unpack_from('>III', data, 8)
    assert metadata == duplicate and size == 4096
    count = struct.unpack_from('>I', data, metadata + 4)[0]
    assert count == 3
    addresses = struct.unpack_from('>III', data, metadata + 12)
    master = (addresses[1] & ~31) + 4
    root, height, total, nodes, page_size = struct.unpack_from('>IIIII', data, master)
    assert height == 0 and nodes == 1 and page_size == 4096
    leaf = (addresses[root] & ~31) + 4
    pointer, num = struct.unpack_from('>II', data, leaf)
    assert pointer == 0 and num == total
    offset, result = leaf + 8, {}
    for _ in range(num):
        chars = struct.unpack_from('>I', data, offset)[0]; offset += 4
        name = data[offset:offset+chars*2].decode('utf-16be'); offset += chars*2
        code = data[offset:offset+4].decode(); kind = data[offset+4:offset+8].decode(); offset += 8
        if kind == 'blob':
            length = struct.unpack_from('>I', data, offset)[0]; offset += 4
            value = data[offset:offset+length]; offset += length
        elif kind == 'long': value = struct.unpack_from('>I', data, offset)[0]; offset += 4
        elif kind == 'type': value = data[offset:offset+4]; offset += 4
        else: raise ValueError('Invalid Finder data')
        result[(name, code)] = value
    assert offset <= leaf + page_size
    return result
