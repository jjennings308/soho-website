"""
Copy each menu item's Dietary type dropdown onto the matching dietary tick (James 2026-12-07: ticks only).

Dry run by default; --apply saves. It only ever ticks a box: it never unticks one and never changes dietary_type,
so running it again changes nothing. Run once on each database before the dropdown is removed
(docs/architecture/README.md, *Dietary ticks*).
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.menu.models import MenuItem


class Command(BaseCommand):
    help = "Tick the dietary box matching each item's Dietary type. Dry run unless --apply."

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Save the changes (default: only report them).')

    def handle(self, *args, **options):
        field_for_type = {old: field for field, _, _, old in MenuItem.DIETARY_TAGS if old}
        changes = []
        for item in MenuItem.objects.exclude(dietary_type='none').order_by('name'):
            field = field_for_type.get(item.dietary_type)
            if field and not getattr(item, field):
                changes.append((item, field))

        for item, field in changes:
            self.stdout.write(f'{item.name}: {item.get_dietary_type_display()} → tick {field}')
        if not options['apply']:
            self.stdout.write(f'Dry run: {len(changes)} item(s) would change. Run again with --apply to save.')
            return
        with transaction.atomic():
            for item, field in changes:
                setattr(item, field, True)
                item.save(update_fields=[field, 'updated_at'])
        self.stdout.write(self.style.SUCCESS(f'Ticked {len(changes)} item(s).'))
