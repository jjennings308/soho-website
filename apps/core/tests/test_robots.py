"""robots.txt from settings (production cutover plan, phase 1, step 4)."""

from django.test import TestCase, override_settings


class RobotsTxtTests(TestCase):
    @override_settings(SITE_URL='https://sohopittsburgh.com', STAGING=False)
    def test_production_blocks_private_areas_and_points_at_the_sitemap(self):
        response = self.client.get('/robots.txt')
        self.assertEqual(response['Content-Type'], 'text/plain; charset=utf-8')
        self.assertEqual(
            response.content.decode(),
            'User-agent: *\n'
            'Disallow: /staff/\n'
            'Disallow: /admin/\n'
            'Disallow: /menu/api/\n'
            '\n'
            'Sitemap: https://sohopittsburgh.com/sitemap.xml\n',
        )

    @override_settings(SITE_URL='https://soho.tazcomputer.com', STAGING=True)
    def test_staging_disallows_everything(self):
        self.assertEqual(self.client.get('/robots.txt').content.decode(), 'User-agent: *\nDisallow: /\n')
