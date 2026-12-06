#!/usr/bin/env python
"""Check that SoHo's apps only depend down the layer table in AGENTS.project.md (plan S8).

    python scripts/check_layers.py            # imports only (no Django needed)
    DJANGO_SETTINGS_MODULE=config.settings.dev python scripts/check_layers.py --models   # foreign keys too

apps/core/tests/test_layers.py runs both checks, so `manage.py test` fails on a violation.

What counts as a violation:
* an import of a higher layer's app, or of a same-layer app SAME_LAYER_ALLOWED doesn't list;
* a foreign key, one-to-one or many-to-many field pointing to a model in a higher layer (a string reference such as
  'media.MediaItem' doesn't show up as an import, but it ties the lower app's migrations to the higher one);
* a local app imported without the apps. prefix, or a Django app directory outside apps/ or missing from LAYERS;
* the concrete User imported (use settings.AUTH_USER_MODEL or get_user_model()).

KNOWN_EXCEPTIONS lists today's violations, each with the reason and the plan step that removes it
(docs/plans/layers.md). The check fails on anything not listed, and on a listed exception that no longer happens, so
the list only shrinks. Keep LAYERS, SAME_LAYER_ALLOWED and KNOWN_EXCEPTIONS in step with AGENTS.project.md.

Ported from ShareBucketList's scripts/check_layers.py (2026-12-06); the foreign-key check and the exception list are
SoHo's additions.
"""

import ast
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
APPS_PACKAGE = 'apps'
ROOT_APPS_ALLOWED = {'config'}

LAYERS = {
    'core': 0,  # base models, site settings, colour schemes, shared helpers
    'members': 1,  # members and the newsletter
    'media': 2,  # the media library (MediaItem.member points down to members)
    'content': 2,  # editable copy: ContentGroup / ContentSlot / ContentBlock
    'events': 3,  # event days and the events calendar
    'menu': 3,  # menus, categories, items, options
    'social': 4,  # social landing pages
    'staff': 5,  # the staff portal: may depend on anything
}

# Same-layer dependencies the table allows (from -> to).
SAME_LAYER_ALLOWED = {
    ('menu', 'events'),  # the menu reads event days to pick game-day mode
}

# Today's violations: (file or "app.Model.field", target app) -> why, and which plan step removes it.
_CORE_SITE = 'core still holds site-level pages, banners and popups; layers plan step 2 moves them to a top-layer app'
_IMPORTER = "events reuses menu's CSV importer framework; layers plan step 1 moves the framework to core"
_STAFF_GROUP = 'test logs in a staff manager by the group name; layers plan step 3 moves the name to core'
KNOWN_EXCEPTIONS = {
    ('apps/core/context_processors.py', 'menu'): _CORE_SITE,
    ('apps/core/utils.py', 'content'): _CORE_SITE,
    ('apps/core/views.py', 'content'): _CORE_SITE,
    ('apps/core/views.py', 'menu'): _CORE_SITE,
    ('apps/core/tests/test_home_action_bar.py', 'menu'): _CORE_SITE,
    ('apps/core/tests/test_home_promo_grid.py', 'menu'): _CORE_SITE,
    ('apps/core/tests/test_home_promo_images.py', 'media'): _CORE_SITE,
    ('apps/core/tests/test_home_promo_images.py', 'menu'): _CORE_SITE,
    ('apps/core/tests/test_opening_hours.py', 'content'): _CORE_SITE,
    ('apps/core/tests/test_opening_hours.py', 'staff'): _STAFF_GROUP,
    ('apps/core/tests/test_spam.py', 'staff'): _STAFF_GROUP,
    ('apps/events/importers.py', 'menu'): _IMPORTER,
    ('apps/events/tests/test_importers.py', 'menu'): _IMPORTER,
    ('apps/events/tests/test_importers.py', 'staff'): _STAFF_GROUP,
    ('apps/members/tests/test_newsletter.py', 'staff'): _STAFF_GROUP,
    ('core.Banner.content_group', 'content'): _CORE_SITE,
    ('core.BannerImage.media_item', 'media'): _CORE_SITE,
    ('core.PanelSide.content_group', 'content'): _CORE_SITE,
    ('core.PanelSide.image', 'media'): _CORE_SITE,
    ('core.SitePopup.image', 'media'): _CORE_SITE,
}

TOP_LAYER = max(LAYERS.values())
SKIP_DIRS = {'migrations', '__pycache__'}


