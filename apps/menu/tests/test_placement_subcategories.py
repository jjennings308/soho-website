"""One item in several subcategories of one category, once each (James 2026-12-07)."""

from decimal import Decimal

from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import RequestFactory

from apps.menu import importers as im
from apps.menu import whole_menu as wm
from apps.menu.models import (
    MenuCategoryAssignment,
    MenuItemCategoryAssignment,
    MenuSubCategory,
    placements_blocking_subcategory_delete,
)

from .test_importers import MenuFixture, make_csv


class PlacementSubcategoryTests(MenuFixture):
    """The fixture has Lager in Beer › On Tap."""

    def setUp(self):
        super().setUp()
        self.bottles = MenuSubCategory.objects.create(category=self.beer, name='Bottles', slug='beer-bottles')

    def lager_placements(self):
        return MenuItemCategoryAssignment.objects.filter(menu_item=self.lager, category=self.beer)

    def place(self, subcategory, **fields):
        return MenuItemCategoryAssignment.objects.create(
            menu_item=self.lager, category=self.beer, subcategory=subcategory, **fields
        )

    # ── Model ────────────────────────────────────────────────────────────────

    def test_an_item_can_be_in_two_subcategories_of_one_category(self):
        self.place(self.bottles, override_price=Decimal('5.00'))
        self.assertEqual(self.lager_placements().count(), 2)

    def test_the_same_subcategory_twice_is_refused(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.place(self.on_tap)

    def test_no_subcategory_counts_once_per_category(self):
        self.place(None)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.place(None)

    # ── Deleting a subcategory in Django admin ───────────────────────────────

    def test_delete_is_blocked_when_the_item_would_be_in_the_category_twice_without_one(self):
        self.place(None)
        blocking = placements_blocking_subcategory_delete(MenuSubCategory.objects.filter(pk=self.on_tap.pk))
        self.assertEqual([p.subcategory for p in blocking], [self.on_tap])

    def test_deleting_both_subcategories_together_is_blocked(self):
        self.place(self.bottles)
        blocking = placements_blocking_subcategory_delete(MenuSubCategory.objects.filter(category=self.beer))
        self.assertEqual(len(blocking), 2)

    def test_delete_is_allowed_when_nothing_clashes(self):
        self.place(self.bottles)
        self.assertEqual(placements_blocking_subcategory_delete(MenuSubCategory.objects.filter(pk=self.on_tap.pk)), [])

    def test_admin_lists_the_clash_as_protected(self):
        self.place(None)
        superuser = get_user_model().objects.create_superuser('root', password='x')
        request = RequestFactory().get('/')
        request.user = superuser
        model_admin = site._registry[MenuSubCategory]
        protected = model_admin.get_deleted_objects([self.on_tap], request)[3]
        self.assertEqual(len(protected), 1)
        self.assertIn('Lager in Beer › On Tap', protected[0])

    # ── CSV placements ───────────────────────────────────────────────────────

    def test_two_rows_in_different_subcategories_make_two_placements(self):
        im.apply(
            'placements',
            make_csv(
                {'item': 'lager', 'category': 'beer', 'subcategory': 'On Tap', 'override_price': '7'},
                {'item': 'lager', 'category': 'beer', 'subcategory': 'Bottles', 'override_price': '6'},
            ),
        )
        self.assertEqual(
            sorted((p.subcategory.name, p.override_price) for p in self.lager_placements()),
            [('Bottles', Decimal('6.00')), ('On Tap', Decimal('7.00'))],
        )

    def test_export_reimports_unchanged_with_two_subcategories(self):
        self.place(self.bottles)
        result = im.parse('placements', im.export_csv('placements'))
        self.assertTrue(result.ok, [r.errors for r in result.rows])
        self.assertEqual(result.count('new') + result.count('update'), 0)

    def test_blank_subcategory_matches_the_only_placement(self):
        im.apply('placements', make_csv({'item': 'lager', 'category': 'beer', 'note': 'Local'}))
        self.assertEqual([(p.subcategory, p.note) for p in self.lager_placements()], [(self.on_tap, 'Local')])

    def test_blank_subcategory_with_two_placements_is_an_error(self):
        self.place(self.bottles)
        result = im.parse('placements', make_csv({'item': 'lager', 'category': 'beer', 'note': 'Local'}))
        self.assertIn('more than once', result.rows[0].errors[0])

    def test_dash_matches_the_placement_without_a_subcategory(self):
        self.place(None)
        im.apply('placements', make_csv({'item': 'lager', 'category': 'beer', 'subcategory': '-', 'note': 'Plain'}))
        self.assertEqual(self.lager_placements().get(subcategory__isnull=True).note, 'Plain')
        self.assertEqual(self.lager_placements().count(), 2)

    # ── Whole menu sheet ─────────────────────────────────────────────────────

    def test_whole_menu_rows_in_two_subcategories_make_two_placements(self):
        MenuCategoryAssignment.objects.create(menu=self.food, category=self.beer, display_order=2)
        row = {'menu': 'food-menu', 'category': 'beer', 'item': 'lager'}
        wm.apply_sheet(
            make_csv(
                {**row, 'subcategory': 'On Tap', 'special_price': '7'},
                {**row, 'subcategory': 'Bottles', 'special_price': '6'},
            )
        )
        self.assertEqual(
            sorted((p.subcategory.name, p.override_price) for p in self.lager_placements()),
            [('Bottles', Decimal('6.00')), ('On Tap', Decimal('7.00'))],
        )
        new_bottle = self.lager_placements().get(subcategory=self.bottles)
        self.assertGreater(new_bottle.order, 0)

    def test_whole_menu_export_reimports_unchanged_with_two_subcategories(self):
        MenuCategoryAssignment.objects.create(menu=self.food, category=self.beer, display_order=2)
        self.place(self.bottles)
        result = wm.parse_sheet(wm.export_csv())
        self.assertTrue(result.ok, (result.errors, result.row_errors))
        self.assertEqual(result.count('new') + result.count('update'), 0)

    def test_whole_menu_blank_subcategory_joins_the_named_one(self):
        # The category on two menus, the subcategory filled in on one line only: one placement.
        drinks = self.food.__class__.objects.create(title='Drinks', slug='drinks', menu_type='drinks')
        for display_order, menu in enumerate([self.food, drinks], start=2):
            MenuCategoryAssignment.objects.create(menu=menu, category=self.beer, display_order=display_order)
        result = wm.apply_sheet(
            make_csv(
                {'menu': 'food-menu', 'category': 'beer', 'item': 'lager', 'subcategory': 'On Tap', 'note': 'Cold'},
                {'menu': 'drinks', 'category': 'beer', 'item': 'lager', 'subcategory': ''},
            )
        )
        self.assertTrue(result.ok)
        self.assertEqual([(p.subcategory, p.note) for p in self.lager_placements()], [(self.on_tap, 'Cold')])
