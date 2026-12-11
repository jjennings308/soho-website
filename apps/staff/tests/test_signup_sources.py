from django.test import override_settings
from django.urls import reverse

from apps.core.models import SitePopup
from apps.members.export import export_csv
from apps.members.models import SignupSource, SoHoMember

from .test_permissions import TierTestCase


class SignupSourcePagesTests(TierTestCase):
    def setUp(self):
        self.source = SignupSource.objects.create(slug='tables', label='Tables')
        self.client.force_login(self.tier1())

    def test_read_only_staff_are_refused(self):
        self.client.force_login(self.tier2())
        urls = [
            reverse('staff:newsletter_sources'),
            reverse('staff:newsletter_source_add'),
            reverse('staff:newsletter_source_edit', args=[self.source.pk]),
            reverse('staff:newsletter_source_qr_svg', args=[self.source.pk]),
            reverse('staff:newsletter_source_qr_png', args=[self.source.pk]),
        ]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(urls[1], {'label': 'X', 'slug': 'x'}).status_code, 403)

    def test_list_counts_sign_ups(self):
        SoHoMember.objects.create(email='a@example.com', first_name='A', source=self.source)
        response = self.client.get(reverse('staff:newsletter_sources'))
        counts = {s.slug: s.member_count for s in response.context['sources']}
        self.assertEqual(counts['tables'], 1)
        self.assertEqual(counts['footer'], 0)

    def test_add_sets_slug_and_edit_cannot_change_it(self):
        self.client.post(
            reverse('staff:newsletter_source_add'), {'label': 'Flyers', 'slug': 'flyers', 'is_active': 'on'}
        )
        flyers = SignupSource.objects.get(slug='flyers')
        self.client.post(
            reverse('staff:newsletter_source_edit', args=[flyers.pk]),
            {'label': 'Flyers 2', 'slug': 'other', 'page_heading': 'Hi', 'is_active': 'on'},
        )
        flyers.refresh_from_db()
        self.assertEqual((flyers.slug, flyers.label, flyers.page_heading), ('flyers', 'Flyers 2', 'Hi'))

    def test_duplicate_slug_is_refused(self):
        response = self.client.post(reverse('staff:newsletter_source_add'), {'label': 'Again', 'slug': 'tables'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(SignupSource.objects.filter(slug='tables').count(), 1)

    def test_popup_source_cannot_be_switched_off_here(self):
        popup = SitePopup.objects.create(title='Promo', heading='Promo')
        source = popup.signup_source
        self.client.post(reverse('staff:newsletter_source_edit', args=[source.pk]), {'label': 'Promo'})
        source.refresh_from_db()
        self.assertTrue(source.is_active)

    @override_settings(SITE_URL='https://example.test')
    def test_qr_downloads(self):
        svg = self.client.get(reverse('staff:newsletter_source_qr_svg', args=[self.source.pk]))
        self.assertEqual((svg.status_code, svg['Content-Type']), (200, 'image/svg+xml'))
        self.assertIn(b'<svg', svg.content)
        self.assertIn('soho-subscribe-tables.svg', svg['Content-Disposition'])
        png = self.client.get(reverse('staff:newsletter_source_qr_png', args=[self.source.pk]))
        self.assertEqual(png['Content-Type'], 'image/png')
        self.assertTrue(png.content.startswith(b'\x89PNG'))


class ExportSourceColumnTests(TierTestCase):
    def test_source_is_the_last_column(self):
        source = SignupSource.objects.create(slug='tables', label='Tables')
        SoHoMember.objects.create(
            email='a@example.com', first_name='A', is_active=True, is_email_subscribed=True, source=source
        )
        SoHoMember.objects.create(email='b@example.com', first_name='B', is_active=True, is_email_subscribed=True)
        lines = export_csv().lstrip('﻿').splitlines()
        self.assertEqual(lines[0].split(',')[-1], 'source')
        self.assertTrue(lines[1].endswith(',tables'))
        self.assertTrue(lines[2].endswith(','))
