from pathlib import Path
import subprocess
import tempfile
import unittest


class AppearanceTests(unittest.TestCase):
    def test_native_appearance_and_status_contracts(self):
        source = Path(__file__).parent
        with tempfile.TemporaryDirectory(prefix='zut-appearance-build-') as directory:
            binary = Path(directory)/'AppearanceTests'
            subprocess.run(['/usr/bin/swiftc', '-parse-as-library', str(source/'Appearance.swift'),
                            str(source/'AppearanceTests.swift'), '-framework', 'AppKit',
                            '-module-cache-path', '/tmp/zut-swift-module-cache', '-o', str(binary)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run([str(binary)], check=True, capture_output=True, text=True)
            self.assertIn('checks passed', result.stdout)
            print(result.stdout.strip())


if __name__ == '__main__':
    unittest.main()
