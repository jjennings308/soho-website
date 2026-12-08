from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.media.models import MediaItem
from apps.staff.permissions import MANAGER_GROUP


class MediaLibraryListTests(TestCase):
    def test_every_item_shows_on_one_page_during_setup(self):
        # Paging is off for the initial media setup (James 2026-12-08): MEDIA_PAGE_SIZE = None.
        MediaItem.objects.bulk_create(
            [MediaItem(name=f'Photo {n:03}', slug=f'photo-{n:03}', owner_type='staff') for n in range(60)]
        )
        manager = get_user_model().objects.create_user('mgr', password='x', is_staff=True)
        manager.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(manager)
        response = self.client.get(reverse('staff:media_library'))
        self.assertEqual(len(response.context['items']), 60)
        self.assertContains(response, '60 items')
        self.assertNotContains(response, 'Page 1 of')
