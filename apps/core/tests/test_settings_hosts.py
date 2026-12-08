"""SITE_URL, ALLOWED_HOSTS and CSRF origins (production cutover plan, phase 1)."""

import os
import runpy
import sys
from unittest import mock

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.settings.hosts import checked_site_url, comma_list, https_origins

HOSTS = ['sohopittsburgh.com', 'www.sohopittsburgh.com', 'soho.tazcomputer.com']


class HostHelperTests(SimpleTestCase):
    def test_comma_list_trims_and_drops_blanks(self):
        self.assertEqual(comma_list(' a.com, b.com ,,'), ['a.com', 'b.com'])

    def test_origins_are_https_and_skip_wildcards(self):
        self.assertEqual(
            https_origins(['sohopittsburgh.com', '.tazcomputer.com', '*', 'localhost']),
            ['https://sohopittsburgh.com', 'https://localhost'],
        )


class SiteUrlCheckTests(SimpleTestCase):
    def test_a_good_address_loses_its_trailing_slash(self):
        self.assertEqual(checked_site_url('https://sohopittsburgh.com/', HOSTS), 'https://sohopittsburgh.com')

    def test_a_subdomain_entry_allows_its_hosts(self):
        self.assertEqual(
            checked_site_url('https://soho.tazcomputer.com', ['.tazcomputer.com']), 'https://soho.tazcomputer.com'
        )

    def test_bad_addresses_are_refused(self):
        for site_url, message in [
            ('', 'https://'),
            ('http://sohopittsburgh.com', 'https://'),
            ('sohopittsburgh.com', 'https://'),
            ('https://sohopittsburgh.com/menu', 'no path'),
            ('https://example.com', 'not in ALLOWED_HOSTS'),
        ]:
            with self.subTest(site_url=site_url), self.assertRaisesMessage(ImproperlyConfigured, message):
                checked_site_url(site_url, HOSTS)


class ProdSettingsTests(SimpleTestCase):
    def prod_settings(self, **env):
        env = {
            'SECRET_KEY': 'x' * 60,
            'ALLOWED_HOSTS': ','.join(HOSTS),
            'DB_PASSWORD': 'x',
            'EMAIL_HOST': 'localhost',
            'EMAIL_HOST_USER': 'site@example.com',
            'EMAIL_HOST_PASSWORD': 'x',
            **env,
        }
        with mock.patch.dict(os.environ, env):
            sys.modules.pop('config.settings.base', None)  # re-read SITE_URL
            try:
                return runpy.run_module('config.settings.prod')
            finally:
                sys.modules.pop('config.settings.base', None)

    def test_site_url_and_trusted_origins_come_from_env(self):
        prod = self.prod_settings(SITE_URL='https://sohopittsburgh.com/')
        self.assertEqual(prod['SITE_URL'], 'https://sohopittsburgh.com')
        self.assertEqual(prod['ALLOWED_HOSTS'], HOSTS)
        self.assertEqual(prod['CSRF_TRUSTED_ORIGINS'], [f'https://{host}' for host in HOSTS])

    def test_trusted_origins_can_be_set_in_env(self):
        prod = self.prod_settings(
            SITE_URL='https://sohopittsburgh.com', CSRF_TRUSTED_ORIGINS='https://sohopittsburgh.com'
        )
        self.assertEqual(prod['CSRF_TRUSTED_ORIGINS'], ['https://sohopittsburgh.com'])

    def test_production_refuses_to_start_without_site_url(self):
        with self.assertRaisesMessage(ImproperlyConfigured, 'SITE_URL must be an https:// address'):
            self.prod_settings(SITE_URL='')
