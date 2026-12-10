import shutil
import tempfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Banner, BannerImage, PanelSide, SitePopup, SiteSettings
from apps.media.models import MediaItem
from apps.menu.models import MenuCategory, MenuItem, MenuItemImage
from apps.staff.media_stats import media_library_stats
from apps.staff.permissions import MANAGER_GROUP
from apps.staff.views import _with_freshness_badge


class FreshnessBadgeTests(TestCase):
    def badge(self, days_ago):
        menu = SimpleNamespace(updated_at=timezone.now() - timedelta(days=days_ago, hours=1))
        return _with_freshness_badge(menu)['badge_class']

    def test_thresholds(self):
        self.assertEqual(self.badge(7), 'sp-pill--green')
        self.assertEqual(self.badge(8), 'sp-pill--gold')
        self.assertEqual(self.badge(14), 'sp-pill--gold')
        self.assertEqual(self.badge(15), 'sp-pill--red')


class StaffPagesTests(TestCase):
    def setUp(self):
        staff = get_user_model().objects.create_user('staff', password='x', is_staff=True)
        self.client.force_login(staff)

    def test_dashboard_renders(self):
        self.assertEqual(self.client.get(reverse('staff:dashboard')).status_code, 200)

    def test_settings_page_works_with_no_settings_row(self):
        self.client.force_login(get_user_model().objects.create_superuser('root', 'root@example.com', 'x'))
        SiteSettings.objects.all().delete()
        self.assertEqual(self.client.get(reverse('staff:settings')).status_code, 200)

    def test_non_staff_user_gets_403(self):
        self.client.force_login(get_user_model().objects.create_user('guest', password='x'))
        self.assertEqual(self.client.get(reverse('staff:dashboard')).status_code, 403)


class MediaLibraryCardTests(TestCase):
    def setUp(self):
        self.media_root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=str(self.media_root))
        override.enable()
        self.addCleanup(override.disable)
        self.count = 0

    def item(self, **kwargs):
        self.count += 1
        item = MediaItem(name=f'Photo {self.count}', owner_type='staff', is_published=True, **kwargs)
        item.file.save(f'photo{self.count}.jpg', ContentFile(b'x'))
        return item

    def login(self, manager=True):
        user = get_user_model().objects.create_user(f'u{self.count}{manager}', password='x', is_staff=True)
        if manager:
            user.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(user)

    def test_each_line_counts_its_own_uses(self):
        on_menu = self.item()
        MenuItemImage.objects.create(
            menu_item=MenuItem.objects.create(name='Burger', slug='burger'), media_item=on_menu
        )
        hidden_on_banner = self.item()
        hidden_on_banner.is_published = False
        hidden_on_banner.save()
        BannerImage.objects.create(
            banner=Banner.objects.create(slug='home', label='Home'), media_item=hidden_on_banner
        )
        on_popup = self.item()
        SitePopup.objects.create(title='T', heading='H', image=on_popup)
        on_panel = self.item()
        PanelSide.objects.create(slug='p', label='P', component='image', image=on_panel)
        on_category = self.item()
        MenuCategory.objects.create(name='Mains', slug='mains', background_image=on_category)
        self.item()  # only in the gallery (published), nothing else
        unused = self.item()
        unused.is_published = False
        unused.save()

        stats = media_library_stats()
        self.assertEqual(stats.total, 7)
        self.assertEqual(stats.on_menu_items, 1)
        self.assertEqual(stats.on_site_pages, 4)
        # Published items only: the banner item and the unused one are hidden.
        self.assertEqual(stats.in_gallery, 5)
        self.assertEqual(stats.unused, 1)
        self.assertEqual(stats.hidden, 2)

    def test_an_item_in_two_places_counts_on_both_lines_but_once_in_the_total(self):
        both = self.item()
        MenuItemImage.objects.create(menu_item=MenuItem.objects.create(name='Burger', slug='burger'), media_item=both)
        stats = media_library_stats()
        self.assertEqual((stats.total, stats.on_menu_items, stats.in_gallery, stats.unused), (1, 1, 1, 0))

    def test_gallery_count_follows_the_public_gallery_rule(self):
        self.item()
        self.item(media_type='video')
        unapproved = self.item()
        unapproved.is_approved = False
        unapproved.save()
        nofile = MediaItem.objects.create(name='No file', owner_type='staff', is_published=True)
        member_item = MediaItem.objects.create(name='Member', owner_type='member', is_published=True)
        self.assertEqual(media_library_stats().in_gallery, 1)
        self.assertEqual(MediaItem.objects.in_public_gallery().count(), 1)
        self.assertNotIn(nofile, MediaItem.objects.in_public_gallery())
        self.assertNotIn(member_item, MediaItem.objects.in_public_gallery())
        self.assertEqual(media_library_stats().total, 4)  # member submissions are not the staff library

    def test_deleted_counts_archived_files(self):
        self.assertEqual(media_library_stats().deleted_files, 0)  # no folder yet
        folder = self.media_root / 'gallery' / 'deleted'
        folder.mkdir(parents=True)
        (folder / 'a.jpg').write_bytes(b'x')
        (folder / 'b.jpg').write_bytes(b'x')
        self.assertEqual(media_library_stats().deleted_files, 2)

    def test_query_count_does_not_grow_with_the_library(self):
        self.item()
        with CaptureQueriesContext(connection) as small:
            media_library_stats()
        for _ in range(5):
            MenuItemImage.objects.create(
                menu_item=MenuItem.objects.create(name=f'M{self.count}', slug=f'm{self.count}'), media_item=self.item()
            )
        with CaptureQueriesContext(connection) as large:
            media_library_stats()
        self.assertEqual(len(small), len(large))

    def test_dashboard_shows_the_card_and_popup_to_managers(self):
        self.item()
        self.login()
        response = self.client.get(reverse('staff:dashboard'))
        self.assertContains(response, 'Media library')
        self.assertContains(response, 'items cataloged')
        self.assertContains(response, 'Not used anywhere')
        self.assertContains(response, 'Open library')
        self.assertNotContains(response, 'Unpublished Photos')

    def test_read_only_staff_see_the_counts_without_manager_links(self):
        self.login(manager=False)
        response = self.client.get(reverse('staff:dashboard'))
        self.assertContains(response, 'Not used anywhere')
        self.assertNotContains(response, 'Open library')
