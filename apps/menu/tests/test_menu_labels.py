"""The public names for the two menus: Food & Beverage and Wine & Spirits (James 2026-12-07)."""

from django.test import TestCase
from django.urls import reverse


class MenuLabelTests(TestCase):
    def test_menu_page_tabs_nav_and_footer(self):
        html = self.client.get(reverse('menu:full')).content.decode()
        # Tab bar, desktop dropdown, phone menu, footer.
        self.assertEqual(html.count('Food &amp; Beverage</a>'), 4)
        self.assertEqual(html.count('Wine &amp; Spirits</a>'), 4)
        self.assertNotIn('>Drinks</a>', html)
        self.assertNotIn('>Food</a>', html)
