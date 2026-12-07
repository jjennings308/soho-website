import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.events.models import EventDay
from apps.social.models import QuickLink, SocialChannel

NOINDEX = '<meta name="robots" content="noindex, nofollow">'
PAGES = [
    ('concept_a', 'social/concept_a.html'),
    ('concept_b', 'social/concept_b.html'),
    ('concept_c', 'social/concept_c.html'),
]


PLACEHOLDER_GRID = {'concept_a': 'soc-a-posts', 'concept_c': 'soc-c-posts'}


class ConceptPageTests(TestCase):
    def setUp(self):
        SocialChannel.objects.create(
            platform='instagram',
            label='Instagram',
            handle='@shownhandle',
            url='https://www.instagram.com/shownhandle/',
            order=1,
        )
        SocialChannel.objects.create(
            platform='tiktok',
            label='TikTok',
            handle='@hiddenhandle',
            url='https://www.tiktok.com/@hiddenhandle',
            is_active=False,
        )
        SocialChannel.objects.create(platform='google', label='Google', url='https://maps.google.com/?q=x', order=2)
        QuickLink.objects.create(label='Reserve a Table', url='https://example.com/reserve', is_primary=True)
        QuickLink.objects.create(label='Full Menu', url='/menu/', order=1)

    def get(self, name):
        return self.client.get(reverse(f'social:{name}'))

    def test_pages_render_with_their_template_and_noindex(self):
        for name, template in PAGES:
            with self.subTest(name):
                response = self.get(name)
                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, template)
                self.assertContains(response, NOINDEX, count=1)

    def test_active_handle_shown_inactive_hidden_on_a_and_c(self):
        for name in ('concept_a', 'concept_c'):
            with self.subTest(name):
                response = self.get(name)
                self.assertContains(response, '@shownhandle')
                self.assertNotContains(response, '@hiddenhandle')
                self.assertNotContains(response, 'hiddenhandle')

    def test_b_renders_primary_link_once_with_primary_class(self):
        response = self.get('concept_b')
        self.assertContains(response, 'soc-b-link--primary', count=1)
        self.assertContains(response, 'Reserve a Table', count=1)
        self.assertContains(response, 'Full Menu')

    def test_b_is_standalone(self):
        response = self.get('concept_b')
        self.assertTemplateNotUsed(response, 'base.html')
        self.assertContains(response, 'aria-label="Instagram"')

    def test_b_shows_open_or_closed_from_the_hours(self):
        self.assertContains(self.get('concept_b'), 'soc-b-status')
        text = self.get('concept_b').content.decode()
        self.assertTrue('Open now · until' in text or 'Closed' in text)

    def test_a_includes_the_working_subscribe_form(self):
        response = self.get('concept_a')
        self.assertContains(response, 'data-subscribe-widget')
        self.assertContains(response, reverse('members:subscribe'))

    def test_a_intro_falls_back_without_content_group(self):
        self.assertContains(self.get('concept_a'), 'Our kitchen, our bar, our North Shore')

    def test_c_lists_next_three_active_events(self):
        today = timezone.localdate()
        for offset, label in [(1, 'Trivia night'), (2, 'Live music'), (3, 'Watch party'), (4, 'Fourth event')]:
            EventDay.objects.create(date=today + datetime.timedelta(days=offset), event_type='other', label=label)
        EventDay.objects.create(
            date=today + datetime.timedelta(days=1), event_type='other', label='Cancelled thing', is_active=False
        )
        EventDay.objects.create(date=today - datetime.timedelta(days=1), event_type='other', label='Yesterday thing')
        response = self.get('concept_c')
        for label in ('Trivia night', 'Live music', 'Watch party'):
            self.assertContains(response, label)
        for label in ('Fourth event', 'Cancelled thing', 'Yesterday thing'):
            self.assertNotContains(response, label)

    def add_post(self, url, **kwargs):
        from apps.social.models import SocialPost
        from apps.social.post_links import parse_post_url

        parsed = parse_post_url(url)
        return SocialPost.objects.create(
            url=parsed.url, platform=parsed.platform, post_id=parsed.post_id, kind=parsed.kind, **kwargs
        )

    def test_a_and_c_show_placeholders_while_the_list_is_empty(self):
        for name in ('concept_a', 'concept_c'):
            with self.subTest(name):
                response = self.get(name)
                self.assertContains(response, PLACEHOLDER_GRID[name])
                self.assertNotContains(response, 'soc-embeds')
                self.assertNotContains(response, 'embed.js')

    def test_a_and_c_embed_each_platform_with_its_script_once(self):
        self.add_post('https://www.instagram.com/p/AAA111/')
        self.add_post('https://www.instagram.com/reel/BBB222/')
        self.add_post('https://www.facebook.com/sohopgh/posts/pfbid0abc')
        self.add_post('https://www.facebook.com/reel/555')
        self.add_post('https://www.tiktok.com/@soho.pgh/video/7312345678901234567')
        self.add_post('https://x.com/SohoPgh/status/1234567890')
        for name in ('concept_a', 'concept_c'):
            with self.subTest(name):
                html = self.get(name).content.decode()
                self.assertNotIn(PLACEHOLDER_GRID[name], html)
                self.assertIn('data-instgrm-permalink="https://www.instagram.com/reel/BBB222/', html)
                self.assertIn(
                    'plugins/post.php?href=https%3A%2F%2Fwww.facebook.com%2Fsohopgh%2Fposts%2Fpfbid0abc', html
                )
                self.assertIn('plugins/video.php?href=https%3A%2F%2Fwww.facebook.com%2Freel%2F555', html)
                self.assertIn('data-video-id="7312345678901234567"', html)
                self.assertIn('class="twitter-tweet', html)
                for script in (
                    'https://www.instagram.com/embed.js',
                    'https://www.tiktok.com/embed.js',
                    'https://platform.twitter.com/widgets.js',
                ):
                    self.assertEqual(html.count(script), 1, script)
                for platform in ('Instagram', 'Facebook', 'TikTok', 'X'):
                    self.assertIn(f'View this post on {platform}', html)  # no-JavaScript fallback
        self.assertNotContains(self.get('concept_b'), 'soc-embed')

    def test_only_the_newest_six_active_posts_and_only_their_scripts(self):
        oldest = self.add_post('https://www.instagram.com/p/OLD/')
        for n in range(1, 7):
            self.add_post(f'https://x.com/SohoPgh/status/{n}')
        hidden = self.add_post('https://www.tiktok.com/@soho.pgh/video/999', is_active=False)
        html = self.get('concept_a').content.decode()
        self.assertEqual(html.count('class="twitter-tweet'), 6)
        self.assertNotIn(oldest.url, html)
        self.assertNotIn(hidden.post_id, html)
        self.assertNotIn('instagram.com/embed.js', html)
        self.assertNotIn('tiktok.com/embed.js', html)

    def test_no_colour_values_in_page_templates(self):
        from pathlib import Path

        folder = Path(__file__).resolve().parents[1] / 'templates' / 'social'
        for path in folder.glob('concept_*.html'):
            text = path.read_text()
            for bad in ('background-color', 'color:', 'var(--color-', '#F4EFE6', '#7A2E2A', '#1C1A17'):
                self.assertNotIn(bad, text, f'{path.name} contains {bad}')

    def test_not_in_site_navigation(self):
        html = self.client.get(reverse('core:home')).content.decode()
        self.assertNotIn('/social/', html)
