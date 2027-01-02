"""Which Domain attribute the session and CSRF cookies get."""

import os
from unittest import mock
from django.test import SimpleTestCase


class CookieDomainSettingsTests(SimpleTestCase):
    def domain(self, frontend_url, **env):
        from main import settings as app_settings

        with mock.patch.dict(os.environ, env, clear=False):
            if 'COOKIE_DOMAIN' not in env:
                os.environ.pop('COOKIE_DOMAIN', None)
            return app_settings._cookie_domain(frontend_url)

    def test_default_is_the_parent_domain(self):
        self.assertEqual(self.domain('https://adventures.example.com'), '.example.com')

    def test_default_is_host_only_for_ips_and_single_labels(self):
        self.assertIsNone(self.domain('http://192.168.1.10:8015'))
        self.assertIsNone(self.domain('http://localhost:8015'))

    def test_empty_value_keeps_the_default(self):
        self.assertEqual(self.domain('https://adventures.example.com', COOKIE_DOMAIN='  '), '.example.com')

    def test_host_gives_host_only_cookies(self):
        self.assertIsNone(self.domain('https://adventures.example.com', COOKIE_DOMAIN='host'))
        self.assertIsNone(self.domain('https://myhost.my-tailnet.ts.net', COOKIE_DOMAIN='HOST'))

    def test_explicit_domain_is_used_as_given(self):
        self.assertEqual(self.domain('https://app.home.lan', COOKIE_DOMAIN='.home.lan'), '.home.lan')
