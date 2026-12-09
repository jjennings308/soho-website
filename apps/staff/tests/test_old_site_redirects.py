"""Redirects from the old GoDaddy site's addresses (production cutover plan, phase 1, step 7): 301s, except /dessert.

Here in staff, the top layer, because the targets are pages of core, menu and media."""

from pathlib import Path

from django.conf import settings
from django.test import TestCase

from apps.menu.models import Menu

EXPECTED = {
    '/home': '/',
    '/about-soho': '/about/',
    '/food': '/menu/?type=food',
    '/drinks-1': '/menu/?type=drinks',
    '/dessert': '/menu/sweet-street/',
    '/gallery': '/gallery/',
    '/private-events': '/',
    '/jobs': '/about/#contact',
}
# /dessert's target changes with Sweet Street, so it must not be cached as permanent (James 2026-12-08).
TEMPORARY = {'/dessert'}


class OldSiteRedirectTests(TestCase):
    def setUp(self):
        self.sweet_street = Menu.objects.create(title='Sweet Street', slug='sweet-street', menu_type='promo')

    def test_every_old_address_redirects_to_a_page_that_loads(self):
        for old, new in EXPECTED.items():
            # /gallery/ (with the slash) is the new gallery page itself; every other old path redirects either way.
            for path in (old,) if old == '/gallery' else (old, old + '/'):
                with self.subTest(path=path):
                    response = self.client.get(path)
                    self.assertEqual(response.status_code, 302 if old in TEMPORARY else 301)
                    self.assertEqual(response['Location'], new)
                    self.assertEqual(self.client.get(new.split('#')[0]).status_code, 200)

    def test_dessert_falls_back_to_the_food_menu_when_sweet_street_is_off(self):
        self.sweet_street.is_active = False
        self.sweet_street.save()
        response = self.client.get('/dessert')
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], '/menu/?type=food')

    def test_every_page_of_the_old_sitemap_is_covered(self):
        listed = Path(settings.BASE_DIR, 'docs/plans/old-site-urls.txt').read_text().splitlines()
        old_paths = {line.removeprefix('https://sohopittsburgh.com') for line in listed if line.startswith('https://')}
        self.assertEqual(old_paths, set(EXPECTED))

    def test_real_pages_still_win(self):
        self.assertEqual(self.client.get('/gallery/').status_code, 200)
