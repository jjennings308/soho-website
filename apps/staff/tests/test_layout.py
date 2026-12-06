"""Portal page layout shared by every page (staff/base.html)."""

import re

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from apps.staff.permissions import MANAGER_GROUP

User = get_user_model()


class HeaderActionsTests(TestCase):
    """Header buttons sit in .sp-topbar__actions, which input.css keeps visible on phones."""

    def setUp(self):
        user = User.objects.create_user('mgr', password='x', is_staff=True)
        user.groups.add(Group.objects.get(name=MANAGER_GROUP))
        self.client.force_login(user)

    def actions(self, url):
        html = self.client.get(url).content.decode()
        match = re.search(r'<div class="sp-topbar__actions">(.*?)</div>\s*</div>', html, re.S)
        self.assertIsNotNone(match, 'page has no header actions block')
        return match.group(1)

    def test_media_upload_and_import_reachable(self):
        actions = self.actions(reverse('staff:media_library'))
        self.assertIn(reverse('staff:media_upload'), actions)
        self.assertIn(reverse('staff:media_import'), actions)

    def test_other_header_buttons_use_the_same_block(self):
        self.assertIn(reverse('staff:menu_item_add'), self.actions(reverse('staff:menu_item_list')))
        self.assertIn(reverse('staff:event_add'), self.actions(reverse('staff:events')))

    def test_phone_css_keeps_actions_and_hides_title(self):
        with open('static/src/input.css') as f:
            css = f.read()
        # The portal's phone rules: the first phone media query after the Mobile heading.
        mobile = css[css.index('/* ── Mobile ── */') :]
        phone = mobile[mobile.index('@media (max-width: 768px)') :]
        phone = phone[: phone.index('\n}')]
        self.assertIn('.sp-topbar__title { display: none; }', phone)
        self.assertNotIn('.sp-topbar { display: none; }', phone)


class StackedTableTests(TestCase):
    """sp-table--stack tables turn rows into labelled blocks on phones (S6c); each cell's label is its column header."""

    TABLE = re.compile(r'<table class="sp-table sp-table--stack[^"]*">(.*?)</table>', re.S)

    def test_cells_carry_their_column_headers(self):
        from pathlib import Path

        from django.conf import settings

        root = Path(settings.BASE_DIR) / 'apps' / 'staff' / 'templates'
        tables = 0
        for path in sorted(root.rglob('*.html')):
            for table in self.TABLE.findall(path.read_text()):
                tables += 1
                headers = [
                    re.sub(r'<[^>]+>', '', h).strip().capitalize()
                    for h in re.findall(r'<th\b[^>]*>(.*?)</th>', table, re.S)
                ]
                body = re.search(r'<tbody>(.*?)</tbody>', table, re.S).group(1)
                for row in re.findall(r'<tr>(.*?)</tr>', body, re.S):
                    cells = re.findall(r'<td\b([^>]*)>', row)
                    labels = [(re.search(r'data-label="([^"]*)"', c) or [None, ''])[1] for c in cells]
                    # The first cell is the row's title; an empty header (the actions column) has no label.
                    self.assertEqual(labels, [''] + headers[1:], path.relative_to(root))
        self.assertGreaterEqual(tables, 8)


class InlineConfirmTests(TestCase):
    """No browser confirm() / alert() in the portal (AGENTS.md); destructive buttons ask inline (S6d)."""

    def test_no_browser_dialogs_in_staff_templates(self):
        from pathlib import Path

        from django.conf import settings

        root = Path(settings.BASE_DIR) / 'apps' / 'staff' / 'templates'
        offenders = []
        for path in sorted(root.rglob('*.html')):
            text = re.sub(r'\{% comment %\}.*?\{% endcomment %\}', '', path.read_text(), flags=re.S)
            for match in re.finditer(r'\b(confirm|alert)\(', text):
                offenders.append(f'{path.relative_to(root)}:{text.count(chr(10), 0, match.start()) + 1}')
        self.assertEqual(offenders, [], 'Use staff/partials/_confirm_button.html, or show the message on the page.')

    def test_confirm_button_asks_then_submits(self):
        from django.template.loader import render_to_string

        html = render_to_string(
            'staff/partials/_confirm_button.html', {'label': 'Delete', 'question': 'Delete <b>this</b>?'}
        )
        self.assertIn('Delete &lt;b&gt;this&lt;/b&gt;?', html)  # escaped
        self.assertIn('type="submit"', html)  # submits the form when Yes is clicked (or straight away without JS)
        self.assertIn('$event.preventDefault(); asking = true', html)
        self.assertIn('>No</button>', html)
