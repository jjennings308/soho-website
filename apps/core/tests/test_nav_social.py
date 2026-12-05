from django.test import TestCase
from django.urls import reverse

from apps.core.models import SiteSettings


class NavSocialIconsTests(TestCase):
    def test_header_shows_icons_for_filled_in_links_on_desktop_and_in_the_phone_menu(self):
        site = SiteSettings.load()
        site.instagram_url = 'https://www.instagram.com/sohopittsburgh/'
        site.facebook_url = ''
        site.twitter_url = ''
        site.yelp_url = ''
        site.save()
        html = self.client.get(reverse('core:privacy')).content.decode()
        nav = html[html.index('<nav class="site-nav"') : html.index('</nav>')]
        self.assertIn('site-nav__social--desktop', nav)
        self.assertIn('site-nav__social--mobile', nav)
        self.assertEqual(nav.count('aria-label="Instagram"'), 2)
        self.assertNotIn('aria-label="Facebook"', nav)

    def test_no_icon_row_when_no_links(self):
        site = SiteSettings.load()
        site.instagram_url = site.facebook_url = site.twitter_url = site.yelp_url = ''
        site.save()
        html = self.client.get(reverse('core:privacy')).content.decode()
        nav = html[html.index('<nav class="site-nav"') : html.index('</nav>')]
        self.assertNotIn('site-nav__social', nav)
