"""
Redirects from the old GoDaddy site's addresses (its sitemap.website.xml, saved in docs/plans/old-site-urls.txt)
to the new pages, so bookmarks and search results keep working after the cutover (production cutover plan, phase 1,
step 7; targets chosen by James 2026-12-08). All are 301s except those in TEMPORARY_REDIRECTS. In config because the
targets span apps.
"""

from django.http import HttpResponsePermanentRedirect, HttpResponseRedirect
from django.urls import re_path, reverse

from apps.menu.models import Menu


def _dessert():
    # Desserts are the Sweet Street menu; when it isn't showing, the food menu rather than a 404.
    sweet_street = Menu.objects.filter(slug='sweet-street', is_active=True).first()
    if sweet_street and sweet_street.is_currently_active:
        return reverse('menu:menu_detail', args=[sweet_street.slug])
    return reverse('menu:full') + '?type=food'


# Old path (no slashes) → the new address, or a function that works it out.
OLD_SITE_REDIRECTS = {
    'home': lambda: reverse('core:home'),
    'about-soho': lambda: reverse('core:about'),
    'food': lambda: reverse('menu:full') + '?type=food',
    'drinks-1': lambda: reverse('menu:full') + '?type=drinks',
    'dessert': _dessert,
    'gallery': lambda: reverse('media:gallery'),
    'private-events': lambda: reverse('core:home'),  # the event inquiry button is on the home page
    'jobs': lambda: reverse('core:about') + '#contact',  # no jobs page; people can still get in touch
}


# 302, not 301: the target changes with Sweet Street, and browsers and search engines remember a 301's answer
# (James 2026-12-08).
TEMPORARY_REDIRECTS = {'dessert'}


def old_site_redirect(request, old_path):
    response_class = HttpResponseRedirect if old_path in TEMPORARY_REDIRECTS else HttpResponsePermanentRedirect
    return response_class(OLD_SITE_REDIRECTS[old_path]())


# Added after every real route, so a new page always wins (e.g. /gallery/ is the gallery; /gallery redirects).
urlpatterns = [
    re_path(rf'^{path}/?$', old_site_redirect, {'old_path': path}, name=f'old_site_{path.replace("-", "_")}')
    for path in OLD_SITE_REDIRECTS
]
