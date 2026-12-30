"""Whether the Google key counts."""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

SERVER_DIR = Path(__file__).resolve().parents[2]


class GoogleKeyTests(SimpleTestCase):
    def key(self, cloud_mode):
        # The settings are read once, so this takes a process of its own.
        result = subprocess.run(
            [sys.executable, '-c', 'from django.conf import settings; print("KEY=" + settings.GOOGLE_MAPS_API_KEY)'],
            cwd=SERVER_DIR, capture_output=True, text=True, timeout=120, check=True,
            env={
                **os.environ, 'DJANGO_SETTINGS_MODULE': 'main.settings', 'GOOGLE_MAPS_API_KEY': 'k',
                'CLOUD_MODE': cloud_mode,
            },
        )
        return result.stdout.strip().splitlines()[-1]

    def test_a_key_left_in_the_environment_is_not_used_in_cloud_mode(self):
        self.assertEqual((self.key('false'), self.key('true')), ('KEY=k', 'KEY='))
