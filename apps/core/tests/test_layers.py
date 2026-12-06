"""The dependency layers in AGENTS.project.md hold (plan S8): scripts/check_layers.py, imports and foreign keys."""

import importlib.util
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


def load_check_layers():
    path = Path(settings.BASE_DIR) / 'scripts' / 'check_layers.py'
    spec = importlib.util.spec_from_file_location('check_layers', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DependencyLayerTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.layers = load_check_layers()

    def test_no_new_layer_violations(self):
        problems = self.layers.find_violations(models=True)
        self.assertEqual(problems, [], '\n' + '\n'.join(problems))

    def test_every_app_has_a_layer(self):
        apps_dir = Path(settings.BASE_DIR) / 'apps'
        names = {path.parent.name for path in apps_dir.glob('*/apps.py')}
        self.assertEqual(names, set(self.layers.LAYERS))

    def test_flags_an_upward_import(self):
        _target, messages = self.layers.check_import('core', 'apps.staff.permissions', ['MANAGER_GROUP'])
        self.assertTrue(messages)

    def test_allows_down_and_listed_same_layer_imports(self):
        self.assertEqual(self.layers.check_import('staff', 'apps.menu.models', ['Menu'])[1], [])
        self.assertEqual(self.layers.check_import('menu', 'apps.events.models', ['EventDay'])[1], [])
        self.assertTrue(self.layers.check_import('events', 'apps.menu.models', ['Menu'])[1])  # not listed

    def test_flags_unprefixed_imports_and_the_concrete_user(self):
        self.assertTrue(self.layers.check_import('menu', 'core.models', ['SiteSettings'])[1])
        self.assertTrue(self.layers.check_import('menu', 'django.contrib.auth.models', ['User'])[1])
        self.assertEqual(self.layers.check_import('menu', 'django.contrib.auth.models', ['Group'])[1], [])

    def test_flags_app_directories_outside_apps_or_the_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for relative in ['config/apps.py', 'stray/apps.py', 'apps/core/apps.py', 'apps/newapp/apps.py']:
                (root / relative).parent.mkdir(parents=True, exist_ok=True)
                (root / relative).write_text('')
            problems = self.layers.check_layout(root)
        self.assertEqual(len(problems), 2, problems)

    def test_known_exceptions_explain_themselves(self):
        for key, reason in self.layers.KNOWN_EXCEPTIONS.items():
            self.assertIn('layers plan step', reason, key)
