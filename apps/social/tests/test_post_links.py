from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.social.forms import SocialPostForm
from apps.social.models import SocialPost
from apps.social.post_links import parse_post_url


class ParsePostUrlTests(SimpleTestCase):
    def test_accepts_and_cleans_each_platform(self):
        cases = [
            (
                'https://www.instagram.com/p/Dgf2aa6DX22/?igsh=abc',
                'instagram',
                'https://www.instagram.com/p/Dgf2aa6DX22/',
                'Dgf2aa6DX22',
                'post',
            ),
            (
                'instagram.com/reel/Cx9-ab_1/',
                'instagram',
                'https://www.instagram.com/reel/Cx9-ab_1/',
                'Cx9-ab_1',
                'post',
            ),
            (
                'https://www.instagram.com/sohopittsburgh/p/Dgf2aa6DX22',
                'instagram',
                'https://www.instagram.com/p/Dgf2aa6DX22/',
                'Dgf2aa6DX22',
                'post',
            ),
            (
                'https://www.facebook.com/sohopgh/posts/pfbid02abc?__cft__=x',
                'facebook',
                'https://www.facebook.com/sohopgh/posts/pfbid02abc',
                'pfbid02abc',
                'post',
            ),
            (
                'https://m.facebook.com/permalink.php?story_fbid=123&id=456',
                'facebook',
                'https://www.facebook.com/permalink.php?story_fbid=123&id=456',
                '123',
                'post',
            ),
            (
                'https://www.facebook.com/photo/?fbid=789&set=a.1',
                'facebook',
                'https://www.facebook.com/photo/?fbid=789',
                '789',
                'post',
            ),
            (
                'https://www.facebook.com/sohopgh/videos/1234567/',
                'facebook',
                'https://www.facebook.com/sohopgh/videos/1234567',
                '1234567',
                'video',
            ),
            ('https://www.facebook.com/reel/555', 'facebook', 'https://www.facebook.com/reel/555', '555', 'video'),
            (
                'https://www.facebook.com/watch/?v=999',
                'facebook',
                'https://www.facebook.com/watch/?v=999',
                '999',
                'video',
            ),
            (
                'https://www.tiktok.com/@soho.pgh/video/7312345678901234567?is_from_webapp=1',
                'tiktok',
                'https://www.tiktok.com/@soho.pgh/video/7312345678901234567',
                '7312345678901234567',
                'post',
            ),
            (
                'https://twitter.com/SohoPgh/status/1234567890?s=20',
                'x',
                'https://x.com/SohoPgh/status/1234567890',
                '1234567890',
                'post',
            ),
            (
                '  https://x.com/SohoPgh/status/1234567890  ',
                'x',
                'https://x.com/SohoPgh/status/1234567890',
                '1234567890',
                'post',
            ),
        ]
        for text, platform, url, post_id, kind in cases:
            with self.subTest(text=text):
                parsed = parse_post_url(text)
                self.assertEqual(
                    (parsed.platform, parsed.url, parsed.post_id, parsed.kind), (platform, url, post_id, kind)
                )

    def test_refuses_share_and_short_links_with_the_copy_hint(self):
        for text in (
            'https://vm.tiktok.com/ZMabc123/',
            'https://t.co/abc',
            'https://fb.watch/abc/',
            'https://www.facebook.com/share/p/1AbCdE/',
            'https://instagr.am/p/abc/',
        ):
            with (
                self.subTest(text=text),
                self.assertRaisesMessage(ValidationError, 'copy the link from the address bar'),
            ):
                parse_post_url(text)

    def test_refuses_profiles_other_sites_and_junk(self):
        for text in (
            'https://www.instagram.com/sohopittsburgh/',
            'https://www.facebook.com/sohopgh',
            'https://www.tiktok.com/@soho.pgh',
            'https://x.com/SohoPgh',
            'https://www.youtube.com/watch?v=abc',
            'not a link',
            '',
            'javascript:alert(1)',
        ):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                parse_post_url(text)


def add(url, **kwargs):
    parsed = parse_post_url(url)
    return SocialPost.objects.create(url=parsed.url, platform=parsed.platform, post_id=parsed.post_id, **kwargs)


class SocialPostTests(TestCase):
    def test_shown_is_the_newest_six_active_newest_first(self):
        posts = [add(f'https://x.com/SohoPgh/status/{n}') for n in range(1, 9)]
        posts[7].is_active = False
        posts[7].save()
        self.assertEqual([p.post_id for p in SocialPost.shown()], ['7', '6', '5', '4', '3', '2'])
        self.assertEqual([p.post_id for p in SocialPost.objects.all()][:2], ['1', '2'])  # the list: oldest first

    def test_form_fills_platform_and_refuses_duplicates(self):
        form = SocialPostForm({'url': 'https://www.facebook.com/reel/555?mibextid=x'})
        self.assertTrue(form.is_valid(), form.errors)
        post = form.save()
        self.assertEqual((post.platform, post.post_id, post.kind), ('facebook', '555', 'video'))
        again = SocialPostForm({'url': 'facebook.com/reel/555'})
        self.assertFalse(again.is_valid())
        self.assertIn('already in the list', again.errors['url'][0])

    def test_seed_adds_the_first_post_only_into_an_empty_list(self):
        call_command('seed_social', stdout=StringIO())
        self.assertEqual(SocialPost.objects.get().url, 'https://www.instagram.com/p/Dgf2aa6DX22/')
        SocialPost.objects.all().delete()
        add('https://x.com/SohoPgh/status/1')
        call_command('seed_social', stdout=StringIO())
        self.assertEqual(SocialPost.objects.count(), 1)
