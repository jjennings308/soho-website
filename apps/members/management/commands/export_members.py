"""
Write the newsletter subscriber CSV (name, email, one Y / N / blank column per interest) to a file or stdout.

Same file as Staff portal > Import / Export > Newsletter subscribers.
"""

from django.core.management.base import BaseCommand

from apps.members.export import export_csv


class Command(BaseCommand):
    help = 'Export confirmed, subscribed members with their interests as CSV.'

    def add_arguments(self, parser):
        parser.add_argument('--output', help='File to write (default: print to the terminal).')

    def handle(self, *args, **options):
        text = export_csv()
        if options['output']:
            with open(options['output'], 'w', encoding='utf-8', newline='') as handle:
                handle.write(text)
            self.stdout.write(f'Wrote {options["output"]}')
        else:
            self.stdout.write(text, ending='')
