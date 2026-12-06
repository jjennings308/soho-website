"""Job reports to ADMINS, notify_admins, prune_static and /healthz/ (plan S7)."""

import io
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.core import job_mail

ADMINS = [('SoHo Admin', 'james@example.com')]


@override_settings(ADMINS=ADMINS, SERVER_EMAIL='site@example.com')
class JobMailTests(SimpleTestCase):
    def setUp(self):
        mail.outbox = []

    def test_report_goes_to_admins_with_a_prefix(self):
        self.assertTrue(job_mail.report('backup   failed\n', 'last lines'))
        message = mail.outbox[0]
        self.assertEqual(message.to, ['james@example.com'])
        self.assertEqual(message.from_email, 'site@example.com')
        self.assertEqual(message.subject, '[SoHo job] backup failed')
        self.assertEqual(message.body, 'last lines')

    @override_settings(ADMINS=[])
    def test_nobody_to_tell(self):
        self.assertFalse(job_mail.report('x', 'y'))
        self.assertEqual(mail.outbox, [])

    def test_a_failed_send_never_raises(self):
        with (
            mock.patch('apps.core.job_mail.send_mail', side_effect=OSError('smtp down')),
            self.assertLogs('apps.core.job_mail', 'WARNING'),
        ):
            self.assertFalse(job_mail.report('x', 'y'))

    def test_notify_admins_reads_stdin_and_always_exits_zero(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch('sys.stdin', io.StringIO('hello from a script')):
            call_command('notify_admins', subject='test', stdout=out, stderr=err)
        self.assertEqual(mail.outbox[0].body, 'hello from a script')
        self.assertIn('Sent', out.getvalue())
        with override_settings(ADMINS=[]), mock.patch('sys.stdin', io.StringIO('x')):
            call_command('notify_admins', subject='test', stdout=out, stderr=err)  # no exception
        self.assertIn('Not sent', err.getvalue())


class PruneStaticTests(SimpleTestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        (self.root / 'dist').mkdir()
        week_old = time.time() - 8 * 86400
        files = {
            'dist/output.css': week_old,  # unhashed: always kept
            'dist/output.aaaaaaaaaaaa.css': week_old,  # current (in the manifest): kept
            'dist/output.bbbbbbbbbbbb.css': week_old,  # old and unlisted: deleted
            'dist/output.cccccccccccc.css': time.time(),  # unlisted but recent (a page may still use it): kept
            'dist/app.dddddddddddd.js': week_old,  # old and unlisted: deleted
        }
        for name, mtime in files.items():
            path = self.root / name
            path.write_text('x')
            os.utime(path, (mtime, mtime))
        manifest = {'paths': {'dist/output.css': 'dist/output.aaaaaaaaaaaa.css'}, 'version': '1.1'}
        (self.root / 'staticfiles.json').write_text(json.dumps(manifest))

    def remaining(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('*') if p.is_file())

    def test_deletes_only_old_unlisted_hashed_files(self):
        with override_settings(STATIC_ROOT=str(self.root)):
            call_command('prune_static', stdout=io.StringIO())
        self.assertEqual(
            self.remaining(),
            ['dist/output.aaaaaaaaaaaa.css', 'dist/output.cccccccccccc.css', 'dist/output.css', 'staticfiles.json'],
        )

    def test_dry_run_deletes_nothing(self):
        out = io.StringIO()
        with override_settings(STATIC_ROOT=str(self.root)):
            call_command('prune_static', '--dry-run', stdout=out)
        self.assertEqual(len(self.remaining()), 6)
        self.assertIn('Would delete 2', out.getvalue())

    def test_refuses_without_a_manifest(self):
        (self.root / 'staticfiles.json').unlink()
        with override_settings(STATIC_ROOT=str(self.root)), self.assertRaises(CommandError):
            call_command('prune_static', stdout=io.StringIO())


class HealthzTests(TestCase):
    def test_ok_when_the_database_answers(self):
        response = self.client.get(reverse('core:healthz'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')

    def test_503_when_it_does_not(self):
        with mock.patch('apps.core.views.connection.cursor', side_effect=DatabaseError('down')):
            response = self.client.get(reverse('core:healthz'))
        self.assertEqual(response.status_code, 503)
