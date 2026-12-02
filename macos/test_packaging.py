import importlib.util
from pathlib import Path
import plistlib
import struct
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('dmg_layout', Path(__file__).parent/'packaging/dmg_layout.py')
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


class PackagingTests(unittest.TestCase):
    def test_window_and_icons_fit_the_background(self):
        with tempfile.TemporaryDirectory() as directory:
            layout.write_layout(directory, 'ZUT Campus 2.16')
            records = layout.read_layout(Path(directory)/'.DS_Store')
        options = plistlib.loads(records[('.', 'icvp')])
        window = plistlib.loads(records[('.', 'bwsp')])
        self.assertFalse(window['ShowToolbar'])
        self.assertFalse(window['ShowSidebar'])
        self.assertEqual(options['backgroundType'], 2)
        self.assertEqual(options['arrangeBy'], 'none')
        centers = [struct.unpack('>IIII', records[(name, 'Iloc')])[:2]
                   for name in ('ZUT Campus.app', '应用程序')]
        self.assertEqual(centers, [(170, 210), (510, 210)])
        for x, y in centers:
            self.assertTrue(48 < x < 680-48 and 48 < y < 430-70)

    def test_alias_contains_portable_paths_and_consistent_lengths(self):
        alias = layout.alias_record('ZUT Campus 2.16', '/.background/install.png')
        self.assertEqual(struct.unpack_from('>HH', alias, 4), (len(alias), 2))
        cursor, tags = 150, {}
        while cursor < len(alias):
            kind, size = struct.unpack_from('>hH', alias, cursor)
            cursor += 4
            tags[kind] = alias[cursor:cursor+size]
            cursor += size + size % 2
            if kind == -1: break
        self.assertEqual(cursor, len(alias))
        self.assertEqual(tags[18], b'/.background/install.png')
        self.assertEqual(tags[19], b'/Volumes/ZUT Campus 2.16')
        self.assertEqual(tags[-1], b'')

    def test_allocator_allocations_do_not_overlap(self):
        with tempfile.TemporaryDirectory() as directory:
            layout.write_layout(directory, 'ZUT Campus 2.16')
            data = (Path(directory)/'.DS_Store').read_bytes()
        root = struct.unpack_from('>I', data, 8)[0]
        addresses = struct.unpack_from('>III', data, root+12)
        spans = sorted((address & ~31, (address & ~31)+(1 << (address & 31)))
                       for address in addresses)
        for first, second in zip(spans, spans[1:]):
            self.assertLessEqual(first[1], second[0])
        self.assertGreaterEqual(len(data), spans[-1][1]+4)


if __name__ == '__main__':
    unittest.main()
