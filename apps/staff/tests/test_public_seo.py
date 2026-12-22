"""Canonical link, share tags and /sitemap.xml from SITE_URL (production cutover plan, phase 1, step 3).

Here in staff, the top layer, because the checks reach pages of core, menu and members."""

import re
import uuid
from xml.etree import ElementTree

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.content.models import ContentBlock, ContentGroup, ContentSlot
from apps.core.models import Banner
from apps.members.models import SoHoMember
from apps.menu.models import Menu

SITE = 'https://sohopittsburgh.com'
NS = {'s': 'http://www.sitemaps.org/schemas/sitemap/0.9'}


def meta(html, attribute, name):
    found = re.findall(rf'<meta {attribute}="{re.escape(name)}" content="([^"]*)"', html)
    return found[0] if found else None


def canonical(html):
    found = re.findall(r'<link rel="canonical" href="([^"]*)"', html)
    return found[0] if found else None


@override_settings(SITE_URL=SITE)
class CanonicalAndShareTagTests(TestCase):
    def test_canonical_and_og_url_use_site_url_without_the_query(self):
        html = self.client.get(reverse('menu:full') + '?cat=beer').content.decode()
        self.assertEqual(canonical(html), f'{SITE}/menu/')
        self.assertEqual(meta(html, 'property', 'og:url'), f'{SITE}/menu/')

    def test_share_tags(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertEqual(meta(html, 'property', 'og:type'), 'website')
        self.assertTrue(meta(html, 'property', 'og:title'))
        self.assertTrue(meta(html, 'property', 'og:image').startswith(f'{SITE}/static/img/hero_banner'))
        self.assertEqual(meta(html, 'name', 'twitter:card'), 'summary_large_image')

    def test_noindex_pages_have_no_canonical(self):
        member = SoHoMember.objects.create(email='guest@example.com')
        for url in [
            reverse('social:concept_a'),
            reverse('social:concept_c'),
            reverse('members:unsubscribe', args=[member.unsubscribe_token]),
            reverse('members:confirm', args=[member.confirmation_token]),
            reverse('members:confirm', args=[uuid.uuid4()]),  # unknown token: the 404 page
        ]:
            with self.subTest(url=url):
                response = self.client.get(url)
                html = response.content.decode()
                self.assertIsNone(canonical(html))
                if response.status_code == 200 and url.startswith('/unsubscribe'):
                    self.assertIn('<meta name="robots" content="noindex, nofollow">', html)


@override_settings(SITE_URL=SITE)
class SitemapTests(TestCase):
    def setUp(self):
        Menu.objects.create(title='Happy Hour', slug='happy-hour', menu_type='promo')
        Menu.objects.create(title='Retired', slug='retired', menu_type='promo', is_active=False)

    def locations(self):
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/xml; charset=utf-8')
        root = ElementTree.fromstring(response.content)
        return [loc.text for loc in root.findall('s:url/s:loc', NS)]

    def test_every_address_is_absolute_and_loads(self):
        locations = self.locations()
        self.assertIn(f'{SITE}/', locations)
        self.assertIn(f'{SITE}/menu/happy-hour/', locations)
        self.assertNotIn(f'{SITE}/menu/retired/', locations)
        for location in locations:
            with self.subTest(location=location):
                self.assertTrue(location.startswith(f'{SITE}/'))
                self.assertEqual(self.client.get(location.removeprefix(SITE)).status_code, 200)

    def test_private_and_review_pages_are_not_listed(self):
        for location in self.locations():
            path = location.removeprefix(SITE)
            self.assertFalse(path.startswith(('/staff/', '/social/', '/subscribe/', '/unsubscribe/', '/admin/')), path)
            self.assertNotIn('healthz', path)
            self.assertNotIn('/api/', path)

    def test_listed_pages_have_their_own_canonical_and_matching_descriptions(self):
        for location in self.locations():
            path = location.removeprefix(SITE)
            with self.subTest(path=path):
                html = self.client.get(path).content.decode()
                self.assertEqual(canonical(html), location)
                self.assertEqual(meta(html, 'name', 'description'), meta(html, 'property', 'og:description'))


@override_settings(SITE_URL=SITE)
class DescriptionAndHeadingTests(TestCase):
    """Every page in the sitemap has its own meta description and exactly one <h1> (SEO audit 2026-12-22)."""

    def setUp(self):
        Menu.objects.create(title='Happy Hour', slug='happy-hour', menu_type='promo')

    def sitemap_paths(self):
        root = ElementTree.fromstring(self.client.get('/sitemap.xml').content)
        return [loc.text.removeprefix(SITE) for loc in root.findall('s:url/s:loc', NS)]

    def test_every_listed_page_has_a_description_of_a_useful_length(self):
        for path in [*self.sitemap_paths(), reverse('members:subscribe')]:
            with self.subTest(path=path):
                description = meta(self.client.get(path).content.decode(), 'name', 'description')
                self.assertTrue(70 <= len(description) <= 160, f'{len(description)} characters: {description!r}')

    def test_descriptions_are_different_on_different_pages(self):
        paths = [*self.sitemap_paths(), reverse('members:subscribe')]
        found = [meta(self.client.get(path).content.decode(), 'name', 'description') for path in paths]
        self.assertEqual(len(found), len(set(found)))

    def test_every_listed_page_has_exactly_one_h1(self):
        for path in [*self.sitemap_paths(), reverse('members:subscribe')]:
            with self.subTest(path=path):
                html = self.client.get(path).content.decode()
                self.assertEqual(len(re.findall(r'<h1[\s>]', html)), 1)

    def test_a_title_in_the_hero_banner_replaces_the_hidden_home_h1(self):
        group = ContentGroup.objects.create(slug='hero_group', label='Hero')
        slot = ContentSlot.objects.create(slug='hero_title', label='Title', group=group, component_type='title')
        ContentBlock.objects.create(slot=slot, body='Welcome to SoHo')
        Banner.objects.create(slug='hero', label='Hero', content_group=group)
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertEqual(len(re.findall(r'<h1[\s>]', html)), 1)
        self.assertIn('Welcome to SoHo', html)
        self.assertNotIn('class="sr-only">SoHo', html)
