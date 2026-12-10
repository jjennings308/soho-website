from django.core import mail
from django.urls import reverse

from apps.members.models import Interest, Newsletter, SoHoMember

from .test_permissions import TierTestCase


def member(email, *interests, **kwargs):
    defaults = {'first_name': 'Pat', 'is_active': True, 'is_email_subscribed': True}
    created = SoHoMember.objects.create(email=email, **{**defaults, **kwargs})
    created.interests.set(interests)
    return created


class InterestPagesTests(TierTestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events', display_order=1)
        self.hidden = Interest.objects.create(name='Old news', is_active=False, display_order=2)
        self.client.force_login(self.tier1())

    def test_read_only_staff_are_refused_everywhere(self):
        self.client.force_login(self.tier2())
        urls = [
            reverse('staff:newsletter_interests'),
            reverse('staff:newsletter_interest_add'),
            reverse('staff:newsletter_interest_edit', args=[self.events.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url, {'name': 'X'}).status_code, 403)
        self.assertEqual(Interest.objects.count(), 2)

    def test_anonymous_is_sent_to_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('staff:newsletter_interests')).status_code, 302)

    def test_list_counts_reachable_people_only(self):
        member('a@example.com', self.events)
        member('b@example.com', self.events, is_email_subscribed=False)
        member('c@example.com', self.events, is_active=False)
        response = self.client.get(reverse('staff:newsletter_interests'))
        counts = {i.name: i.member_count for i in response.context['interests']}
        self.assertEqual(counts, {'Events': 1, 'Old news': 0})
        self.assertContains(response, 'Hidden')

    def test_list_query_count_does_not_grow_with_interests(self):
        url = reverse('staff:newsletter_interests')
        self.client.get(url)  # warm caches
        with self.assertNumQueries(self._queries(url)):
            self.client.get(url)
        for n in range(5):
            Interest.objects.create(name=f'Extra {n}')
        with self.assertNumQueries(self._queries(url)):
            self.client.get(url)

    def _queries(self, url):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as captured:
            self.client.get(url)
        return len(captured)

    def test_add_and_edit(self):
        response = self.client.post(
            reverse('staff:newsletter_interest_add'),
            {'name': 'Game days', 'description': 'Match day news', 'display_order': 5, 'is_active': 'on'},
        )
        self.assertRedirects(response, reverse('staff:newsletter_interests'))
        added = Interest.objects.get(name='Game days')
        self.assertEqual(added.slug, 'game-days')
        self.client.post(
            reverse('staff:newsletter_interest_edit', args=[added.pk]),
            {'name': 'Match days', 'description': '', 'display_order': 5},
        )
        added.refresh_from_db()
        self.assertEqual(added.name, 'Match days')
        self.assertFalse(added.is_active)  # unticked box hides it
        self.assertEqual(added.slug, 'game-days')  # slugs never change on rename

    def test_duplicate_name_shows_an_error(self):
        response = self.client.post(reverse('staff:newsletter_interest_add'), {'name': 'Events', 'display_order': 1})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'field-error')
        self.assertEqual(Interest.objects.filter(name='Events').count(), 1)

    def test_unknown_interest_is_404(self):
        self.assertEqual(self.client.get(reverse('staff:newsletter_interest_edit', args=[9999])).status_code, 404)


class NewsletterAudienceTests(TierTestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events')
        self.features = Interest.objects.create(name='Weekly features')
        self.hidden = Interest.objects.create(name='Old news', is_active=False)
        self.client.force_login(self.tier1())
        self.fan = member('events@example.com', self.events)
        self.other = member('features@example.com', self.features)
        self.open = member('open@example.com')

    def compose(self, *interests):
        response = self.client.post(
            reverse('staff:newsletter_compose'),
            {'subject': 'Hello', 'body': '<p>Hi</p>', 'interests': [i.pk for i in interests]},
        )
        return Newsletter.objects.get(), response

    def test_compose_shows_active_interests_only(self):
        html = self.client.get(reverse('staff:newsletter_compose')).content.decode()
        self.assertIn('Who should get this?', html)
        self.assertIn('Events', html)
        self.assertNotIn('Old news', html)

    def test_compose_saves_interests_and_detail_counts_the_audience(self):
        newsletter, response = self.compose(self.events)
        self.assertRedirects(response, reverse('staff:newsletter_detail', args=[newsletter.pk]))
        self.assertEqual(list(newsletter.interests.all()), [self.events])
        response = self.client.get(reverse('staff:newsletter_detail', args=[newsletter.pk]))
        self.assertEqual(response.context['subscriber_count'], 2)  # the Events fan and the person with no choice
        self.assertContains(response, 'interested in Events')

    def test_no_interests_means_everyone(self):
        newsletter, _ = self.compose()
        response = self.client.get(reverse('staff:newsletter_detail', args=[newsletter.pk]))
        self.assertEqual(response.context['subscriber_count'], 3)
        self.assertContains(response, '(everyone)')

    def test_hidden_interest_on_a_draft_survives_an_edit(self):
        newsletter, _ = self.compose()
        newsletter.interests.set([self.hidden])
        url = reverse('staff:newsletter_edit', args=[newsletter.pk])
        self.assertContains(self.client.get(url), 'Old news')
        self.client.post(url, {'subject': 'Hello', 'body': '<p>Hi</p>', 'interests': [self.hidden.pk]})
        self.assertEqual(list(newsletter.interests.all()), [self.hidden])

    def test_a_hidden_interest_cannot_be_newly_chosen(self):
        response = self.client.post(
            reverse('staff:newsletter_compose'),
            {'subject': 'Hello', 'body': '<p>Hi</p>', 'interests': [self.hidden.pk]},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Newsletter.objects.exists())

    def test_send_reaches_exactly_the_audience(self):
        newsletter, _ = self.compose(self.events)
        self.client.post(reverse('staff:newsletter_send', args=[newsletter.pk]))
        newsletter.refresh_from_db()
        recipients = sorted(m.to[0] for m in mail.outbox)
        self.assertEqual(recipients, ['events@example.com', 'open@example.com'])
        self.assertEqual(newsletter.recipient_count, 2)
        # The audience stays on the sent newsletter as the record of who it was for.
        response = self.client.get(reverse('staff:newsletter_detail', args=[newsletter.pk]))
        self.assertContains(response, 'interested in Events')

    def test_duplicate_copies_the_audience(self):
        newsletter, _ = self.compose(self.events, self.features)
        self.client.post(reverse('staff:newsletter_copy', args=[newsletter.pk]))
        copy = Newsletter.objects.exclude(pk=newsletter.pk).get()
        self.assertEqual(set(copy.interests.all()), {self.events, self.features})
