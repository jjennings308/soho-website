from datetime import timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.members.models import Interest, SoHoMember


def make(email, days_old, **kwargs):
    member = SoHoMember.objects.create(email=email, first_name='A', **kwargs)
    SoHoMember.objects.filter(pk=member.pk).update(created_at=timezone.now() - timedelta(days=days_old))
    return member


def run(*args):
    out = StringIO()
    call_command('purge_unconfirmed_members', *args, stdout=out)
    return out.getvalue()


class PurgeUnconfirmedTests(TestCase):
    def test_dry_run_counts_and_deletes_nothing(self):
        make('old@example.com', 9)
        output = run()
        self.assertIn('Dry run: 1 unconfirmed', output)
        self.assertEqual(SoHoMember.objects.count(), 1)

    def test_apply_deletes_only_old_unconfirmed_sign_ups(self):
        make('old@example.com', 9)
        make('fresh@example.com', 2)
        make('confirmed@example.com', 30, is_active=True, confirmed_at=timezone.now())
        make('switched-off@example.com', 30, is_active=False, confirmed_at=timezone.now())  # confirmed once
        make('unsubscribed@example.com', 30, is_active=True, confirmed_at=timezone.now(), is_email_subscribed=False)
        run('--apply')
        self.assertEqual(
            set(SoHoMember.objects.values_list('email', flat=True)),
            {'fresh@example.com', 'confirmed@example.com', 'switched-off@example.com', 'unsubscribed@example.com'},
        )

    def test_days_option_moves_the_line(self):
        make('four@example.com', 4)
        run('--apply')
        self.assertEqual(SoHoMember.objects.count(), 1)
        run('--apply', '--days', '3')
        self.assertEqual(SoHoMember.objects.count(), 0)

    def test_their_interest_rows_go_with_them_and_the_interest_stays(self):
        interest = Interest.objects.create(name='Events')
        make('old@example.com', 9).interests.add(interest)
        run('--apply')
        self.assertEqual(Interest.objects.count(), 1)

    def test_output_never_names_an_address(self):
        make('private.person@example.com', 9)
        self.assertNotIn('private.person', run())
        self.assertNotIn('private.person', run('--apply'))

    @override_settings(ADMINS=[('Admin', 'admin@example.com')], SERVER_EMAIL='server@example.com')
    def test_a_failure_is_reported_to_admins_and_raised(self):
        make('old@example.com', 9)
        with mock.patch('django.db.models.query.QuerySet.delete', side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                run('--apply')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('failed', mail.outbox[0].subject)
        self.assertNotIn('old@example.com', mail.outbox[0].body)
