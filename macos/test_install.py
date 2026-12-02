import importlib.util
from pathlib import Path
import plistlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import contextlib
import io

spec = importlib.util.spec_from_file_location('campus_install', Path(__file__).with_name('install.py'))
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def test_drag_app_setup_does_not_create_a_desktop_launcher(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home/'Library/Application Support/ZUTAutoLogin'
            auth_agent = home/'Library/LaunchAgents/com.zut.camnet.plist'
            ui_agent = home/'Library/LaunchAgents/com.zut.campus.ui.plist'
            with patch.object(installer, 'HOME', home), patch.object(installer, 'ROOT', root), \
                 patch.object(installer, 'AGENT', auth_agent), patch.object(installer, 'UI_AGENT', ui_agent), \
                 patch.object(installer, 'command', return_value=SimpleNamespace(stdout='')), \
                 contextlib.redirect_stdout(io.StringIO()):
                installer.install(create_desktop=False)
            self.assertFalse((home/'Desktop').exists())
            self.assertTrue((root/'CampusUI').exists())
            self.assertTrue(auth_agent.exists())
            self.assertTrue(ui_agent.exists())
            self.assertEqual((root/'app-version').read_text(), '2.17')

    def test_resident_ui_starts_at_login_and_quit_is_not_restarted(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            root = home/'Library/Application Support/ZUTAutoLogin'
            root.mkdir(parents=True)
            preferences = b'{"profile":2,"configured":[true,true],"enabled":false}'
            (root/'preferences-v2.json').write_bytes(preferences)
            appearance = b'{"choice":"rose","custom":{"red":0.8,"green":0.2,"blue":0.5}}'
            (root/'appearance.json').write_bytes(appearance)
            consent = b'{"receiptSHA256":"existing-consent-receipt"}'
            (root/'consent.json').write_bytes(consent)
            (root/'consent-history').mkdir()
            (root/'consent-history/old.json').write_bytes(consent)
            auth_agent = home/'Library/LaunchAgents/com.zut.camnet.plist'
            ui_agent = home/'Library/LaunchAgents/com.zut.campus.ui.plist'
            with patch.object(installer, 'HOME', home), patch.object(installer, 'ROOT', root), \
                 patch.object(installer, 'AGENT', auth_agent), patch.object(installer, 'UI_AGENT', ui_agent), \
                 patch.object(installer, 'command', return_value=SimpleNamespace(stdout='')) as run:
                with contextlib.redirect_stdout(io.StringIO()):
                    installer.install()
            ui = plistlib.loads(ui_agent.read_bytes())
            self.assertEqual(ui['ProgramArguments'], [str(root/'CampusUI'), 'tray'])
            self.assertTrue(ui['RunAtLoad'])
            self.assertEqual(ui['KeepAlive'], {'SuccessfulExit': False})
            self.assertEqual((root/'preferences-v2.json').read_bytes(), preferences)
            self.assertEqual((root/'appearance.json').read_bytes(), appearance)
            self.assertEqual((root/'consent.json').read_bytes(), consent)
            self.assertEqual((root/'consent-history/old.json').read_bytes(), consent)
            auth = plistlib.loads(auth_agent.read_bytes())
            self.assertEqual(auth['ProgramArguments'][-1], 'watch')
            launches = [call.args[0] for call in run.call_args_list if 'bootstrap' in call.args[0]]
            self.assertEqual(len(launches), 2)
            self.assertIn(str(ui_agent), launches[1])
            commands = [call.args[0] for call in run.call_args_list]
            stop = next(cmd for cmd in commands if cmd[0] == '/usr/bin/pkill')
            import re
            self.assertEqual(stop, ['/usr/bin/pkill', '-TERM', '-f', '^' + re.escape(str(root/'CampusUI')) + r'( |$)'])
            self.assertLess(commands.index(stop), commands.index(launches[1]))


if __name__ == '__main__':
    unittest.main()
