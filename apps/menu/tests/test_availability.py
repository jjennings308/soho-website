from datetime import datetime, time
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.test import TestCase
from django.urls import reverse

from apps.core.models import RecurrenceMixin
from apps.menu.models import (
    Menu,
    MenuCategory,
    MenuCategoryAssignment,
    MenuItem,
    MenuItemCategoryAssignment,
    available_now_q,
)

EASTERN = ZoneInfo('America/New_York')


def at(hour, minute=0, day=2):
    """Freeze the clock. 2 Nov 2026 is a Monday (weekday 0), so day=2 → Monday."""
    moment = datetime(2026, 11, day, hour, minute, tzinfo=EASTERN)
    return patch('django.utils.timezone.now', return_value=moment)


class AvailabilityRulesTests(TestCase):
    """The database filter and the Python property must always give the same answer."""

    def check(self, expected, **fields):
        item, _ = MenuItem.objects.update_or_create(
            slug='soup',
            defaults={
                'name': 'Soup',
                'is_available': True,
                'available_from': None,
                'available_until': None,
                'days_of_week': [],
                **fields,
            },
        )
        self.assertEqual(item.is_available_now, expected, 'is_available_now')
        self.assertEqual(MenuItem.objects.filter(available_now_q(), pk=item.pk).exists(), expected, 'available_now_q')

    def test_no_limits_shows_all_day(self):
        with at(3):
            self.check(True)

    def test_available_switch_wins(self):
        with at(12):
            self.check(False, is_available=False)
            self.check(False, is_available=False, available_from=time(11), available_until=time(16))

    def test_same_day_band(self):
        band = {'available_from': time(11), 'available_until': time(16)}
        for hour, minute, expected in [(10, 59, False), (11, 0, True), (15, 59, True), (16, 0, True), (16, 1, False)]:
            with self.subTest(hour=hour, minute=minute), at(hour, minute):
                self.check(expected, **band)

    def test_open_ended_bands(self):
        with at(10):
            self.check(False, available_from=time(11))
            self.check(True, available_until=time(16))
        with at(17):
            self.check(True, available_from=time(11))
            self.check(False, available_until=time(16))

    def test_overnight_band(self):
        band = {'available_from': time(22), 'available_until': time(2)}
        for hour, expected in [(21, False), (22, True), (23, True), (1, True), (3, False), (12, False)]:
            with self.subTest(hour=hour), at(hour):
                self.check(expected, **band)

    def test_days_of_week(self):
        with at(12):  # Monday
            self.check(True, days_of_week=[0, 4])
            self.check(False, days_of_week=[1, 4])
            self.check(False, days_of_week=[0], available_from=time(13))

    def test_late_evening_is_still_today_in_eastern_time(self):
        # 23:30 Monday in Pittsburgh is already Tuesday, and past the band, in UTC.
        with at(23, 30):
            self.check(True, days_of_week=[0])
            self.check(False, days_of_week=[1])
            self.check(True, available_from=time(23), available_until=time(23, 59))

    def test_recurrence_mixin_uses_local_day(self):
        class Thing(RecurrenceMixin):
            class Meta:
                abstract = True

            def __init__(self, days):
                self.days_of_week = days

        with at(23, 30):
            self.assertTrue(Thing.is_active_today(Thing([0])))
            self.assertFalse(Thing.is_active_today(Thing([1])))


class PublicPagesTests(TestCase):
    def setUp(self):
        self.lunch = MenuItem.objects.create(
            name='Lunch Wrap',
            slug='lunch-wrap',
            price=Decimal('11'),
            available_from=time(11),
            available_until=time(16),
        )
        self.steak = MenuItem.objects.create(name='Steak Frites', slug='steak-frites', price=Decimal('24'))
        self.lunch_cat = MenuCategory.objects.create(name='Lunch', slug='lunch', display_name='Lunch Specials')
        self.mains = MenuCategory.objects.create(name='Mains', slug='mains', display_name='Mains Section')
        food = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        for category in (self.lunch_cat, self.mains):
            MenuCategoryAssignment.objects.create(menu=food, category=category)
        MenuItemCategoryAssignment.objects.create(menu_item=self.lunch, category=self.lunch_cat)
        MenuItemCategoryAssignment.objects.create(menu_item=self.steak, category=self.mains)

    def test_menu_page_shows_the_item_only_during_its_band(self):
        url = reverse('menu:full')
        with at(12):
            self.assertContains(self.client.get(url), 'Lunch Wrap')
        with at(18):
            response = self.client.get(url)
            self.assertNotContains(response, 'Lunch Wrap')
            self.assertContains(response, 'Steak Frites')

    def test_section_with_nothing_to_show_disappears(self):
        with at(18):
            response = self.client.get(reverse('menu:full'))
            self.assertNotContains(response, 'Lunch Specials')
            self.assertContains(response, 'Mains Section')

    def test_homepage_promo_helpers_respect_the_band(self):
        from apps.core.views import _get_random_promo_item

        promo = Menu.objects.create(title='Promo', slug='promo', menu_type='promo')
        MenuCategoryAssignment.objects.create(menu=promo, category=self.lunch_cat)
        with at(12):
            self.assertEqual(_get_random_promo_item(promo).menu_item, self.lunch)
        with at(18):
            self.assertIsNone(_get_random_promo_item(promo))


