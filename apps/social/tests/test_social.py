from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.template import Context, Template
from django.test import TestCase

from apps.core.models import SiteSettings
from apps.social.management.commands.seed_social import handle_from_url
from apps.social.models import QuickLink, SocialChannel


def channel(label, **kwargs):
    defaults = {'platform': 'other', 'url': 'https://example.com/', 'label': label}
    return SocialChannel.objects.create(**{**defaults, **kwargs})


def link(label, **kwargs):
    return QuickLink.objects.create(**{'label': label, 'url': '/menu/', **kwargs})


class ActiveAndOrderingTests(TestCase):
    def test_active_excludes_inactive_channels(self):
        channel('Shown')
        channel('Hidden', is_active=False)
        self.assertEqual([c.label for c in SocialChannel.objects.active()], ['Shown'])

    def test_channels_ordered_by_order_then_label(self):
        channel('Zeta', order=1)
        channel('Beta', order=2)
        channel('Alpha', order=2)
        self.assertEqual([c.label for c in SocialChannel.objects.all()], ['Zeta', 'Alpha', 'Beta'])

    def test_active_quick_links_in_order(self):
        link('Second', order=2)
        link('First', order=1)
        link('Off', order=0, is_active=False)
        self.assertEqual([q.label for q in QuickLink.objects.active()], ['First', 'Second'])


class QuickLinkValidationTests(TestCase):
    def test_second_primary_refused(self):
        link('Reserve', is_primary=True)
        second = QuickLink(label='Order', url='/order/', is_primary=True)
        with self.assertRaises(ValidationError) as caught:
            second.full_clean()
        self.assertIn('is_primary', caught.exception.message_dict)

    def test_saving_the_primary_itself_is_fine(self):
        reserve = link('Reserve', is_primary=True)
        reserve.full_clean()

    def test_url_formats(self):
        for good in ['/menu/', 'https://example.com/x', 'http://example.com', '#']:
            QuickLink(label='ok', url=good).full_clean()
        for bad in ['menu/', 'www.example.com', 'javascript:alert(1)', 'mailto:a@b.com']:
            with self.assertRaises(ValidationError, msg=bad):
                QuickLink(label='bad', url=bad).full_clean()


class SeedTests(TestCase):
    def setUp(self):
        site = SiteSettings.load()
        site.instagram_url = 'https://www.instagram.com/sohopittsburgh/'
        site.facebook_url = 'https://www.facebook.com/sohopittsburgh/'
        site.twitter_url = ''
        site.save()

    def seed(self):
        call_command('seed_social', stdout=StringIO())

    def test_running_twice_gives_same_counts(self):
        self.seed()
        counts = (SocialChannel.objects.count(), QuickLink.objects.count())
        self.seed()
        self.assertEqual((SocialChannel.objects.count(), QuickLink.objects.count()), counts)
        self.assertEqual(QuickLink.objects.filter(is_primary=True).count(), 1)

    def test_links_come_from_site_settings(self):
        self.seed()
        instagram = SocialChannel.objects.get(platform='instagram')
        self.assertEqual(instagram.url, 'https://www.instagram.com/sohopittsburgh/')
        self.assertEqual(instagram.handle, '@sohopittsburgh')
        self.assertTrue(instagram.is_active)

    def test_missing_link_is_placeholder_and_switched_off(self):
        self.seed()
        tiktok = SocialChannel.objects.get(platform='tiktok')
        self.assertIn('REPLACE_ME', tiktok.url)
        self.assertFalse(tiktok.is_active)
        self.assertFalse(SocialChannel.objects.get(platform='x').is_active)

    def test_rerun_keeps_admin_edits(self):
        self.seed()
        SocialChannel.objects.filter(platform='tiktok').update(url='https://www.tiktok.com/@soho', is_active=True)
        self.seed()
        self.assertEqual(SocialChannel.objects.get(platform='tiktok').url, 'https://www.tiktok.com/@soho')

    def test_quick_links_use_real_pages(self):
        self.seed()
        self.assertEqual(QuickLink.objects.get(label='Full Menu').url, '/menu/')
        for q in QuickLink.objects.all():
            q.full_clean()

    def test_handle_from_url(self):
        self.assertEqual(handle_from_url('https://www.tiktok.com/@soho'), '@soho')
        self.assertEqual(handle_from_url('https://example.com/'), '')


class TemplateTagTests(TestCase):
    def test_returns_only_active_channels(self):
        channel('Instagram', handle='@shown')
        channel('Old', handle='@hidden', is_active=False)
        html = Template(
            '{% load social_tags %}{% get_social_channels as channels %}'
            '{% for c in channels %}{{ c.handle }};{% endfor %}'
        ).render(Context())
        self.assertEqual(html, '@shown;')
