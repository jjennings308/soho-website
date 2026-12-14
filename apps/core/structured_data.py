"""
The JSON-LD for every public page: the restaurant (schema.org Restaurant) and its website, which names who built it.
The restaurant's own links are built from settings.SITE_URL, never a hard-coded host (production cutover plan,
phase 1, 2026-12-08).
"""

import json

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.safestring import mark_safe

# Facts not yet kept in Site settings; moving them there is a separate change.
RESTAURANT_FACTS = {
    'name': 'SOHO Pittsburgh',
    'telephone': '+1-412-321-7646',
    'priceRange': '$$',
    'servesCuisine': ['American', 'Gastro Pub', 'Pizza'],
    'address': {
        '@type': 'PostalAddress',
        'streetAddress': '203 Federal St',
        'addressLocality': 'Pittsburgh',
        'addressRegion': 'PA',
        'postalCode': '15212',
        'addressCountry': 'US',
    },
    'geo': {'@type': 'GeoCoordinates', 'latitude': 40.447477, 'longitude': -80.005112},
    'areaServed': {'@type': 'Place', 'name': 'North Shore, Pittsburgh'},
}

# Who built the website (James, 2026-12-14). The @id is the one tazcomputer.com's own JSON-LD uses, so both sites
# describe one company. TAZ Holdings owns TAZ Computer, not the restaurant: never put it on the Restaurant.
BUILDER = {
    '@type': 'Organization',
    '@id': 'https://tazcomputer.com/#business',
    'name': 'TAZ Computer',
    'url': 'https://tazcomputer.com',
    'parentOrganization': {'@type': 'Organization', 'name': 'TAZ Holdings'},
}


def absolute_url(path):
    """SITE_URL + a site path ('/menu/'); a full address is returned as it is."""
    if path.startswith(('http://', 'https://')):
        return path
    return f'{settings.SITE_URL}{path}'


def restaurant_data(site_settings, opening_week):
    logo = site_settings.logo.url if site_settings and site_settings.logo else static('img/logo.webp')
    data = {
        '@type': 'Restaurant',
        '@id': absolute_url('/#restaurant'),
        'name': RESTAURANT_FACTS['name'],
        'image': absolute_url(logo),
        'url': absolute_url('/'),
        'menu': absolute_url(reverse('menu:full')),
        **{k: v for k, v in RESTAURANT_FACTS.items() if k != 'name'},
        'openingHoursSpecification': opening_week.schema if opening_week else [],
    }
    same_as = (
        [url for url in (site_settings.facebook_url, site_settings.instagram_url) if url] if site_settings else []
    )
    if same_as:
        data['sameAs'] = same_as
    website = {
        '@type': 'WebSite',
        '@id': absolute_url('/#website'),
        'name': RESTAURANT_FACTS['name'],
        'url': absolute_url('/'),
        'publisher': {'@id': data['@id']},
        'creator': BUILDER,
    }
    return {'@context': 'https://schema.org', '@graph': [data, website]}


def script_json(data):
    """JSON safe inside a <script> element."""
    text = json.dumps(data, indent=2)
    return mark_safe(text.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026'))
