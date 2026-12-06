"""Delete old hashed static files that the current manifest no longer names (plan S7; run by deploy.sh).

collectstatic runs without --clear, so a page still open on the previous version keeps its old hashed CSS and JS for
a while (AGENTS.md, Static files). Each deploy therefore leaves the earlier hashed copies behind; this removes those
older than --days (default 7). It only touches names with the 12-character hash ManifestStaticFilesStorage adds
(``output.1a2b3c4d5e6f.css``); unhashed files and anything the manifest lists are kept.

    manage.py prune_static              # delete
    manage.py prune_static --dry-run    # list what would go
"""

import json
import re
import time
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

HASHED = re.compile(r'\.[0-9a-f]{12}(?=\.[^./]+$|$)')


class Command(BaseCommand):
    help = 'Delete hashed static files older than --days that the manifest no longer lists.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=7, help='Keep anything newer than this (default 7).')
        parser.add_argument('--dry-run', action='store_true', help='List what would be deleted; delete nothing.')

    def handle(self, *args, days, dry_run, **options):
        root = Path(settings.STATIC_ROOT or '')
        manifest_path = root / 'staticfiles.json'
        if not settings.STATIC_ROOT or not manifest_path.is_file():
            raise CommandError(f'No manifest at {manifest_path}; run collectstatic first.')
        manifest = json.loads(manifest_path.read_text())
        listed = set(manifest.get('paths', {}).values())
        cutoff = time.time() - days * 86400

        old = []
        for path in root.rglob('*'):
            if not path.is_file() or not HASHED.search(path.name):
                continue
            relative = path.relative_to(root).as_posix()
            if relative in listed or path.stat().st_mtime > cutoff:
                continue
            old.append(path)

        size = sum(path.stat().st_size for path in old)
        for path in sorted(old):
            if dry_run:
                self.stdout.write(f'would delete {path.relative_to(root).as_posix()}')
            else:
                path.unlink()
        verb = 'Would delete' if dry_run else 'Deleted'
        self.stdout.write(f'{verb} {len(old)} old hashed file(s), {size / 1024:.0f} KB (older than {days} days).')
