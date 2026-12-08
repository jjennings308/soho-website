"""
The menu page's top bar and the menu names (James 2026-12-07): the nav and footer say Food & Beverage and
Wine & Spirits; the bar at the top of a menu page lists the page's categories, each a link to its section.
"""

import html
import json

from django.test import TestCase
from django.urls import reverse

from apps.menu.models import (
    Menu,
    MenuCategory,
    MenuCategoryAssignment,
    MenuItem,
    MenuItemAddon,
    MenuItemCategoryAssignment,
)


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


class AddonPopupTests(TestCase):
    """The item pop-up gets each add-on's description and the item's own add-on heading (James 2026-12-07)."""

    def setUp(self):
        menu = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        soups = place(menu, 'Soups', 'Soups', 1, with_item=False)
        self.soup = MenuItem.objects.create(
            name='Soup of the Day', slug='soup', price=6, has_addons=True, addons_heading="This week's soups"
        )
        MenuItemCategoryAssignment.objects.create(menu_item=self.soup, category=soups)
        MenuItemAddon.objects.create(menu_item=self.soup, name='Monday', description='Tomato Basil', order=1)
        MenuItemAddon.objects.create(menu_item=self.soup, name='Bread', price=2, order=2)

    def item_json(self):
        from apps.menu.templatetags.menu_tags import item_to_json

        # Escaped for the data-item attribute; the browser unescapes it before Alpine parses it.
        return json.loads(html.unescape(item_to_json(MenuItemCategoryAssignment.objects.get(menu_item=self.soup))))

    def test_json_carries_descriptions_heading_and_blank_price(self):
        data = self.item_json()
        self.assertFalse(data['contains_shellfish'])
        self.assertEqual(data['addons_heading'], "This week's soups")
        self.assertEqual(
            [(a['name'], a['description'], a['price']) for a in data['addons']],
            [('Monday', 'Tomato Basil', ''), ('Bread', '', '+2')],
        )

    def test_card_line_has_names_and_prices_only(self):
        page = self.client.get(reverse('menu:full')).content.decode()
        self.assertIn('Monday | Bread +2', page)
        self.assertIn("item.addons_heading || 'Add-ons'", page)
        self.assertIn('x-text="a.description"', page)


class ItemBadgeTests(TestCase):
    """Menu cards show the same labels as the item pop-up: Featured, Chef's Special, New, Seasonal (James 2026-12-07)."""

    def test_card_shows_every_label(self):
        menu = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        mains = place(menu, 'Mains', 'Mains', 1, with_item=False)
        steak = MenuItem.objects.create(
            name='Steak', slug='steak', price=20, is_featured=True, is_chef_special=True, is_new=True, is_seasonal=True
        )
        MenuItemCategoryAssignment.objects.create(menu_item=steak, category=mains)
        page = self.client.get(reverse('menu:full')).content.decode()
        for badge in (
            'badge-featured ml-1">Featured',
            'badge-chef ml-1">Chef',
            'badge-new ml-1">New',
            'Seasonal</span>',
        ):
            self.assertIn(badge, page)


class DietaryTagTests(TestCase):
    """Dietary ticks only, with codes on the cards and a legend (James 2026-12-07)."""

    def test_codes_in_card_order_each_once(self):
        item = MenuItem(
            name='Salad',
            dietary_type='gluten_free',
            is_gluten_free=True,
            is_vegan=True,
            is_nut_free=True,
            contains_shellfish=True,
        )
        self.assertEqual(
            item.dietary_tags,
            [
                ('VG', 'Vegan Friendly'),
                ('GF', 'Gluten Friendly'),
                ('NS', 'Nut Sensitive'),
                ('CS', 'Contains Shellfish'),
            ],
        )
        # The pop-up's dietary labels leave shellfish to the allergen section.
        self.assertEqual(item.dietary_labels, ['Vegan Friendly', 'Gluten Friendly', 'Nut Sensitive'])

    def test_old_dropdown_still_counts_until_removed(self):
        self.assertEqual(MenuItem(name='Pasta', dietary_type='vegetarian').dietary_tags, [('VE', 'Vegetarian')])
        self.assertEqual(MenuItem(name='Wrap', dietary_type='nut_free').dietary_labels, ['Nut Sensitive'])

    def test_cards_show_codes_and_pages_show_the_legend(self):
        menu = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        mains = place(menu, 'Mains', 'Mains', 1, with_item=False)
        shrimp = MenuItem.objects.create(
            name='Shrimp Tacos', slug='shrimp-tacos', price=14, is_gluten_free=True, contains_shellfish=True
        )
        MenuItemCategoryAssignment.objects.create(menu_item=shrimp, category=mains)
        page = self.client.get(reverse('menu:full')).content.decode()
        self.assertIn('<abbr class="diet-code" title="Gluten Friendly" aria-label="Gluten Friendly">GF</abbr>', page)
        self.assertIn('title="Contains Shellfish" aria-label="Contains Shellfish">CS</abbr>', page)
        self.assertIn('class="diet-legend"', page)
        for code, label in (('VE', 'Vegetarian'), ('DS', 'Dairy Sensitive'), ('CS', 'Contains Shellfish')):
            self.assertIn(f'<span class="diet-code" aria-hidden="true">{code}</span> {label}', page)
        self.assertIn('x-show="item.contains_shellfish"', page)
