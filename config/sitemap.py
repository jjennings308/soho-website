"""
/sitemap.xml: the public pages, with absolute links from settings.SITE_URL (production cutover plan, phase 1).

Our own small view rather than django.contrib.sitemaps, which takes its host from the request or the sites framework.
It lives in config (outside the layer table) because it lists pages from several apps. No lastmod: pages don't record
when they were edited, and a wrong date is worse than none.
"""

from xml.sax.saxutils import escape

from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse

from apps.menu.models import Menu

# Public pages, by URL name. Left out on purpose: social concept pages (review only, noindex), members token pages,
# the staff portal, the menu item API, /healthz/ and /contact/ (a redirect to
# /about/#contact).
PAGES = [
    'core:home',
    'menu:full',
    'menu:promotions',
    'menu:event_day_menu',
    'menu:weekly_specials',
    'events:calendar',
    'media:gallery',
    'core:about',
    'core:online_delivery',
    'core:reviews',
    'core:privacy',
    'core:terms',
    'core:accessibility',
]


def sitemap_paths():
    paths = [reverse(name) for name in PAGES]
    # Each menu's own page, when it shows (menu_detail 404s on a menu that isn't currently active).
    for menu in Menu.objects.filter(is_active=True).order_by('slug'):
        if menu.is_currently_active:
            paths.append(reverse('menu:menu_detail', args=[menu.slug]))
    return list(dict.fromkeys(paths))


def sitemap_xml(request):
    urls = ''.join(f'  <url><loc>{escape(settings.SITE_URL + path)}</loc></url>\n' for path in sitemap_paths())
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f'{urls}'
        '</urlset>\n'
    )
    return HttpResponse(body, content_type='application/xml; charset=utf-8')
