"""Staging: redirected mail, noindex header, banner, settings (production cutover plan, phase 1, step 6)."""

import os
import runpy
import sys
from unittest import mock

from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMessage, send_mail
from django.core.mail.backends.locmem import EmailBackend as LocmemBackend
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.core.mail_backends import RedirectMixin


class RedirectLocmemBackend(RedirectMixin, LocmemBackend):
    """The staging redirect on top of the in-memory test backend."""


@override_settings(
    EMAIL_BACKEND='apps.core.tests.test_staging.RedirectLocmemBackend', STAGING_EMAIL_REDIRECT_TO='james@example.com'
)
class RedirectBackendTests(SimpleTestCase):
    def test_every_recipient_goes_to_the_redirect_address(self):
        EmailMessage(
            'Your booking',
            'Hi',
            'site@example.com',
            ['guest@example.com'],
            cc=['mgr@example.com'],
            bcc=['x@example.com'],
        ).send()
        sent = mail.outbox[0]
        self.assertEqual((sent.to, sent.cc, sent.bcc), (['james@example.com'], [], []))
        self.assertEqual(sent.subject, '[STAGING] Your booking')
        self.assertEqual(sent.extra_headers['X-Original-To'], 'guest@example.com, mgr@example.com, x@example.com')
        self.assertEqual(sent.recipients(), ['james@example.com'])

    def test_the_prefix_is_added_once(self):
        send_mail('[STAGING] Already marked', 'Hi', None, ['guest@example.com'])
        self.assertEqual(mail.outbox[0].subject, '[STAGING] Already marked')


class StagingPageTests(TestCase):
    def test_banner_only_on_staging(self):
        self.assertNotContains(self.client.get(reverse('core:home')), 'staging-banner')
        with self.settings(STAGING=True):
            self.assertContains(self.client.get(reverse('core:home')), 'Staging — changes here are not live')

    def test_noindex_header_from_the_middleware(self):
        self.assertNotIn('X-Robots-Tag', self.client.get(reverse('core:home')))
        with self.modify_settings(MIDDLEWARE={'append': 'apps.core.middleware.NoIndexMiddleware'}):
            # A new client: the first one has already loaded its middleware.
            self.assertEqual(Client().get(reverse('core:home'))['X-Robots-Tag'], 'noindex, nofollow')


class StagingSettingsTests(SimpleTestCase):
    def staging_settings(self, **env):
        env = {
            'SECRET_KEY': 'x' * 60,
            'ALLOWED_HOSTS': 'soho.tazcomputer.com',
            'SITE_URL': 'https://soho.tazcomputer.com',
            'DB_PASSWORD': 'x',
            'EMAIL_HOST': 'mail.smtp2go.com',
            'EMAIL_HOST_USER': 'staging@sohopittsburgh.com',
            'EMAIL_HOST_PASSWORD': 'x',
            'UMAMI_WEBSITE_ID': 'should-not-matter',
            **env,
        }
        with mock.patch.dict(os.environ, env):
            for name in ('config.settings.base', 'config.settings.prod'):
                sys.modules.pop(name, None)
            try:
                return runpy.run_module('config.settings.staging')
            finally:
                for name in ('config.settings.base', 'config.settings.prod'):
                    sys.modules.pop(name, None)

    def test_staging_settings(self):
        staging = self.staging_settings(STAGING_EMAIL_REDIRECT_TO='james@example.com')
        self.assertIs(staging['STAGING'], True)
        self.assertEqual(staging['EMAIL_BACKEND'], 'apps.core.mail_backends.RedirectSMTPBackend')
        self.assertEqual(staging['STAGING_EMAIL_REDIRECT_TO'], 'james@example.com')
        self.assertEqual(staging['SITE_URL'], 'https://soho.tazcomputer.com')
        self.assertEqual(staging['MIDDLEWARE'][-1], 'apps.core.middleware.NoIndexMiddleware')
        self.assertEqual(staging['SECURE_HSTS_SECONDS'], 3600)
        self.assertFalse(staging['SECURE_HSTS_PRELOAD'])
        self.assertIn('LocMemCache', staging['CACHES']['alerts']['BACKEND'])

    def test_staging_refuses_to_start_without_a_redirect_address(self):
        with self.assertRaisesMessage(ImproperlyConfigured, 'STAGING_EMAIL_REDIRECT_TO'):
            self.staging_settings(STAGING_EMAIL_REDIRECT_TO='')