class MenuDaysTests(TestCase):
    """2 Nov 2026 is a Monday, 6 Nov a Friday."""

    def setUp(self):
        category = MenuCategory.objects.create(name='Happy', slug='happy', display_name='Happy Drinks')
        item = MenuItem.objects.create(name='House Lager', slug='house-lager', price=Decimal('4'))
        MenuItemCategoryAssignment.objects.create(menu_item=item, category=category)
        self.menu = Menu.objects.create(
            title='Happy Hour', slug='happy-hour', menu_type='promo', homepage_slot='slot_2', days_of_week=[0, 1, 2, 3]
        )
        MenuCategoryAssignment.objects.create(menu=self.menu, category=category)

    def test_is_showing_now_needs_its_day_and_uses_eastern_time(self):
        with at(12):
            self.assertTrue(self.menu.is_showing_now)
        with at(12, day=6):
            self.assertFalse(self.menu.is_showing_now)
            self.assertTrue(self.menu.is_currently_active)  # dates alone say yes
        with at(23, 30, day=5):  # Thursday night: already Friday in UTC
            self.assertTrue(self.menu.is_showing_now)

    def test_promotions_page_and_own_page_show_a_banner_on_off_days(self):
        detail = reverse('menu:menu_detail', args=['happy-hour'])
        with at(12):
            for url in (reverse('menu:promotions'), detail):
                response = self.client.get(url)
                self.assertContains(response, 'Happy Hour')
                self.assertNotContains(response, 'Not available today')
        with at(12, day=6):
            for url in (reverse('menu:promotions'), detail):
                response = self.client.get(url)
                self.assertContains(response, 'Happy Hour')
                self.assertContains(response, 'Not available today')
                self.assertContains(response, 'Available Monday–Thursday')

    def test_own_page_still_404s_outside_its_dates(self):
        from datetime import timedelta

        from django.utils import timezone

        self.menu.active_until = timezone.now() - timedelta(days=1)
        self.menu.save()
        self.assertEqual(self.client.get(reverse('menu:menu_detail', args=['happy-hour'])).status_code, 404)

    def test_homepage_slot_shows_a_banner_on_off_days(self):
        with at(12):
            response = self.client.get(reverse('core:home'))
            self.assertEqual(response.context['promo_slot_2'], self.menu)
            self.assertNotContains(response, 'Not available today')
        with at(12, day=6):
            response = self.client.get(reverse('core:home'))
            self.assertEqual(response.context['promo_slot_2'], self.menu)
            self.assertContains(response, 'House Lager')
            self.assertContains(response, 'Not available today')
            self.assertContains(response, 'Available Monday–Thursday')

    def test_live_role_menu_ignores_its_days(self):
        self.menu.role, self.menu.menu_type = 'default_food', 'food'
        self.menu.save()
        with at(12, day=6):
            self.assertContains(self.client.get(reverse('menu:full')), 'House Lager')

    def test_blank_display_name_uses_the_title_on_public_pages(self):
        self.assertEqual(self.menu.display_name, '')
        with at(12):
            self.assertContains(self.client.get(reverse('menu:menu_detail', args=['happy-hour'])), 'Happy Hour')
            home = self.client.get(reverse('core:home'))
        self.assertContains(home, 'Happy Hour')


class DaysDisplayTests(TestCase):
    def days(self, days):
        return MenuItem(name='X', days_of_week=days)

    def test_available_days_display(self):
        for days, expected in [
            ([], ''),
            ([5], 'Saturday'),
            ([6, 5], 'Saturday and Sunday'),
            ([4, 5, 6], 'Friday–Sunday'),
            ([0, 1, 2, 3], 'Monday–Thursday'),
            ([5, 6, 0], 'Saturday–Monday'),
            ([1, 3, 5], 'Tue, Thu, Sat'),
            ([0, 1, 4, 5], 'Mon, Tue, Fri, Sat'),
            (list(range(7)), 'every day'),
        ]:
            with self.subTest(days=days):
                self.assertEqual(self.days(days).available_days_display, expected)

    def test_available_days_short(self):
        for days, expected in [
            ([], ''),
            ([5], 'Sat'),
            ([6, 5], 'Sat & Sun'),
            ([0, 1, 2, 3, 4], 'Mon–Fri'),
            ([5, 6, 0], 'Sat–Mon'),
            ([1, 3, 5], 'Tue, Thu, Sat'),
            (list(range(7)), 'every day'),
        ]:
            with self.subTest(days=days):
                self.assertEqual(self.days(days).available_days_short, expected)

    def test_is_available_today(self):
        with at(12):  # Monday
            self.assertTrue(self.days([]).is_available_today)
            self.assertTrue(self.days([0, 5]).is_available_today)
            self.assertFalse(self.days([5, 6]).is_available_today)


