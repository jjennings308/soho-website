"""Every {% static %} path in a template exists (standards-alignment S4).

Production's manifest storage is strict, so a {% static %} path that doesn't exist is a 500 on that page. This
test finds the typo first. Commented-out template code is ignored; paths built from variables can't be checked."""

import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase

BASE = Path(settings.BASE_DIR)
COMMENTS = re.compile(r'\{% comment %\}.*?\{% endcomment %\}|\{#.*?#\}', re.S)
STATIC = re.compile(r"""\{%\s*static\s+(['"])([^'"]+)\1""")


class StaticReferencesTests(SimpleTestCase):
    def test_every_static_path_exists(self):
        missing = []
        for path in sorted([*BASE.glob('templates/**/*.html'), *BASE.glob('apps/*/templates/**/*.html')]):
            text = COMMENTS.sub('', path.read_text(encoding='utf-8'))
            for _quote, name in STATIC.findall(text):
                if not finders.find(name):
                    missing.append(f'{path.relative_to(BASE)}: {name}')
        self.assertEqual(missing, [], 'these {% static %} paths would be a 500 in production')
