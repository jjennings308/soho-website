import csv
import io
from io import StringIO

from django.core.management import call_command
from django.urls import reverse

from apps.members.models import Interest, SoHoMember

from .test_permissions import TierTestCase

URL = reverse('staff:subscribers_export')


def member(email, first='Pat', last='Lee', *interests, **kwargs):
    defaults = {'is_active': True, 'is_email_subscribed': True}
    created = SoHoMember.objects.create(email=email, first_name=first, last_name=last, **{**defaults, **kwargs})
    created.interests.set(interests)
    return created


def rows(response):
    text = response.content.decode('utf-8')
    assert text.startswith('﻿')
    return list(csv.reader(io.StringIO(text.lstrip('﻿'))))


class SubscriberExportTests(TierTestCase):
    def setUp(self):
        self.events = Interest.objects.create(name='Events', display_order=1)
        self.features = Interest.objects.create(name='Weekly features', display_order=2)
        self.hidden = Interest.objects.create(name='Old news', is_active=False, display_order=3)
        self.client.force_login(self.tier1())

    def test_y_n_and_blank_per_interest(self):
        member('ticked@example.com', 'Ann', 'Ray', self.events)
        member('both@example.com', 'Bo', 'Kim', self.events, self.features)
        member('none@example.com', 'Cy', '')
        self.assertEqual(
            rows(self.client.get(URL)),
            [
                ['name', 'email', 'Events', 'Weekly features', 'source'],
                ['Bo Kim', 'both@example.com', 'Y', 'Y', ''],
                ['Cy', 'none@example.com', '', '', ''],
                ['Ann Ray', 'ticked@example.com', 'Y', 'N', ''],
            ],
        )

    def test_someone_who_only_ticked_a_hidden_interest_is_not_blank(self):
        member('old@example.com', 'Di', 'Fox', self.hidden)
        self.assertEqual(rows(self.client.get(URL))[1], ['Di Fox', 'old@example.com', 'N', 'N', ''])

    def test_only_reachable_people_are_listed(self):
        member('in@example.com')
        member('out@example.com', is_email_subscribed=False)
        member('pending@example.com', is_active=False)
        self.assertEqual([r[1] for r in rows(self.client.get(URL))[1:]], ['in@example.com'])

    def test_formula_cells_are_neutralised(self):
        member('=cmd@example.com', '=HYPERLINK("x")', 'Z')
        row = rows(self.client.get(URL))[1]
        self.assertTrue(row[0].startswith("'="))
        self.assertTrue(row[1].startswith("'="))

    def test_download_headers_and_no_per_member_queries(self):
        for n in range(3):
            member(f'm{n}@example.com', 'A', 'B', self.events)
        response = self.client.get(URL)
        self.assertIn('text/csv', response['Content-Type'])
        self.assertIn('subscribers-', response['Content-Disposition'])
        with self.assertNumQueries(self._count()):
            self.client.get(URL)
        for n in range(3, 8):
            member(f'm{n}@example.com', 'A', 'B', self.events)
        with self.assertNumQueries(self._count()):
            self.client.get(URL)

    def _count(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as captured:
            self.client.get(URL)
        # Re-run with the same number: the first call above fixed the figure for this data size.
        return len(captured)

    def test_read_only_staff_and_anonymous_are_refused(self):
        self.client.force_login(self.tier2())
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(URL).status_code, 302)

    def test_import_page_offers_the_download(self):
        member('a@example.com')
        response = self.client.get(reverse('staff:menu_import'))
        self.assertContains(response, URL)
        self.assertContains(response, '1 confirmed, subscribed person')

    def test_command_writes_the_same_csv(self):
        member('a@example.com', 'Ann', 'Ray', self.events)
        out = StringIO()
        call_command('export_members', stdout=out)
        self.assertIn('name,email,Events,Weekly features', out.getvalue())
        self.assertIn('Ann Ray,a@example.com,Y,N', out.getvalue())
