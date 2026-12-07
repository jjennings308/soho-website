from django.urls import reverse

from apps.social.models import SocialPost
from apps.social.post_links import parse_post_url

from .test_permissions import TierTestCase

URL = reverse('staff:social_posts')


def add(url, **kwargs):
    parsed = parse_post_url(url)
    return SocialPost.objects.create(url=parsed.url, platform=parsed.platform, post_id=parsed.post_id, **kwargs)


class SocialPostsPageTests(TierTestCase):
    def setUp(self):
        self.client.force_login(self.tier1())

    def test_read_only_staff_are_refused(self):
        self.client.force_login(self.tier2())
        self.assertEqual(self.client.get(URL).status_code, 403)
        self.assertEqual(self.client.post(URL, {'action': 'add', 'url': 'https://x.com/a/status/1'}).status_code, 403)
        self.assertFalse(SocialPost.objects.exists())

    def test_add_goes_to_the_bottom(self):
        add('https://x.com/SohoPgh/status/1')
        response = self.client.post(URL, {'action': 'add', 'url': 'https://www.instagram.com/p/ABC123/?igsh=x'})
        self.assertRedirects(response, URL, fetch_redirect_response=False)
        self.assertEqual(list(SocialPost.objects.values_list('post_id', flat=True)), ['1', 'ABC123'])
        self.assertContains(self.client.get(URL), 'Instagram post added')

    def test_bad_link_shows_the_error_and_saves_nothing(self):
        response = self.client.post(URL, {'action': 'add', 'url': 'https://vm.tiktok.com/ZMabc/'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'copy the link from the address bar')
        self.assertContains(response, 'value="https://vm.tiktok.com/ZMabc/"')
        self.assertFalse(SocialPost.objects.exists())

    def test_shown_and_not_shown_marks(self):
        for n in range(1, 8):
            add(f'https://x.com/SohoPgh/status/{n}')
        html = self.client.get(URL).content.decode()
        self.assertEqual(html.count('>Shown</span>'), 6)
        self.assertEqual(html.count('>Not shown</span>'), 1)

    def test_hide_show_and_remove(self):
        post = add('https://x.com/SohoPgh/status/1')
        self.client.post(URL, {'action': 'hide', 'pk': post.pk})
        post.refresh_from_db()
        self.assertFalse(post.is_active)
        self.client.post(URL, {'action': 'show', 'pk': post.pk})
        post.refresh_from_db()
        self.assertTrue(post.is_active)
        other = add('https://x.com/SohoPgh/status/2')
        self.assertRedirects(self.client.post(URL, {'action': 'remove', 'pk': post.pk}), URL)
        self.assertEqual(list(SocialPost.objects.all()), [other])

    def test_unknown_post_is_404(self):
        self.assertEqual(self.client.post(URL, {'action': 'hide', 'pk': 'abc'}).status_code, 404)
        self.assertEqual(self.client.post(URL, {'action': 'hide', 'pk': '999'}).status_code, 404)

    def test_in_the_content_nav_for_managers(self):
        self.assertContains(self.client.get(reverse('staff:dashboard')), f'href="{URL}"')
