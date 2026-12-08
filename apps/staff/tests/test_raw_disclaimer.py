"""
Raw or undercooked items (James 2026-12-07): a Raw tick on the item, * after the name on menu cards, and the raw
food disclaimer (content slot menu_footer) at the bottom of the pop-up, edited on the staff Settings page.
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.content.models import ContentBlock, ContentSlot
from apps.content.services import set_slot_text, slot_text
from apps.menu.models import Menu, MenuCategory, MenuCategoryAssignment, MenuItem, MenuItemCategoryAssignment
from apps.staff.permissions import MANAGER_GROUP

User = get_user_model()
ADVISORY = 'Consuming raw or undercooked meats may increase your risk of foodborne illness.'


class SlotTextTests(TestCase):
    def test_round_trip_creates_slot_and_block_and_escapes(self):
        self.assertEqual(slot_text('menu_footer'), '')
        set_slot_text('menu_footer', 'Menu Footer Disclaimer', f'{ADVISORY}\n\nAsk <your> server.')
        block = ContentSlot.objects.get(slug='menu_footer').get_active_block()
        self.assertEqual(block.body, f'<p>{ADVISORY}</p><p>Ask &lt;your&gt; server.</p>')
        self.assertEqual(slot_text('menu_footer'), f'{ADVISORY}\nAsk <your> server.')

    def test_updates_the_active_block_in_place(self):
        set_slot_text('menu_footer', 'Menu Footer Disclaimer', 'First.')
        set_slot_text('menu_footer', 'Menu Footer Disclaimer', 'Second.')
        self.assertEqual(ContentBlock.objects.filter(slot__slug='menu_footer').count(), 1)
        self.assertEqual(slot_text('menu_footer'), 'Second.')


class SettingsPageTests(TestCase):
    url = reverse('staff:settings')

    def test_superuser_edits_the_disclaimer(self):
        self.client.force_login(User.objects.create_superuser('boss', password='x'))
        set_slot_text('menu_footer', 'Menu Footer Disclaimer', 'Old text.')
        self.assertContains(self.client.get(self.url), 'Old text.')
        response = self.client.post(self.url, {'phone': '', 'raw_disclaimer': ADVISORY})
        self.assertRedirects(response, self.url)
        self.assertEqual(slot_text('menu_footer'), ADVISORY)

    def test_manager_cannot_open_settings(self):
        manager = User.objects.create_user('mgr', password='x', is_staff=True)
        manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(manager)
        self.assertIn(self.client.post(self.url, {'raw_disclaimer': 'x'}).status_code, (403, 404))


class RawItemTests(TestCase):
    def setUp(self):
        menu = Menu.objects.create(title='Food', slug='food', menu_type='food', role='default_food')
        mains = MenuCategory.objects.create(name='Mains', slug='mains', display_name='Mains')
        MenuCategoryAssignment.objects.create(menu=menu, category=mains)
        self.tartare = MenuItem.objects.create(name='Tuna Tartare', slug='tuna-tartare', price=16, is_raw=True)
        self.fries = MenuItem.objects.create(name='Fries', slug='fries', price=5)
        for item in (self.tartare, self.fries):
            MenuItemCategoryAssignment.objects.create(menu_item=item, category=mains)
        set_slot_text('menu_footer', 'Menu Footer Disclaimer', ADVISORY)

    def test_card_star_and_popup_disclaimer(self):
        page = self.client.get(reverse('menu:full')).content.decode()
        self.assertIn('Tuna Tartare<span class="raw-mark"', page)
        self.assertNotIn('Fries<span class="raw-mark"', page)
        self.assertIn(f'<div class="menu-modal-raw-disclaimer" x-show="item.is_raw"><p>{ADVISORY}</p></div>', page)
        self.assertIn('"is_raw": true', page)

    def test_staff_item_page_saves_the_raw_tick(self):
        from apps.staff.tests.test_menu_item_edit import details

        manager = User.objects.create_user('mgr', password='x', is_staff=True)
        manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(manager)
        url = reverse('staff:menu_item', args=[self.fries.pk])
        self.assertContains(self.client.get(url), 'Raw or undercooked (*)')
        self.fries.price = Decimal('5')
        self.client.post(url, details(self.fries, is_raw='on'))
        self.fries.refresh_from_db()
        self.assertTrue(self.fries.is_raw)
