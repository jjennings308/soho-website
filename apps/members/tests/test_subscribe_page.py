from django.core import mail
from django.test import TestCase
from django.urls import reverse

from apps.members.models import Interest, SignupSource, SoHoMember


class SubscribePageTests(TestCase):
    def setUp(self):
        self.url = reverse('members:subscribe')

    def test_page_shows_form_and_standard_text(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Join our email list')
        self.assertContains(response, 'name="src" value="subscribe-page"')

    def test_footer_signup_is_not_repeated_on_the_page(self):
        self.assertEqual(self.client.get(self.url).content.decode().count('name="first_name"'), 1)

    def test_known_source_is_used_and_can_override_text(self):
        SignupSource.objects.create(
            slug='tables', label='Tables', page_heading='Stay in touch', page_intro='Scan, sign up.'
        )
        response = self.client.get(self.url, {'src': 'tables'})
        self.assertContains(response, 'Stay in touch')
        self.assertContains(response, 'Scan, sign up.')
        self.assertContains(response, 'name="src" value="tables"')

    def test_unknown_inactive_or_junk_source_falls_back(self):
        SignupSource.objects.create(slug='old', label='Old', is_active=False, page_heading='Old heading')
        for src in ('nope', 'old', '"><script>', ''):
            response = self.client.get(self.url, {'src': src})
            self.assertContains(response, 'name="src" value="subscribe-page"')
            self.assertNotContains(response, 'Old heading')

    def test_page_has_no_popups_and_shows_only_active_interests(self):
        Interest.objects.create(name='Events')
        Interest.objects.create(name='Hidden one', is_active=False)
        response = self.client.get(self.url)
        self.assertContains(response, 'Events')
        self.assertNotContains(response, 'Hidden one')
        self.assertNotContains(response, 'id="site-popups"')


class SubscribePostSourceTests(TestCase):
    def setUp(self):
        self.url = reverse('members:subscribe')
        self.events = Interest.objects.create(name='Events')
        self.specials = Interest.objects.create(name='Specials')
        SignupSource.objects.create(slug='tables', label='Tables')

    def post(self, email='a@example.com', **extra):
        return self.client.post(self.url, {'email': email, 'first_name': 'Pat', **extra})

    def test_source_is_recorded_on_create(self):
        self.post(src='tables')
        self.assertEqual(SoHoMember.objects.get(email='a@example.com').source.slug, 'tables')

    def test_unknown_source_records_none(self):
        self.post(src='nope')
        self.assertIsNone(SoHoMember.objects.get(email='a@example.com').source)

    def test_source_is_never_overwritten(self):
        self.post(src='tables')
        self.client.cookies.clear()
        self.post(src='footer')
        self.assertEqual(SoHoMember.objects.get(email='a@example.com').source.slug, 'tables')

    def test_interests_saved_on_create_and_on_unconfirmed_retry(self):
        self.post(interests=[self.events.pk], interests_shown='1')
        member = SoHoMember.objects.get(email='a@example.com')
        self.assertEqual(set(member.interests.all()), {self.events})
        self.post(interests=[self.specials.pk], interests_shown='1')
        self.assertEqual(set(member.interests.all()), {self.specials})

    def test_confirmed_members_choices_are_not_rewritten(self):
        member = SoHoMember.objects.create(email='a@example.com', first_name='Pat', is_active=True)
        member.interests.set([self.events])
        self.post(interests=[self.specials.pk], interests_shown='1')
        self.assertEqual(set(member.interests.all()), {self.events})

    def test_forms_without_the_boxes_leave_interests_alone(self):
        self.post()  # footer or popup form: no interests_shown
        self.assertEqual(SoHoMember.objects.get(email='a@example.com').interests.count(), 0)

    def test_inactive_interest_ids_are_ignored(self):
        hidden = Interest.objects.create(name='Hidden', is_active=False)
        self.post(interests=[hidden.pk, 'x'], interests_shown='1')
        self.assertEqual(SoHoMember.objects.get(email='a@example.com').interests.count(), 0)

    def test_error_rerender_keeps_boxes_and_ticks(self):
        response = self.client.post(
            self.url,
            {
                'email': 'bad',
                'first_name': 'Pat',
                'interests': [self.events.pk],
                'interests_shown': '1',
                'src': 'tables',
            },
        )
        self.assertContains(response, 'valid email')
        self.assertContains(response, f'value="{self.events.pk}" checked')
        self.assertContains(response, 'name="src" value="tables"')

    def test_confirmation_email_still_sent(self):
        self.post(src='tables')
        self.assertEqual(len(mail.outbox), 1)


class ConsentAndPrivacyTests(TestCase):
    def test_every_signup_form_links_the_privacy_policy(self):
        for url in (reverse('members:subscribe'), reverse('core:home')):
            html = self.client.get(url).content.decode()
            self.assertIn('class="subscribe-consent"', html, url)
            self.assertIn(reverse('core:privacy'), html)

    def test_there_is_no_cookie_bar_and_the_policy_says_why(self):
        home = self.client.get(reverse('core:home')).content.decode()
        self.assertNotIn('cookieDismissed', home)
        privacy = self.client.get(reverse('core:privacy')).content.decode()
        self.assertIn('local storage', privacy)
        self.assertNotIn('session cookies', privacy)
