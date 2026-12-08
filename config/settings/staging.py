"""
Staging settings: soho.tazcomputer.com, a copy of production for client QA (production cutover plan, phase 1).

Production's settings and checks (SITE_URL, ALLOWED_HOSTS, SECRET_KEY…) from its own .env, plus:
- STAGING = True: the staging banner, robots.txt Disallow: /, no analytics;
- real mail through staging's own SMTP2GO user, every recipient replaced by STAGING_EMAIL_REDIRECT_TO (required);
- X-Robots-Tag: noindex on every response; a short HSTS without preload; an in-memory alerts cache.
"""

from django.core.exceptions import ImproperlyConfigured

from .prod import *

STAGING = True

EMAIL_BACKEND = 'apps.core.mail_backends.RedirectSMTPBackend'
STAGING_EMAIL_REDIRECT_TO = config('STAGING_EMAIL_REDIRECT_TO', default='').strip()
if '@' not in STAGING_EMAIL_REDIRECT_TO:
    raise ImproperlyConfigured(
        'Staging needs STAGING_EMAIL_REDIRECT_TO in .env: the one address all its mail goes to.'
    )

MIDDLEWARE = [*MIDDLEWARE, 'apps.core.middleware.NoIndexMiddleware']

# A mistake here shouldn't pin browsers to https for a year, and staging never goes on the browsers' preload list.
# (Subdomains stay included: that only covers *.soho.tazcomputer.com, of which there are none.)
SECURE_HSTS_SECONDS = 3600
SECURE_HSTS_PRELOAD = False
SILENCED_SYSTEM_CHECKS = [*SILENCED_SYSTEM_CHECKS, 'security.W021']  # the warning about the line above

# One worker on staging: count repeat error emails in memory, not in a /tmp file another service may own.
CACHES['alerts'] = {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'soho-staging-alerts'}
