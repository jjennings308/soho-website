"""
Media library numbers for the staff dashboard card and its Details popup.

An item used in several places counts on each line, so the lines can add up to more than `total`; `unused` is exact.
Deleted files have no library record any more: they are the files `delete_media_item` archived (apps/media/services.py).
"""

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Exists, OuterRef, Q

from apps.core.models import BannerImage, PanelSide, SitePopup
from apps.media.models import MediaItem
from apps.media.services import DELETED_DIR
from apps.menu.models import MenuCategory, MenuItemImage


@dataclass
class MediaLibraryStats:
    total: int
    on_menu_items: int
    in_gallery: int
    on_site_pages: int
    unused: int
    hidden: int
    deleted_files: int


def _deleted_file_count():
    folder = Path(settings.MEDIA_ROOT) / DELETED_DIR
    return sum(1 for entry in folder.iterdir() if entry.is_file()) if folder.is_dir() else 0


def media_library_stats():
    """One query for every library figure (Exists subqueries, so nothing is counted twice), plus a folder listing."""
    item = OuterRef('pk')
    in_gallery_ids = MediaItem.objects.in_public_gallery().values('pk')
    items = MediaItem.objects.filter(owner_type='staff').annotate(
        is_on_menu=Exists(MenuItemImage.objects.filter(media_item=item)),
        is_in_gallery=Exists(in_gallery_ids.filter(pk=item)),
        is_on_site_page=Exists(BannerImage.objects.filter(media_item=item))
        | Exists(PanelSide.objects.filter(image=item))
        | Exists(SitePopup.objects.filter(image=item))
        | Exists(MenuCategory.objects.filter(background_image=item)),
    )
    counts = items.aggregate(
        total=Count('pk'),
        on_menu_items=Count('pk', filter=Q(is_on_menu=True)),
        in_gallery=Count('pk', filter=Q(is_in_gallery=True)),
        on_site_pages=Count('pk', filter=Q(is_on_site_page=True)),
        unused=Count('pk', filter=Q(is_on_menu=False, is_in_gallery=False, is_on_site_page=False)),
        hidden=Count('pk', filter=Q(is_published=False)),
    )
    return MediaLibraryStats(**counts, deleted_files=_deleted_file_count())
