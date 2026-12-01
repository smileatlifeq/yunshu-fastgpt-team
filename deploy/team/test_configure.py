"""Check credential preservation and fail-closed new-install boundaries."""

import argparse
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock


SPEC = importlib.util.spec_from_file_location('team_configure', Path(__file__).with_name('configure.py'))
configure = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(configure)


class InstallerBoundaries(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        lock = json.loads(Path(__file__).with_name('images.lock.json').read_text())
        (self.root / 'images.lock.json').write_text(json.dumps(lock))
        self.args = argparse.Namespace(url='http://127.0.0.1:18094', port=18094,
                                      bind='0.0.0.0', project='yunshu-install-test', image='yunshu-test:local')

    def initialize(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            configure.initialize(self.args, self.root)
        return output.getvalue()

    def test_new_install_stays_private_until_activation_and_does_not_log_password(self):
        output = self.initialize()
        settings = configure.read_settings(self.root)
        state = json.loads((self.root / 'private/installation.json').read_text())
        self.assertEqual(settings['BIND_ADDRESS'], '127.0.0.1')
        self.assertEqual(state['requested_bind'], '0.0.0.0')
        self.assertEqual(settings['YUNSHU_ADMIN_TEAM_ID'], '')
        self.assertTrue(all(settings[key] not in output for key in configure.SECRET_KEYS))
        self.assertEqual(len({settings[key] for key in configure.SECRET_KEYS}), len(configure.SECRET_KEYS))

    def test_repeated_init_preserves_credentials_and_installation_state(self):
        self.initialize()
        before = {path: path.read_bytes() for path in [self.root / '.env', self.root / 'private/installation.json']}
        with self.assertRaisesRegex(ValueError, 'preserved'):
            self.initialize()
        self.assertTrue(all(path.read_bytes() == payload for path, payload in before.items()))

    def test_invalid_origin_creates_no_private_configuration(self):
        for origin in ['http://example.com:18094/', 'http://name:password@example.com:18094',
                       'http://example.com:18094/path', 'https://example.com:18094',
                       'http://example.com:18094?x=1', 'http://example.com:18094#$HOME']:
            self.args.url = origin
            with self.assertRaises(ValueError):
                self.initialize()
            self.assertFalse((self.root / '.env').exists())

    def test_new_install_refuses_existing_project_volumes(self):
        self.initialize()
        with mock.patch.object(configure.subprocess, 'check_output', return_value='existing_data\n'), \
                mock.patch.object(configure, 'compose') as launch:
            with self.assertRaisesRegex(ValueError, 'already has data'):
                configure.start(self.root)
            launch.assert_not_called()

    def test_rebinding_an_existing_team_is_rejected_before_launch(self):
        self.initialize()
        settings = configure.read_settings(self.root)
        settings['YUNSHU_ADMIN_TEAM_ID'] = 'a' * 24
        configure.save_settings(settings, self.root)
        with mock.patch.object(configure, 'compose') as launch:
            with self.assertRaisesRegex(ValueError, 'sharing scope'):
                configure.start(self.root)
            launch.assert_not_called()

    def test_project_change_is_rejected_before_launch(self):
        self.initialize()
        settings = configure.read_settings(self.root)
        settings['COMPOSE_PROJECT_NAME'] = 'someone-elses-project'
        configure.save_settings(settings, self.root)
        with mock.patch.object(configure, 'compose') as launch:
            with self.assertRaisesRegex(ValueError, 'project changed'):
                configure.start(self.root)
            launch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
