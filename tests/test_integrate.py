import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('integration', Path(__file__).resolve().parents[1] / 'scripts/integrate.py')
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


class Fake:
    def __init__(self):
        self.calls = []
        self.present = set()
        self.failure = False

    def installed(self, item):
        return item['name'] in self.present

    def refresh(self):
        pass

    def run(self, command, allowed=()):
        self.calls.append(command)
        if self.failure:
            raise RuntimeError('test failure')
        if 'node' in command:
            self.present.add('node')
        if 'ghostty' in command:
            self.present.add('ghostty')
        return subprocess.CompletedProcess(command, 0, stdout='')


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.repo = self.home / 'repo'
        self.repo.mkdir()
        (self.repo / 'packages.json').write_text(json.dumps({'packages': []}))
        (self.repo / 'repos.txt').write_text('')
        self.native = Fake()

    def test_preview_has_no_commands_or_writes(self):
        before = list(self.home.rglob('*'))
        with patch.object(m, 'ROOT', self.repo), contextlib.redirect_stdout(io.StringIO()):
            m.setup(self.home, 'Darwin', native=self.native)
        self.assertEqual(list(self.home.rglob('*')), before)
        self.assertEqual(self.native.calls, [])

    def test_existing_packages_are_not_reinstalled(self):
        self.native.present.add('node')
        with patch.object(m.shutil, 'which', return_value='present'):
            m.install_packages([{'name': 'node', 'brew': 'node'}], 'Darwin', self.native)
        self.assertEqual(self.native.calls, [])

    def test_mac_install_is_verified(self):
        with patch.object(m.shutil, 'which', return_value='present'):
            m.install_packages([{'name': 'ghostty', 'brew': 'ghostty', 'cask': True}], 'Darwin', self.native)
        self.assertEqual(self.native.calls, [['brew', 'install', '--cask', 'ghostty']])

    def test_unverified_install_stops(self):
        with patch.object(m.shutil, 'which', return_value='present'):
            with self.assertRaisesRegex(RuntimeError, 'readback'):
                m.install_packages([{'name': 'missing', 'brew': 'missing'}], 'Darwin', self.native)

    def test_apply_never_authenticates_or_loads_saved_personal_layer(self):
        config = {'root': str(self.home / 'projects'), 'personal': 'private/old-layer'}
        saved = self.home / '.ws-dev-env.json'
        saved.write_text(json.dumps(config))
        original = saved.read_bytes()
        with patch.object(m, 'ROOT', self.repo), patch.object(m, 'wsg_python', return_value='wsg-python'), \
             patch.object(m.shutil, 'which', return_value='present'), patch.dict(m.os.environ, {}, clear=True):
            m.setup(self.home, 'Darwin', True, native=self.native)
        self.assertEqual(saved.read_bytes(), original)
        self.assertEqual(self.native.calls[0], ['gh', 'auth', 'status'])
        self.assertFalse(any('login' in call or 'setup-git' in call for call in self.native.calls))
        self.assertIn(['wsg-python', str(self.repo / 'sync-skills.py'), '--with-wsg', '--layer', str(self.repo)], self.native.calls)

    def test_auth_failure_stops_before_installation(self):
        self.native.failure = True
        with patch.object(m, 'ROOT', self.repo), patch.dict(m.os.environ, {}, clear=True):
            with self.assertRaisesRegex(RuntimeError, 'test failure'):
                m.setup(self.home, 'Windows', True, native=self.native)
        self.assertEqual(self.native.calls, [['gh', 'auth', 'status']])

    def test_relative_repository_root_is_refused(self):
        with self.assertRaises(ValueError):
            m.setup(self.home, 'Darwin', root='relative')


if __name__ == '__main__':
    unittest.main()
