from pathlib import Path
import subprocess
import tempfile
import unittest


class SettingsTests(unittest.TestCase):
    def test_compiled_settings_contains_visible_release_features(self):
        source = Path(__file__).parent
        ui = (source / 'CampusUI.swift').read_text()
        # Exercise the real settings view without authentication or real user data.
        main = r'''
@main enum SettingsChecks {
    static func main() {
        configureApplicationMenu()
        let dashboard = Dashboard(startHidden: true)
        dashboard.openSettings()
        guard let panel = dashboard.settingsWindow, let content = panel.contentView else { fatalError("settings missing") }
        for (id, title) in [("notice", "使用须知与免责声明"), ("star", "给作者一颗 ⭐️"), ("improve", "加入改进")] {
            guard let button = dashboard.buttons.first(where: { $0.identifier?.rawValue == id }) else { fatalError("missing " + id) }
            precondition(button.title == title && button.isEnabled && !button.isHidden)
            let frame = button.convert(button.bounds, to: content)
            precondition(content.bounds.contains(frame), "clipped " + id)
            precondition(button.target === dashboard && button.action != nil)
        }
        precondition(content.subviews.compactMap { ($0 as? NSTextField)?.stringValue }.contains("ZUT Campus 2.17 · MIT 开源"))
        dashboard.closeSettings()
        precondition(dashboard.settingsWindow == nil)
        print("Compiled settings buttons, layout, actions and MIT version label passed")
    }
}
'''
        with tempfile.TemporaryDirectory(prefix='zut-settings-') as temp:
            temp = Path(temp)
            instrumented = temp / 'Settings.swift'
            instrumented.write_text(ui.split('@main enum CampusMain {', 1)[0] + main)
            binary = temp / 'SettingsChecks'
            subprocess.run(['/usr/bin/swiftc', '-parse-as-library', str(source / 'UsageNotice.swift'),
                            str(source / 'Appearance.swift'), str(instrumented), '-o', str(binary),
                            '-framework', 'AppKit', '-framework', 'QuartzCore', '-framework', 'CryptoKit',
                            '-module-cache-path', '/tmp/zut-swift-module-cache'], check=True, capture_output=True)
            import os
            result = subprocess.run([str(binary), '--preview'], check=True, capture_output=True, text=True,
                                    env={**os.environ, 'ZUT_DATA_DIR': str(temp / 'data')})
            if not result.stdout and '_LSModifyNotification' in result.stderr:
                self.skipTest('Current macOS sandbox cannot register a native status-bar application')
            self.assertIn('passed', result.stdout, result.stderr)
            print(result.stdout.strip())


if __name__ == '__main__':
    unittest.main()
