from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.members.models import Interest, Newsletter, SoHoMember
from apps.members.newsletter import send_newsletter

BASE_URL = 'https://soho.example.com/'


def make_member(email='pat@example.com', **kwargs):
    defaults = {'first_name': 'Pat', 'is_active': True, 'is_email_subscribed': True}
    return SoHoMember.objects.create(email=email, **{**defaults, **kwargs})


def preferences_url(member):
    return reverse('members:preferences', kwargs={'token': member.unsubscribe_token})


class ConfirmPageInterestTests(TestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events', description='Live music and nights out')
        self.hidden = Interest.objects.create(name='Old news', is_active=False)
        self.member = make_member(is_active=False)

    def confirm(self):
        return self.client.get(reverse('members:confirm', kwargs={'token': self.member.confirmation_token}))

    def test_shows_active_interests_only_and_posts_to_the_preferences_page(self):
        response = self.confirm()
        self.assertContains(response, 'Events')
        self.assertContains(response, 'Live music and nights out')
        self.assertNotContains(response, 'Old news')
        self.assertContains(response, f'action="{preferences_url(self.member)}"')

    def test_no_section_when_there_are_no_active_interests(self):
        Interest.objects.update(is_active=False)
        response = self.confirm()
        self.assertContains(response, "You're in")
        self.assertNotContains(response, 'interest-form')


class PreferencesPageTests(TestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events')
        self.features = Interest.objects.create(name='Weekly features')
        self.hidden = Interest.objects.create(name='Old news', is_active=False)
        self.member = make_member()
        self.url = preferences_url(self.member)

    def test_shows_current_ticks(self):
        self.member.interests.set([self.events])
        html = self.client.get(self.url).content.decode()
        self.assertRegex(html, rf'value="{self.events.pk}" checked')
        self.assertNotRegex(html, rf'value="{self.features.pk}" checked')
        self.assertNotIn('Old news', html)

    def test_save_replaces_the_ticks_and_redirects_with_a_message(self):
        self.member.interests.set([self.events])
        response = self.client.post(self.url, {'interests': [self.features.pk]}, follow=True)
        self.assertRedirects(response, self.url)
        self.assertContains(response, 'Thanks, your choices are saved.')
        self.assertEqual(list(self.member.interests.all()), [self.features])

    def test_unticking_everything_clears_the_active_choices(self):
        self.member.interests.set([self.events, self.features])
        self.client.post(self.url, {})
        self.assertEqual(self.member.interests.count(), 0)

    def test_ticks_for_hidden_interests_are_kept(self):
        self.member.interests.set([self.hidden, self.events])
        self.client.post(self.url, {})
        self.assertEqual(list(self.member.interests.all()), [self.hidden])

    def test_unknown_and_hidden_ids_are_rejected_and_nothing_changes(self):
        self.member.interests.set([self.events])
        for bad in (self.hidden.pk, 99999, 'abc'):
            response = self.client.post(self.url, {'interests': [bad]})
            self.assertContains(response, 'Please choose from the list.')
        self.assertEqual(list(self.member.interests.all()), [self.events])

    def test_bad_token_and_never_confirmed_member_are_404(self):
        self.assertEqual(
            self.client.get(
                reverse('members:preferences', kwargs={'token': self.member.confirmation_token})
            ).status_code,
            404,
        )
        pending = make_member('new@example.com', is_active=False)
        self.assertEqual(self.client.get(preferences_url(pending)).status_code, 404)
        self.assertEqual(self.client.post(preferences_url(pending), {}).status_code, 404)

    def test_unsubscribed_member_sees_a_note_and_cannot_change_anything(self):
        self.member.is_email_subscribed = False
        self.member.save()
        self.member.interests.set([self.events])
        self.assertContains(self.client.get(self.url), "You're unsubscribed")
        response = self.client.post(self.url, {'interests': [self.features.pk]})
        self.assertContains(response, "You're unsubscribed")
        self.assertEqual(list(self.member.interests.all()), [self.events])

    def test_csrf_is_enforced(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(self.url, {'interests': [self.events.pk]}).status_code, 403)
        self.assertEqual(self.member.interests.count(), 0)

    @override_settings(UMAMI_WEBSITE_ID='abc-123')
    def test_page_is_private_noindex_without_canonical_or_analytics(self):
        html = self.client.get(self.url).content.decode()
        self.assertIn('noindex, nofollow', html)
        self.assertNotIn('rel="canonical"', html)
        self.assertNotIn('abc-123', html)

    def test_no_interests_to_choose_says_so(self):
        Interest.objects.update(is_active=False)
        self.assertContains(self.client.get(self.url), 'Nothing to choose just yet')


class NewsletterFooterLinkTests(TestCase):
    def test_email_has_the_preferences_link_and_keeps_unsubscribe(self):
        member = make_member()
        newsletter = Newsletter.objects.create(subject='News', body='<p>Hi</p>')
        send_newsletter(newsletter, sent_by=None, base_url=BASE_URL)
        message = mail.outbox[0]
        prefs = f'{BASE_URL}subscribe/preferences/{member.unsubscribe_token}/'
        unsub = reverse('members:unsubscribe', kwargs={'token': member.unsubscribe_token})
        html = message.alternatives[0][0]
        self.assertIn(prefs, html)
        self.assertIn('Choose what you hear about', html)
        self.assertIn(unsub, html)
        self.assertIn(prefs, message.body)
        self.assertIn(unsub, message.body)
        self.assertIn('List-Unsubscribe', message.extra_headers)
