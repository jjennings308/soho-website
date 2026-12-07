"""
The menu page's top bar and the menu names (James 2026-12-07): the nav and footer say Food & Beverage and
Wine & Spirits; the bar at the top of a menu page lists the page's categories, each a link to its section.
"""

from django.test import TestCase
from django.urls import reverse

from apps.menu.models import Menu, MenuCategory, MenuCategoryAssignment, MenuItem, MenuItemCategoryAssignment


def place(menu, name, display_name, order, with_item=True):
    category = MenuCategory.objects.create(name=name, slug=name.lower(), display_name=display_name)
    MenuCategoryAssignment.objects.create(menu=menu, category=category, display_order=order)
    if with_item:
        item = MenuItem.objects.create(name=f'{name} item', slug=f'{name.lower()}-item')
        MenuItemCategoryAssignment.objects.create(menu_item=item, category=category)
    return category


class MenuNameTests(TestCase):
    def test_nav_and_footer(self):
        html = self.client.get(reverse('menu:full')).content.decode()
        # Desktop dropdown, phone menu, footer.
        self.assertEqual(html.count('Food &amp; Beverage</a>'), 3)
        self.assertEqual(html.count('Wine &amp; Spirits</a>'), 3)


class CategoryBarTests(TestCase):
    def setUp(self):
        food = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        drinks = Menu.objects.create(title='Drinks', slug='drinks', menu_type='drinks', role='default_drinks')
        place(food, 'Salads', 'Salads', 2)
        place(food, 'Starters', 'Starters', 1)
        place(food, 'Empty', 'Nothing Here', 3, with_item=False)
        place(food, 'Hidden', '', 4)  # no public name: no heading on the page, so no link
        place(drinks, 'Wine', 'Wine', 1)
        self.url = reverse('menu:full')

    def bar(self, query=''):
        html = self.client.get(self.url + query).content.decode()
        start = html.index('class="menu-cat-bar"')
        return html[start : html.index('</nav>', start)]

    def test_full_menu_lists_food_then_drinks_in_page_order(self):
        bar = self.bar()
        self.assertIn('href="#cat-starters"', bar)
        self.assertLess(bar.index('Starters'), bar.index('Salads'))
        self.assertLess(bar.index('Salads'), bar.index('Wine'))
        self.assertNotIn('Nothing Here', bar)
        self.assertNotIn('cat-hidden', bar)

    def test_food_and_drinks_pages_list_only_their_own(self):
        self.assertNotIn('Wine', self.bar('?type=food'))
        drinks = self.bar('?type=drinks')
        self.assertIn('Wine', drinks)
        self.assertNotIn('Starters', drinks)

    def test_old_tabs_are_gone(self):
        html = self.client.get(self.url).content.decode()
        self.assertNotIn('menu-tab', html)
        self.assertNotIn('Full Menu</a>', html)

    def test_no_bar_without_categories(self):
        Menu.objects.all().delete()
        self.assertNotIn('menu-cat-bar', self.client.get(self.url).content.decode())
