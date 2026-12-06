"""Staff portal templates carry no colours (AGENTS.md, Templates and design system; plan S6).

Colours live in the sp-* classes in static/src/input.css. A colour that comes from a record (a colour scheme's or a
popup's stored colours, the colour reference page's tokens) is drawn by a template under staff/components/.
"""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.staff.permissions import MANAGER_GROUP

TEMPLATES = Path(settings.BASE_DIR) / 'apps' / 'staff' / 'templates'
COMPONENTS = 'components'

# style="…" but not Alpine's :style="…" (no colours there either; checked separately below).
STYLE_ATTR = re.compile(r'(?<![:\w-])style="([^"]*)"', re.S)
ALPINE_STYLE = re.compile(r'(?::style|x-bind:style)="([^"]*)"', re.S)
# A colour declaration or value. "transition: color 0.15s" names a property, so it is allowed.
COLOUR = re.compile(
    r'(?<![\w-])(?:color|background(?:-color)?|border(?:-[a-z]+)?-color|accent-color|fill|stroke)\s*:'
    r'|var\(--color-|#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(',
    re.I,
)


def page_templates():
    for path in sorted(TEMPLATES.rglob('*.html')):
        if COMPONENTS not in path.relative_to(TEMPLATES).parts:
            yield path


class StaffTemplateColourTests(TestCase):
    def test_no_style_blocks(self):
        offenders = [str(p.relative_to(TEMPLATES)) for p in page_templates() if '<style' in p.read_text()]
        self.assertEqual(offenders, [], 'Move these styles into static/src/input.css (Staff Portal section).')

    def test_no_colours_in_style_attributes(self):
        offenders = []
        for path in page_templates():
            text = path.read_text()
            for pattern in (STYLE_ATTR, ALPINE_STYLE):
                for match in pattern.finditer(text):
                    if COLOUR.search(match.group(1)):
                        line = text.count('\n', 0, match.start()) + 1
                        offenders.append(f'{path.relative_to(TEMPLATES)}:{line}: {" ".join(match.group(1).split())}')
        self.assertEqual(
            offenders, [], 'Use an sp-* class, or a staff/components/ template for colours from a record.'
        )

    def test_checker_catches_colours(self):
        """Guard the patterns themselves, so a typo can't make the two tests above pass vacuously."""
        for style in (
            'color:red',
            'background:var(--color-white)',
            'border:1px solid #ccc',
            'background-color: x',
            'box-shadow:0 0 1px rgba(0,0,0,.3)',
            'border-left-color:x',
        ):
            self.assertRegex(style, COLOUR)
        for style in ('padding:1rem', 'transition:background 0.15s,color 0.15s', 'font-weight:600', 'display:none'):
            self.assertNotRegex(style, COLOUR)


class MessagesShownOnceTests(TestCase):
    """staff/base.html shows flash messages; pages don't repeat them (the media and reviews pages used to)."""

    def setUp(self):
        user = get_user_model().objects.create_user('mgr', password='x', is_staff=True)
        user.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(user)

    def test_each_message_appears_once(self):
        for url_name in ('media_library', 'reviews'):
            with self.subTest(url_name):
                # Any portal action that flashes a message will do; an unknown review source is the simplest.
                self.client.post(reverse('staff:review_import'), {'source': 'nonsense'})
                html = self.client.get(reverse(f'staff:{url_name}')).content.decode()
                self.assertEqual(html.count('Unknown source.'), 1)
