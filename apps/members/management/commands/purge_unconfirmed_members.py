"""Delete mailing-list sign-ups that were never confirmed (the privacy page promises this; scheduled daily).

A sign-up is *unconfirmed* when `confirmed_at` is empty and the member is not active: they typed an address but never
clicked the link in the confirmation email. After --days (default 7) the confirmation link is stale and the address
is no use to anyone, so the record goes. Members who confirmed at any point are never touched, even if they were
switched off or unsubscribed since.

    manage.py purge_unconfirmed_members            # dry run: counts only
    manage.py purge_unconfirmed_members --apply    # delete

Output holds counts only, never addresses (AGENTS.md: no personal data in logs or job mail). A failure while
deleting is reported to ADMINS through apps.core.job_mail and re-raised, so systemd also records the run as failed.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core.job_mail import report
from apps.members.models import SoHoMember


def unconfirmed_older_than(days, now=None):
    """Members who never confirmed and signed up more than `days` ago."""
    cutoff = (now or timezone.now()) - timedelta(days=days)
    return SoHoMember.objects.filter(is_active=False, confirmed_at__isnull=True, created_at__lt=cutoff)


class Command(BaseCommand):
    help = 'Delete sign-ups never confirmed within --days (dry run unless --apply).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=7, help='Age in days after which an unconfirmed sign-up goes.')
        parser.add_argument('--apply', action='store_true', help='Delete them. Without this, only count.')

    def handle(self, *args, days, apply, **options):
        stale = unconfirmed_older_than(days)
        count = stale.count()
        if not apply:
            self.stdout.write(f'Dry run: {count} unconfirmed sign-up(s) older than {days} days would be deleted.')
            return
        try:
            deleted, _ = stale.delete()
        except Exception as error:
            report('Purging unconfirmed sign-ups failed', f'{type(error).__name__} while deleting {count} sign-up(s).')
            raise
        self.stdout.write(f'Deleted {count} unconfirmed sign-up(s) older than {days} days ({deleted} rows in all).')
