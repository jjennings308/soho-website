"""Umami analytics only on production, only on SITE_URL's host, never on token pages (cutover plan phase 1, step 5).

Here in staff, the top layer, because it reaches core and members pages."""

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.members.models import SoHoMember

UMAMI = 'data-website-id='
ID = 'f97138e1-30e9-4cea-a9f2-139dde925a53'


@override_settings(SITE_URL='https://sohopittsburgh.com', UMAMI_WEBSITE_ID=ID, STAGING=False)
class UmamiTests(TestCase):
    def home(self):
        return self.client.get(reverse('core:home')).content.decode()

    def test_production_renders_the_script_for_its_own_host(self):
        html = self.home()
        self.assertIn(
            '<script defer src="https://analytics.tazcomputer.com/script.js" '
            f'data-website-id="{ID}" data-domains="sohopittsburgh.com"></script>',
            html,
        )

    @override_settings(UMAMI_WEBSITE_ID='')
    def test_no_script_without_an_id(self):
        self.assertNotIn(UMAMI, self.home())

    @override_settings(STAGING=True)
    def test_no_script_on_staging_even_with_an_id(self):
        self.assertNotIn(UMAMI, self.home())

    def test_no_script_on_token_pages(self):
        member = SoHoMember.objects.create(email='guest@example.com')
        for url in [
            reverse('members:confirm', args=[member.confirmation_token]),
            reverse('members:unsubscribe', args=[member.unsubscribe_token]),
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertNotIn(UMAMI, response.content.decode())