def depends_badly(source, target):
    """The problem with ``source`` depending on ``target`` (both local apps), or None when it's allowed."""
    if source == target or target not in LAYERS or source not in LAYERS:
        return None
    src, dst = LAYERS[source], LAYERS[target]
    if dst > src:
        return f'layer {src} ({source}) depends on {target} (layer {dst})'
    if dst == src and src != TOP_LAYER and (source, target) not in SAME_LAYER_ALLOWED:
        return f'same-layer dependency {source} -> {target} is not in SAME_LAYER_ALLOWED'
    return None


def iter_imports(path):
    """(lineno, module, names) for each absolute import in a file."""
    tree = ast.parse(path.read_text(), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name, []
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module, [alias.name for alias in node.names]


def check_import(app, module, names):
    """(target app or None, messages) for one import in ``app``."""
    parts = module.split('.')
    if parts[0] in LAYERS:
        return parts[0], [f"imports local app as '{module}'; use 'apps.{module}'"]
    if module == 'django.contrib.auth.models' and 'User' in names:
        return None, ['imports the concrete User; use settings.AUTH_USER_MODEL or get_user_model()']
    if parts[0] != APPS_PACKAGE or len(parts) < 2:
        return None, []
    problem = depends_badly(app, parts[1])
    return parts[1], [problem] if problem else []


def check_layout(base_dir):
    """App directories must live under apps/ and be listed in LAYERS."""
    problems = []
    for apps_py in sorted(base_dir.glob('*/apps.py')):
        if apps_py.parent.name not in ROOT_APPS_ALLOWED:
            problems.append(f'{apps_py.parent.name}/: Django app at the repo root; move it under {APPS_PACKAGE}/')
    for apps_py in sorted((base_dir / APPS_PACKAGE).glob('*/apps.py')):
        if apps_py.parent.name not in LAYERS:
            problems.append(f'{APPS_PACKAGE}/{apps_py.parent.name}/: app has no entry in LAYERS')
    return problems


def import_violations(base_dir=BASE_DIR):
    """{(file, target): [messages]} for every import that breaks the table, listed or not."""
    found = {}
    for app in LAYERS:
        app_dir = base_dir / APPS_PACKAGE / app
        if not app_dir.is_dir():
            continue
        for path in sorted(app_dir.rglob('*.py')):
            if SKIP_DIRS.intersection(path.relative_to(app_dir).parts):
                continue
            relative = path.relative_to(base_dir).as_posix()
            for lineno, module, names in iter_imports(path):
                target, messages = check_import(app, module, names)
                for message in messages:
                    found.setdefault((relative, target), []).append(f'{relative}:{lineno}: {message}')
    return found


def model_violations():
    """{("app.Model.field", target): [messages]} for relations pointing up the table. Needs Django set up."""
    from django.apps import apps

    found = {}
    for model in apps.get_models():
        source = model._meta.app_label
        if source not in LAYERS:
            continue
        for field in model._meta.get_fields():
            if not (field.is_relation and field.concrete and field.related_model):
                continue
            target = field.related_model._meta.app_label
            problem = depends_badly(source, target)
            if problem:
                key = f'{source}.{model.__name__}.{field.name}'
                found[(key, target)] = [f'{key} -> {target}.{field.related_model.__name__}: {problem}']
    return found


def find_violations(base_dir=BASE_DIR, models=False):
    """Every problem not covered by KNOWN_EXCEPTIONS, plus listed exceptions that no longer happen."""
    problems = list(check_layout(base_dir))
    found = import_violations(base_dir)
    if models:
        found.update(model_violations())
    for key, messages in sorted(found.items(), key=lambda item: (str(item[0][0]), str(item[0][1]))):
        if key not in KNOWN_EXCEPTIONS:
            problems.extend(messages)
    checked = {key for key in KNOWN_EXCEPTIONS if models or '/' in key[0]}
    for key in sorted(checked - set(found)):
        problems.append(f'KNOWN_EXCEPTIONS lists {key[0]} -> {key[1]}, which no longer happens: remove the entry')
    return problems


def main(argv):
    models = '--models' in argv
    if models:
        import django

        sys.path.insert(0, str(BASE_DIR))
        django.setup()
    problems = find_violations(models=models)
    for line in problems:
        print(line)
    if problems:
        print(f"\n{len(problems)} layer problem(s). See 'Dependency layers' in AGENTS.project.md.")
        return 1
    print(f'No new layer violations ({len(KNOWN_EXCEPTIONS)} known exceptions; docs/plans/layers.md).')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
