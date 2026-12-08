"""
Staging mail (production cutover plan, phase 1; a Deviation in AGENTS.project.md, James 2026-12-08): real sending
through staging's own SMTP2GO user, but every message goes to settings.STAGING_EMAIL_REDIRECT_TO only, so no customer
or the restaurant is ever emailed from staging.
"""

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as SMTPEmailBackend

SUBJECT_PREFIX = '[STAGING] '


class RedirectMixin:
    """Replaces every To / Cc / Bcc with STAGING_EMAIL_REDIRECT_TO, keeps the real ones in X-Original-To, and marks
    the subject. Mixed into a real backend (SMTP on staging, locmem in the tests)."""

    def send_messages(self, email_messages):
        for message in email_messages:
            original = [*message.to, *message.cc, *message.bcc]
            message.extra_headers = {**message.extra_headers, 'X-Original-To': ', '.join(original)}
            message.to, message.cc, message.bcc = [settings.STAGING_EMAIL_REDIRECT_TO], [], []
            if not message.subject.startswith(SUBJECT_PREFIX):
                message.subject = SUBJECT_PREFIX + message.subject
        return super().send_messages(email_messages)


class RedirectSMTPBackend(RedirectMixin, SMTPEmailBackend):
    pass
