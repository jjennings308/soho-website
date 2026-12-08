"""Error emails (plan S7): wired in prod, nothing private in them, one per error an hour."""

import logging
import os
import runpy
import sys
from unittest import mock

from django.core import mail
from django.core.cache import caches
from django.test import RequestFactory, SimpleTestCase, override_settings

from apps.core import alerts
from apps.core.alerts import AlertEmailHandler

ALERT_CACHES = {
    'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'alerts-test-default'},
    'alerts': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'alerts-test'},
}
ADMINS = [('SoHo Admin', 'james@example.com')]


class ProdSettingsTests(SimpleTestCase):
    def prod_settings(self):
        env = {
            'SECRET_KEY': 'x' * 60,
            'ALLOWED_HOSTS': 'example.com',
            'SITE_URL': 'https://example.com',
            'DB_PASSWORD': 'x',
            'EMAIL_HOST': 'localhost',
            'EMAIL_HOST_USER': 'site@example.com',
            'EMAIL_HOST_PASSWORD': 'x',
            'ADMIN_EMAIL': 'james@example.com',
        }
        with mock.patch.dict(os.environ, env):
            sys.modules.pop('config.settings.base', None)  # re-read ADMIN_EMAIL
            try:
                return runpy.run_module('config.settings.prod')
            finally:
                sys.modules.pop('config.settings.base', None)

    def test_errors_go_to_the_alert_handler_from_an_allowed_sender(self):
        prod = self.prod_settings()
        logging_config = prod['LOGGING']
        self.assertEqual(logging_config['handlers']['mail_admins']['class'], 'apps.core.alerts.AlertEmailHandler')
        self.assertIn('mail_admins', logging_config['loggers']['django']['handlers'])
        self.assertEqual(prod['ADMINS'], ADMINS)
        self.assertIn('FileBasedCache', prod['CACHES']['alerts']['BACKEND'])
        # Not Django's root@localhost: the SMTP provider only lets the site send as its own address.
        self.assertEqual(prod['SERVER_EMAIL'], 'site@example.com')
        self.assertEqual(prod['SERVER_EMAIL'], prod['DEFAULT_FROM_EMAIL'])


@override_settings(ADMINS=ADMINS, CACHES=ALERT_CACHES, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class AlertEmailTests(SimpleTestCase):
    def setUp(self):
        caches['alerts'].clear()
        mail.outbox = []
        self.logger = logging.getLogger('test.alerts')
        self.logger.propagate = False
        self.handler = AlertEmailHandler(level=logging.ERROR)
        self.logger.addHandler(self.handler)
        self.addCleanup(self.logger.removeHandler, self.handler)

    def request(self):
        request = RequestFactory().post(
            '/event-inquiry/?token=SECRET-QUERY', {'phone': '412-555-0199', 'email': 'guest@example.com'}
        )
        request.user = mock.Mock(is_authenticated=True, pk=42)
        return request

    def fail(self, request=None, kind=ValueError):
        guest_phone = '412-555-0199'  # a local variable that must not be mailed  # noqa: F841
        try:
            raise kind('boom')
        except kind:
            self.logger.error(
                'Internal Server Error: /event-inquiry/', exc_info=True, extra={'request': request or self.request()}
            )

    def test_email_has_path_and_user_but_nothing_private(self):
        self.fail()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['james@example.com'])
        self.assertIn('ValueError at', message.subject)
        self.assertIn('test_alerts.py', message.subject)
        self.assertIn('Path:    /event-inquiry/', message.body)
        self.assertIn('User id: 42', message.body)
        self.assertIn("raise kind('boom')", message.body)
        for secret in ('412-555-0199', 'guest@example.com', 'SECRET-QUERY', 'guest_phone'):
            self.assertNotIn(secret, message.body)
        self.assertEqual(message.alternatives, [])

    def test_one_email_per_error_per_hour_then_a_count(self):
        for _ in range(4):
            self.fail()
        self.assertEqual(len(mail.outbox), 1)
        self.fail(kind=KeyError)  # a different error mails at once
        self.assertEqual(len(mail.outbox), 2)
        # The hour passes: the guard key expires, and the next email reports the repeats.
        with mock.patch('apps.core.alerts.should_send', wraps=alerts.should_send) as spy:
            self.fail()
        caches['alerts'].delete(spy.call_args.args[0])
        self.fail()
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn('Repeats: +4 more', mail.outbox[-1].body)

    @override_settings(ADMINS=[])
    def test_no_admins_no_email(self):
        self.fail()
        self.assertEqual(mail.outbox, [])

    def test_mail_failure_never_raises(self):
        with (
            mock.patch('apps.core.alerts.mail_admins', side_effect=OSError('smtp down')),
            mock.patch.object(self.handler, 'handleError') as handled,
        ):
            self.fail()
        handled.assert_called_once()
