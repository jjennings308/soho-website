"""copy_dietary_type_to_ticks: the Dietary type dropdown's values move onto the ticks (James 2026-12-07)."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.menu.models import MenuItem


class CopyDietaryTypeTests(TestCase):
    def setUp(self):
        self.pasta = MenuItem.objects.create(name='Pasta', slug='pasta', dietary_type='vegetarian')
        self.salad = MenuItem.objects.create(name='Salad', slug='salad', dietary_type='vegan', is_vegan=True)
        self.burger = MenuItem.objects.create(name='Burger', slug='burger', is_nut_free=True)

    def run_command(self, *args):
        out = StringIO()
        call_command('copy_dietary_type_to_ticks', *args, stdout=out)
        return out.getvalue()

    def test_dry_run_changes_nothing(self):
        out = self.run_command()
        self.assertIn('Pasta: Vegetarian → tick is_vegetarian', out)
        self.assertIn('Dry run: 1 item(s) would change.', out)
        self.pasta.refresh_from_db()
        self.assertFalse(self.pasta.is_vegetarian)

    def test_apply_ticks_the_matching_box_once(self):
        self.assertIn('Ticked 1 item(s).', self.run_command('--apply'))
        self.pasta.refresh_from_db()
        self.burger.refresh_from_db()
        self.assertTrue(self.pasta.is_vegetarian)
        self.assertEqual(self.pasta.dietary_type, 'vegetarian')  # the dropdown is left alone
        self.assertTrue(self.burger.is_nut_free)  # never unticks
        self.assertIn('Ticked 0 item(s).', self.run_command('--apply'))
