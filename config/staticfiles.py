"""
Static files setup.

Tailwind is built only on dev machines (npm run build → static/dist/output.css,
committed to git). Production never runs Tailwind: collectstatic copies the
committed files into staticfiles/ and nginx serves them from there.
"""

from django.contrib.staticfiles.apps import StaticFilesConfig as BaseStaticFilesConfig
from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class StaticFilesConfig(BaseStaticFilesConfig):
    """Keeps the Tailwind source (static/src/) out of collectstatic."""

    ignore_patterns = BaseStaticFilesConfig.ignore_patterns + ['src/*']


class HashedStaticFilesStorage(ManifestStaticFilesStorage):
    """
    Production storage: collectstatic writes content-hashed copies
    (output.3f9a1c.css) and {% static %} links to them, so browsers fetch
    new CSS/JS after every deploy without manual cache-busting.

    Strict (standards-alignment S4): a {% static %} path that isn't in the
    manifest raises instead of quietly serving an unhashed name, and
    apps/core/tests/test_static_references.py checks every template's
    {% static %} paths exist, so a typo fails the tests rather than the page.
    """

    manifest_strict = True
