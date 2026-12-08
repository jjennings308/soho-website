"""
Host and address helpers for the settings files (production cutover plan, phase 1, 2026-12-08).

Kept free of Django settings so the settings files can import them and the tests can call them directly.
"""

from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.http.request import validate_host


def comma_list(value):
    """'a.com, b.com,' → ['a.com', 'b.com']."""
    return [part.strip() for part in value.split(',') if part.strip()]


def https_origins(hosts):
    """CSRF trusted origins for these ALLOWED_HOSTS: https://<host>. Wildcards and leading-dot (subdomain) entries
    are skipped; list those in CSRF_TRUSTED_ORIGINS yourself if they ever need it."""
    return [f'https://{host}' for host in hosts if '*' not in host and not host.startswith('.')]


def checked_site_url(site_url, allowed_hosts):
    """The production SITE_URL without a trailing slash; refuses a missing or http:// address, one with a path, or
    one whose host isn't in ALLOWED_HOSTS (a mismatch would put the wrong address in canonical and sitemap links)."""
    site_url = (site_url or '').strip().rstrip('/')
    parts = urlsplit(site_url)
    if parts.scheme != 'https' or not parts.hostname:
        raise ImproperlyConfigured(
            f'SITE_URL must be an https:// address, e.g. https://sohopittsburgh.com (got "{site_url}").'
        )
    if parts.path or parts.query or parts.fragment:
        raise ImproperlyConfigured(f'SITE_URL must be just the address, with no path (got "{site_url}").')
    if not validate_host(parts.hostname, allowed_hosts):
        raise ImproperlyConfigured(f'SITE_URL\'s host "{parts.hostname}" is not in ALLOWED_HOSTS.')
    return site_url
