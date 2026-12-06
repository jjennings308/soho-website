"""Reports from scripts and scheduled jobs to ``ADMINS`` (``ADMIN_EMAIL`` in .env; plan S7).

The rule (AGENTS.md, Email): anything a script or scheduled job needs to tell James goes to ``settings.ADMINS``, never
a per-script address setting or a crontab ``MAILTO``. Web errors reach the same people through
``apps.core.alerts.AlertEmailHandler``; jobs come through here:

* ``report(subject, body)`` for Python code;
* ``manage.py notify_admins --subject …`` (body on stdin) for shell scripts, through ``soho_notify`` in
  ``scripts/lib/soho_common.sh`` (``fail()`` calls it).

The subject is prefixed ``[SoHo job] ``. Sent from ``SERVER_EMAIL``; nothing is sent while ``ADMINS`` is empty; a
failure to send is logged as a warning and never raised, so a job never fails because of its own report. Bodies hold
counts, step names, file paths and log tails: never secrets, passwords, API keys or personal data.

Ported from ShareBucketList's ``apps.core.job_mail`` (2026-12-06).
"""

import logging

from django.conf import settings
from django.core.mail import send_mail

log = logging.getLogger(__name__)
PREFIX = '[SoHo job] '


def report(subject, body):
    """Email ``body`` to ``ADMINS``; True when it went, False when there was no one to send to or it failed."""
    recipients = [address for _name, address in (getattr(settings, 'ADMINS', []) or [])]
    if not recipients:
        return False
    subject = PREFIX + ' '.join(str(subject or 'Job report').split())[:150]
    try:
        send_mail(subject, body or '', settings.SERVER_EMAIL, recipients, fail_silently=False)
    except Exception:  # noqa: BLE001 - a report must never take its job down
        log.warning('A job report to ADMINS could not be sent', exc_info=True)
        return False
    return True
