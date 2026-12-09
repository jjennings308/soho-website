import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.db.models import ProtectedError
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.core.models import Banner, BannerImage
from apps.media.models import MediaItem
from apps.media.services import delete_media_item


class MediaFileTestCase(TestCase):
    """Each test gets its own MEDIA_ROOT, removed afterwards."""

    def setUp(self):
        self.media_root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=str(self.media_root))
        override.enable()
        self.addCleanup(override.disable)

    def make_item(self, name='Burger', filename='burger.jpg'):
        item = MediaItem(name=name, owner_type='staff')
        item.file.save(filename, ContentFile(b'image bytes'))
        return item

    def deleted(self, filename):
        return self.media_root / 'gallery' / 'deleted' / filename


class DeleteMediaItemTests(MediaFileTestCase):
    def test_moves_the_file_to_the_deleted_folder(self):
        item = self.make_item()
        original = self.media_root / item.file.name
        self.assertEqual(delete_media_item(item), 'gallery/deleted/burger.jpg')
        self.assertFalse(MediaItem.objects.exists())
        self.assertFalse(original.exists())
        self.assertTrue(self.deleted('burger.jpg').exists())

    def test_an_item_in_use_keeps_its_record_and_file(self):
        item = self.make_item()
        original = self.media_root / item.file.name
        BannerImage.objects.create(banner=Banner.objects.create(slug='home', label='Home'), media_item=item)
        with self.assertRaises(ProtectedError):
            delete_media_item(item)
        self.assertTrue(MediaItem.objects.filter(pk=item.pk).exists())
        self.assertTrue(original.exists())
        self.assertFalse(self.deleted('burger.jpg').exists())

    def test_never_overwrites_an_earlier_deleted_file(self):
        delete_media_item(self.make_item('First'))
        self.assertEqual(delete_media_item(self.make_item('Second')), 'gallery/deleted/burger_2.jpg')
        self.assertTrue(self.deleted('burger.jpg').exists())
        self.assertTrue(self.deleted('burger_2.jpg').exists())

    def test_an_item_without_a_file_on_disk_still_deletes(self):
        video = MediaItem.objects.create(name='Clip', media_type='video', video_url='https://example.com/clip.mp4')
        self.assertIsNone(delete_media_item(video))
        self.assertFalse(MediaItem.objects.exists())


class AdminDeleteTests(MediaFileTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser('root', password='x'))

    def test_deleting_one_item_moves_its_file(self):
        item = self.make_item()
        self.client.post(reverse('admin:media_mediaitem_delete', args=[item.pk]), {'post': 'yes'})
        self.assertFalse(MediaItem.objects.exists())
        self.assertTrue(self.deleted('burger.jpg').exists())

    def test_bulk_delete_moves_every_file(self):
        items = [self.make_item('One', 'one.jpg'), self.make_item('Two', 'two.jpg')]
        self.client.post(
            reverse('admin:media_mediaitem_changelist'),
            {'action': 'delete_selected', '_selected_action': [i.pk for i in items], 'post': 'yes'},
        )
        self.assertFalse(MediaItem.objects.exists())
        self.assertTrue(self.deleted('one.jpg').exists())
        self.assertTrue(self.deleted('two.jpg').exists())
