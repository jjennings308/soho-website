"""Actions on the media library, shared by the staff portal and the Django admin."""

import shutil
from pathlib import Path

from django.conf import settings
from django.db import transaction

# Deleted files are kept here for review before a manual wipe; import_media_files skips this folder.
DELETED_DIR = Path('gallery') / 'deleted'


def delete_media_item(item):
    """
    Remove a library item and move its file to gallery/deleted/.

    Raises ProtectedError while the item is still used (banner or menu item pictures). The record is deleted first,
    so a refused delete leaves both the record and its file untouched; a failed move rolls the delete back.
    Returns the archived file's path relative to MEDIA_ROOT, or None when there was no file on disk.
    """
    with transaction.atomic():
        item.delete()
        return _archive_file(item.file.name) if item.file else None


def _archive_file(name):
    media_root = Path(settings.MEDIA_ROOT)
    source = media_root / name
    if not source.exists():
        return None
    deleted_dir = media_root / DELETED_DIR
    deleted_dir.mkdir(parents=True, exist_ok=True)
    destination = deleted_dir / source.name
    n = 2
    while destination.exists():  # never overwrite an earlier deleted file of the same name
        destination = deleted_dir / f'{source.stem}_{n}{source.suffix}'
        n += 1
    shutil.move(source, destination)
    return str(destination.relative_to(media_root))
