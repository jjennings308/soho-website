"""JSON-LD and SITE_URL / STAGING in templates (production cutover plan, phase 1, step 2)."""

import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import SiteSettings

JSON_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


@override_settings(SITE_URL='https://sohopittsburgh.com')
class RestaurantJsonLdTests(TestCase):
    def json_ld(self):
        html = self.client.get(reverse('core:home')).content.decode()
        found = JSON_LD.findall(html)
        self.assertEqual(len(found), 1)
        restaurant, self.website = json.loads(found[0])['@graph']
        return html, restaurant

    def test_links_are_absolute_from_site_url(self):
        html, data = self.json_ld()
        self.assertEqual(data['@type'], 'Restaurant')
        self.assertEqual(data['url'], 'https://sohopittsburgh.com/')
        self.assertEqual(data['menu'], 'https://sohopittsburgh.com/menu/')
        self.assertTrue(data['image'].startswith('https://sohopittsburgh.com/static/img/logo'))
        self.assertNotIn('wp-content', html)
        self.assertNotIn('sohopittsburgh.com/food', html)

    def test_same_as_follows_site_settings(self):
        site = SiteSettings.load()
        site.instagram_url = 'https://www.instagram.com/sohopittsburgh/'
        site.facebook_url = ''
        site.save()
        self.assertEqual(self.json_ld()[1]['sameAs'], ['https://www.instagram.com/sohopittsburgh/'])
        site.instagram_url = ''
        site.save()
        self.assertNotIn('sameAs', self.json_ld()[1])

    def test_the_website_names_its_builder_and_the_restaurant_is_left_alone(self):
        _, restaurant = self.json_ld()
        creator = self.website['creator']
        self.assertEqual(self.website['@type'], 'WebSite')
        self.assertEqual(self.website['publisher'], {'@id': restaurant['@id']})
        self.assertEqual((creator['name'], creator['@id']), ('TAZ Computer', 'https://tazcomputer.com/#business'))
        self.assertEqual(creator['parentOrganization']['name'], 'TAZ Holdings')
        self.assertNotIn('parentOrganization', restaurant)
        self.assertNotIn('creator', restaurant)

    def test_the_footer_credits_the_builder(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertIn('href="https://tazcomputer.com">TAZ Computer</a>, a TAZ Holdings company.', html)

    def test_charset_comes_before_the_json_ld(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertLess(html.index('<meta charset'), html.index('application/ld+json'))
        self.assertLess(html.index('<meta charset'), 1024)


class SiteAddressContextTests(TestCase):
    @override_settings(SITE_URL='https://soho.tazcomputer.com', STAGING=True)
    def test_templates_get_site_url_and_staging(self):
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response.context['SITE_URL'], 'https://soho.tazcomputer.com')
        self.assertIs(response.context['STAGING'], True)

    def test_staging_is_off_by_default(self):
        self.assertIs(self.client.get(reverse('core:home')).context['STAGING'], False)
