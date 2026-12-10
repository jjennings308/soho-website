import csv
import io
from io import StringIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.members.models import Interest, Newsletter, SoHoMember
from apps.members.newsletter import audience, send_newsletter

BASE_URL = 'https://soho.example.com/'


def make_member(email, *interests, **kwargs):
    defaults = {'first_name': 'Pat', 'is_active': True, 'is_email_subscribed': True}
    member = SoHoMember.objects.create(email=email, **{**defaults, **kwargs})
    member.interests.set(interests)
    return member


def make_newsletter(*interests):
    newsletter = Newsletter.objects.create(subject='News', body='<p>Hi</p>')
    newsletter.interests.set(interests)
    return newsletter


def emails(newsletter):
    return sorted(audience(newsletter).values_list('email', flat=True))


class InterestModelTests(TestCase):
    def test_slug_is_made_from_the_name_and_numbered_on_a_clash(self):
        # Names are unique, so a clash can only come from names that slugify alike.
        self.assertEqual(Interest.objects.create(name='Game days').slug, 'game-days')
        self.assertEqual(Interest.objects.create(name='Game Days!').slug, 'game-days-2')

    def test_slug_never_changes_when_the_name_does(self):
        interest = Interest.objects.create(name='Events')
        interest.name = 'Live events'
        interest.save()
        interest.refresh_from_db()
        self.assertEqual(interest.slug, 'events')

    def test_names_are_unique(self):
        Interest.objects.create(name='Events')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Interest.objects.create(name='Events')

    def test_ordered_by_display_order_then_name(self):
        Interest.objects.create(name='Zebra', display_order=1)
        Interest.objects.create(name='Apple', display_order=2)
        Interest.objects.create(name='Mango', display_order=2)
        self.assertEqual([i.name for i in Interest.objects.all()], ['Zebra', 'Apple', 'Mango'])


class AudienceTests(TestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events')
        self.features = Interest.objects.create(name='Weekly features')
        self.games = Interest.objects.create(name='Game days')

    def test_no_interests_on_the_newsletter_means_everyone(self):
        make_member('none@example.com')
        make_member('events@example.com', self.events)
        self.assertEqual(emails(make_newsletter()), ['events@example.com', 'none@example.com'])

    def test_matching_members_and_members_who_ticked_nothing_get_it(self):
        make_member('events@example.com', self.events)
        make_member('games@example.com', self.games)
        make_member('none@example.com')
        self.assertEqual(emails(make_newsletter(self.events)), ['events@example.com', 'none@example.com'])

    def test_a_member_matching_several_interests_is_counted_once(self):
        make_member('both@example.com', self.events, self.features, self.games)
        newsletter = make_newsletter(self.events, self.features)
        self.assertEqual(emails(newsletter), ['both@example.com'])
        self.assertEqual(audience(newsletter).count(), 1)

    def test_any_of_the_newsletters_interests_is_enough(self):
        make_member('features@example.com', self.features)
        make_member('games@example.com', self.games)
        self.assertEqual(emails(make_newsletter(self.events, self.features)), ['features@example.com'])

    def test_a_hidden_interest_still_counts_for_those_who_ticked_it(self):
        make_member('events@example.com', self.events)
        make_member('games@example.com', self.games)
        newsletter = make_newsletter(self.events)
        self.events.is_active = False
        self.events.save()
        self.assertEqual(emails(newsletter), ['events@example.com'])

    def test_a_member_who_only_ticked_a_hidden_interest_is_not_treated_as_having_no_preference(self):
        make_member('hidden@example.com', self.games)
        self.games.is_active = False
        self.games.save()
        self.assertEqual(emails(make_newsletter(self.events)), [])

    def test_unconfirmed_and_unsubscribed_members_never_get_it(self):
        make_member('ok@example.com')
        make_member('unconfirmed@example.com', is_active=False)
        make_member('gone@example.com', is_email_subscribed=False)
        make_member('gone-events@example.com', self.events, is_email_subscribed=False)
        self.assertEqual(emails(make_newsletter()), ['ok@example.com'])
        self.assertEqual(emails(make_newsletter(self.events)), ['ok@example.com'])


class SendToAudienceTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user('staff', password='x', is_staff=True)
        self.events = Interest.objects.create(name='Events')
        self.games = Interest.objects.create(name='Game days')

    def test_send_reaches_exactly_the_audience(self):
        make_member('events@example.com', self.events)
        make_member('games@example.com', self.games)
        make_member('none@example.com')
        newsletter = make_newsletter(self.events)

        result = send_newsletter(newsletter, sent_by=self.staff, base_url=BASE_URL)

        self.assertEqual((result.sent, result.failed), (2, 0))
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ['events@example.com', 'none@example.com'])
        newsletter.refresh_from_db()
        self.assertEqual(newsletter.recipient_count, 2)

    def test_an_audience_with_nobody_leaves_the_newsletter_a_draft(self):
        make_member('games@example.com', self.games)
        newsletter = make_newsletter(self.events)
        result = send_newsletter(newsletter, sent_by=self.staff, base_url=BASE_URL)
        self.assertEqual((result.sent, result.failed), (0, 0))
        newsletter.refresh_from_db()
        self.assertTrue(newsletter.is_draft)

    def test_admin_action_uses_the_audience_too(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'admin@example.com', 'x'))
        make_member('events@example.com', self.events)
        make_member('games@example.com', self.games)
        newsletter = make_newsletter(self.events)
        self.client.post(
            reverse('admin:members_newsletter_changelist'),
            {'action': 'send_to_subscribers', '_selected_action': [newsletter.pk]},
        )
        self.assertEqual([m.to[0] for m in mail.outbox], ['events@example.com'])


class AdminTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', 'admin@example.com', 'x'))
        self.events = Interest.objects.create(name='Events')
        self.games = Interest.objects.create(name='Game days', is_active=False)

    def test_interest_list_counts_members(self):
        make_member('a@example.com', self.events)
        make_member('b@example.com', self.events, self.games)
        response = self.client.get(reverse('admin:members_interest_changelist'))
        counts = {row.name: row._member_count for row in response.context['cl'].result_list}
        self.assertEqual(counts, {'Events': 2, 'Game days': 1})

    def test_member_list_shows_interests_and_filters_by_one(self):
        make_member('a@example.com', self.events)
        make_member('b@example.com')
        url = reverse('admin:members_sohomember_changelist')
        response = self.client.get(url)
        self.assertContains(response, 'Events')
        self.assertContains(response, 'gets everything')
        filtered = self.client.get(url, {'interests__id__exact': self.events.pk})
        self.assertEqual([m.email for m in filtered.context['cl'].result_list], ['a@example.com'])

    def test_csv_export_has_an_interests_column(self):
        make_member('a@example.com', self.events, self.games)
        make_member('b@example.com')
        response = self.client.post(
            reverse('admin:members_sohomember_changelist'),
            {'action': 'export_active_csv', '_selected_action': list(SoHoMember.objects.values_list('pk', flat=True))},
        )
        rows = {r['email']: r['interests'] for r in csv.DictReader(io.StringIO(response.content.decode()))}
        self.assertEqual(rows, {'a@example.com': 'Events; Game days', 'b@example.com': ''})


class SeedInterestsTests(TestCase):
    def run_seed(self):
        out = StringIO()
        call_command('seed_interests', stdout=out)
        return out.getvalue()

    def test_creates_the_starter_list(self):
        self.assertIn('5 interest(s) created', self.run_seed())
        self.assertEqual(
            list(Interest.objects.values_list('name', flat=True)),
            ['Events', 'Weekly features', 'Menu updates', 'Game days', 'Special offers'],
        )

    def test_rerunning_changes_nothing_and_keeps_staff_edits(self):
        self.run_seed()
        events = Interest.objects.get(slug='events')
        events.name = 'Live events'
        events.is_active = False
        events.save()
        self.assertIn('0 interest(s) created, 5 already there', self.run_seed())
        events.refresh_from_db()
        self.assertEqual((events.name, events.is_active), ('Live events', False))
        self.assertEqual(Interest.objects.count(), 5)
