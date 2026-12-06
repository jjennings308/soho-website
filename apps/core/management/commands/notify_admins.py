"""Email stdin to ``ADMINS`` (``apps/core/job_mail.py``): how shell scripts report.

    echo hello | .venv/bin/python manage.py notify_admins --subject test

Always exits 0, even when the mail can't be sent (it says so on stderr): a job must not fail because of its own
report. Nothing is sent while ``ADMIN_EMAIL`` is empty.
"""

import sys

from django.core.management.base import BaseCommand

from apps.core import job_mail


class Command(BaseCommand):
    help = "Email the text on stdin to ADMINS (job reports; exits 0 even when it can't send)."

    def add_arguments(self, parser):
        parser.add_argument('--subject', required=True, help='The subject (prefixed "[SoHo job]").')

    def handle(self, *args, subject, **options):
        body = sys.stdin.read() if not sys.stdin.isatty() else ''
        if job_mail.report(subject, body):
            self.stdout.write('Sent to ADMINS.')
        else:
            self.stderr.write('Not sent: ADMIN_EMAIL is empty, or the mail failed (see the log).')
