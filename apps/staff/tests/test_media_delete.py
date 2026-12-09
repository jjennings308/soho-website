import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import Banner, BannerImage
from apps.media.models import MediaItem
from apps.staff.permissions import MANAGER_GROUP


class StaffMediaDeleteTests(TestCase):
    def setUp(self):
        self.media_root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=str(self.media_root))
        override.enable()
        self.addCleanup(override.disable)
        self.item = MediaItem(name='Burger', owner_type='staff')
        self.item.file.save('burger.jpg', ContentFile(b'image bytes'))
        self.original = self.media_root / self.item.file.name
        self.archived = self.media_root / 'gallery' / 'deleted' / 'burger.jpg'
        self.url = reverse('staff:media_delete', args=[self.item.pk])

    def login(self, is_manager=True):
        user = get_user_model().objects.create_user('staffer', password='x', is_staff=True)
        if is_manager:
            user.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(user)

    def test_delete_moves_the_file_and_removes_the_record(self):
        self.login()
        response = self.client.post(self.url, follow=True)
        self.assertContains(response, 'moved to deleted archive')
        self.assertFalse(MediaItem.objects.exists())
        self.assertFalse(self.original.exists())
        self.assertTrue(self.archived.exists())

    def test_refused_delete_leaves_the_file_in_place(self):
        # Before 2026-12-08 the file moved before the in-use check, leaving a broken picture.
        BannerImage.objects.create(banner=Banner.objects.create(slug='home', label='Home'), media_item=self.item)
        self.login()
        response = self.client.post(self.url, follow=True)
        self.assertContains(response, 'Cannot delete')
        self.assertTrue(MediaItem.objects.filter(pk=self.item.pk).exists())
        self.assertTrue(self.original.exists())
        self.assertFalse(self.archived.exists())

    def test_read_only_staff_cannot_delete(self):
        self.login(is_manager=False)
        self.assertEqual(self.client.post(self.url).status_code, 403)
        self.assertTrue(self.original.exists())