class OffDayItemTests(TestCase):
    """Items on an off day stay on public pages with a banner; time bands still hide them."""

    def setUp(self):
        self.pie = MenuItem.objects.create(name='Pecan Pie', slug='pecan-pie', price=Decimal('8'), days_of_week=[5, 6])
        self.cake = MenuItem.objects.create(name='Lava Cake', slug='lava-cake', price=Decimal('9'))
        desserts = MenuCategory.objects.create(name='Desserts', slug='desserts', display_name='Desserts')
        food = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        MenuCategoryAssignment.objects.create(menu=food, category=desserts)
        self.promo = Menu.objects.create(title='Sweets', slug='sweets', menu_type='promo', homepage_slot='slot_1')
        MenuCategoryAssignment.objects.create(menu=self.promo, category=desserts)
        for item in (self.pie, self.cake):
            MenuItemCategoryAssignment.objects.create(menu_item=item, category=desserts)

    def test_public_filter_ignores_days_only(self):
        with at(12):  # Monday
            public = MenuItem.objects.filter(available_now_q(check_days=False))
            self.assertIn(self.pie, public)
            self.assertNotIn(self.pie, MenuItem.objects.filter(available_now_q()))
            self.pie.available_from = time(13)
            self.pie.save()
            self.assertNotIn(self.pie, MenuItem.objects.filter(available_now_q(check_days=False)))

    def test_menu_page_off_day_shows_item_with_banner(self):
        with at(12):  # Monday
            response = self.client.get(reverse('menu:full'))
            self.assertContains(response, 'Pecan Pie')
            self.assertContains(response, 'Not available today')
            self.assertContains(response, 'Available Saturday and Sunday')
            self.assertContains(response, 'avail-off', count=1)

    def test_item_cards_use_the_bottom_pill(self):
        from django.template.loader import render_to_string

        pie = MenuItemCategoryAssignment.objects.get(menu_item=self.pie)
        cake = MenuItemCategoryAssignment.objects.get(menu_item=self.cake)
        cards = {
            'menu/partials/menu_item_card.html': {'color_key': 'primary'},
            'menu/partials/promo_item_card.html': {},
            'menu/partials/homepage_item_card.html': {'show_images': False},
        }
        with at(12):  # Monday
            for template, extra in cards.items():
                with self.subTest(template=template):
                    html = render_to_string(template, {'assignment': pie, **extra})
                    self.assertIn('avail-banner--pill avail-banner--bottom', html)
                    self.assertIn('Not today · Sat &amp; Sun', html)
                    self.assertNotIn('avail-banner--row', html)
                    html = render_to_string(template, {'assignment': cake, **extra})
                    self.assertNotIn('avail-banner', html)

    def test_menu_page_on_day_has_no_banner(self):
        with at(12, day=7):  # Saturday
            response = self.client.get(reverse('menu:full'))
            self.assertContains(response, 'Pecan Pie')
            self.assertNotContains(response, 'Not available today')

    def test_promo_pages_and_homepage_show_the_banner(self):
        with at(12):
            for url in (
                reverse('menu:promotions'),
                reverse('menu:menu_detail', args=['sweets']),
                reverse('core:home'),
            ):
                with self.subTest(url=url):
                    response = self.client.get(url)
                    self.assertContains(response, 'Pecan Pie')
                    self.assertContains(response, 'Available Saturday and Sunday')

    def test_hero_card_item_banner(self):
        from django.template.loader import render_to_string

        pie = MenuItemCategoryAssignment.objects.get(menu_item=self.pie)
        cake = MenuItemCategoryAssignment.objects.get(menu_item=self.cake)
        template = 'menu/partials/homepage_promo_card.html'
        with at(12):
            html = render_to_string(template, {'menu': self.promo, 'assignment': pie})
            self.assertIn('Available Saturday and Sunday', html)
            self.assertIn('Not today · Sat &amp; Sun', html)
            self.assertIn('avail-banner--pill', html)
            self.assertIn('avail-off', html)
            self.assertIn(' pt-9 ', html)
            for assignment in (cake, None):
                html = render_to_string(template, {'menu': self.promo, 'assignment': assignment})
                self.assertNotIn('Not available today', html)
                self.assertNotIn('avail-off', html)
                # Same top padding available or not, so the pill never changes a card's size.
                self.assertIn(' pt-9 ', html)
