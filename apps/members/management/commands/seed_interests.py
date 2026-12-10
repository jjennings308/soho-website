"""
Create the starting newsletter interests (Events, Weekly features, ...).

Safe to re-run: interests are matched on slug and never overwritten, so renames, reordering and hiding done in the
staff portal or admin stay. Run once on the server and on staging after the release that adds interests.
"""

from django.core.management.base import BaseCommand
from django.utils.text import slugify

from apps.members.models import Interest

STARTER_INTERESTS = [
    ('Events', 'Live music, trivia, private parties and special nights'),
    ('Weekly features', 'What is new on the weekly features menu'),
    ('Menu updates', 'New dishes, drinks and seasonal menus'),
    ('Game days', 'Game-day food and drink menus and watch parties'),
    ('Special offers', 'Promotions, happy hour and limited-time deals'),
]


class Command(BaseCommand):
    help = 'Create the starting newsletter interests (idempotent; existing ones are left alone).'

    def handle(self, *args, **options):
        created = 0
        for order, (name, description) in enumerate(STARTER_INTERESTS, start=1):
            _, was_created = Interest.objects.get_or_create(
                slug=slugify(name),
                defaults={'name': name, 'description': description, 'display_order': order * 10},
            )
            created += was_created
        self.stdout.write(f'{created} interest(s) created, {len(STARTER_INTERESTS) - created} already there.')
