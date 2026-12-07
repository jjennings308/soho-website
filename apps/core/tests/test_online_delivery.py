from django.test import TestCase
from django.urls import reverse

from apps.core.models import SiteSettings


class OnlineDeliveryPageTests(TestCase):
    url = reverse('core:online_delivery')

    def test_only_configured_services_shown(self):
        site = SiteSettings.load()
        site.doordash_url = 'https://doordash.example/soho'
        site.save()
        response = self.client.get(self.url)
        self.assertContains(response, 'Enjoy Your Favorite Items at Home')
        self.assertContains(response, 'href="https://doordash.example/soho"')
        self.assertNotContains(response, 'delivery-card--grubhub"')
        self.assertNotContains(response, 'delivery-card--ubereats"')


class NavDeliveryIconsTests(TestCase):
    """The nav's Online Delivery button and phone link carry the logos of the services that have a link (2026-12-07)."""

    def test_logos_only_for_services_with_a_link(self):
        site = SiteSettings.load()
        site.doordash_url = 'https://doordash.example/soho'
        site.ubereats_url = 'https://ubereats.example/soho'
        site.grubhub_url = ''
        site.save()
        html = self.client.get(reverse('core:about')).content.decode()
        self.assertEqual(html.count('class="delivery-icons"'), 2)  # desktop button and phone menu
        self.assertEqual(html.count('img/doordash_logo'), 2)
        self.assertEqual(html.count('img/ubereats_logo'), 2)
        self.assertNotIn('img/grubhub_logo', html)

    def test_no_logos_without_links(self):
        site = SiteSettings.load()
        site.doordash_url = site.grubhub_url = site.ubereats_url = ''
        site.save()
        html = self.client.get(reverse('core:about')).content.decode()
        self.assertNotIn('delivery-icons', html)
        self.assertIn('Online Delivery', html)
