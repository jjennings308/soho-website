"""Public page templates carry no colours (AGENTS.md, Templates and design system; plan S6b).

Colours live in the "Public site" section of static/src/input.css and its tokens. Colours from records go through
component templates (menu/components/promo_colors.html). Allowed to hold colours: email templates (mail clients need
inline styles), component templates, and Django admin overrides under templates/admin/ (admin's own look). The staff
portal has its own test (apps/staff/tests/test_template_colours.py).
"""

from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

from apps.core.template_checks import COLOUR, colour_problems

ROOT = Path(settings.BASE_DIR)


def page_templates():
    folders = [ROOT / 'templates'] + sorted((ROOT / 'apps').glob('*/templates'))
    for folder in folders:
        for path in sorted(folder.rglob('*.html')):
            relative = path.relative_to(ROOT).as_posix()
            parts = path.relative_to(folder).parts
            if relative.startswith('apps/staff/'):
                continue
            if 'components' in parts or 'emails' in parts or parts[0] == 'admin' or path.name.startswith('email'):
                continue
            yield path


class PublicTemplateColourTests(SimpleTestCase):
    def test_page_templates_carry_no_colours(self):
        offenders = [
            f'{path.relative_to(ROOT)}:{line}: {what}'
            for path in page_templates()
            for line, what in colour_problems(path.read_text())
        ]
        self.assertEqual(
            offenders, [], 'Use a class in static/src/input.css, or a component for colours from a record.'
        )

    def test_it_looks_at_the_public_templates(self):
        names = {path.relative_to(ROOT).as_posix() for path in page_templates()}
        for expected in (
            'templates/base.html',
            'templates/partials/_footer.html',
            'templates/events/calendar.html',
            'templates/500.html',
            'apps/menu/templates/menu/partials/menu_item_modal.html',
        ):
            self.assertIn(expected, names)
        self.assertNotIn('apps/core/templates/core/emails/event_inquiry_notification.html', names)

    def test_checker_catches_colours(self):
        problems = colour_problems(
            '<p style="color:red">x</p><style>a{}</style><a onmouseover="this.style.color=\'x\'">'
        )
        self.assertEqual(len(problems), 3)
        self.assertEqual(colour_problems('<p style="padding:1rem;transition:background 0.15s,color 0.15s">x</p>'), [])
        self.assertRegex('background:var(--color-bg-primary)', COLOUR)
