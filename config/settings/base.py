"""
Django settings for restaurant project.
Base settings shared across all environments.
"""

from pathlib import Path

from decouple import config

# Build paths inside the project like this: BASE_DIR / 'subdir'.
# decouple's config() reads BASE_DIR/.env (and real environment variables).
BASE_DIR = Path(__file__).resolve().parent.parent.parent

with open(BASE_DIR / 'VERSION') as f:
    VERSION = f.read().strip()

# SECURITY WARNING: keep the secret key used in production secret!
# The default is for local development only; prod.py requires a real key.
SECRET_KEY = config('SECRET_KEY', default='django-insecure-change-this-in-production')

# The site's public address, no trailing slash: absolute links (canonical, sitemap, JSON-LD, social tags) are built
# from it, never from a hard-coded host (production cutover plan, phase 1). prod.py requires and checks it.
SITE_URL = config('SITE_URL', default='http://localhost:8000').strip().rstrip('/')
# True only in config/settings/staging.py: the staging banner, robots Disallow and the like.
STAGING = False

# Umami analytics: the script renders only when UMAMI_WEBSITE_ID is set and STAGING is off, so dev machines and staging
# never report (production cutover plan, phase 1). Production's .env sets the ID.
UMAMI_WEBSITE_ID = config('UMAMI_WEBSITE_ID', default='')
UMAMI_SCRIPT_URL = config('UMAMI_SCRIPT_URL', default='https://analytics.tazcomputer.com/script.js')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'config.staticfiles.StaticFilesConfig',  # django.contrib.staticfiles, minus static/src/
    # Third party apps
    'adminsortable2',
    'django_ckeditor_5',
    'crispy_forms',
    'crispy_tailwind',
    'easy_thumbnails',
    'taggit',
    # Local apps
    'apps.core',
    'apps.menu',
    'apps.content',
    'apps.events',
    'apps.media',
    'apps.members',
    'apps.staff',
    'apps.social',
]

LOGIN_URL = '/staff/login/'

DEFAULT_FROM_EMAIL = 'SoHo Pittsburgh <noreply@sohopittsburgh.com>'
EMAIL_SUBJECT_PREFIX = ''

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'APP_DIRS': True,
        'DIRS': [
            BASE_DIR / 'templates',
        ],
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'django.template.context_processors.media',
                'apps.core.context_processors.site_settings',
                'apps.core.context_processors.site_version',
                'apps.core.context_processors.site_address',
                'apps.core.context_processors.opening_hours',
                'apps.staff.permissions.staff_access',
                'apps.staff.context_processors.site_popups',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/New_York'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
STATICFILES_DIRS = [
    BASE_DIR / 'static',
]

# Media files (User uploads)
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Cache — database-backed so it is shared across gunicorn workers.
# Used for form rate limiting (core.utils.is_throttled).
# One-time setup per database: python manage.py createcachetable
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.db.DatabaseCache',
        'LOCATION': 'django_cache',
    },
}

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Crispy Forms with Tailwind
CRISPY_ALLOWED_TEMPLATE_PACKS = 'tailwind'
CRISPY_TEMPLATE_PACK = 'tailwind'

# CKEditor Configuration
CKEDITOR_5_CONFIGS = {
    # Default editor: menu item descriptions and content blocks. Plain structural HTML only, styled by the site's
    # prose classes. No font colours or sizes (inline styles bypass the design tokens), no source editing (rich
    # text is shown unsanitised), no image upload (images belong in the media library). James, 2026-12-08.
    'default': {
        'toolbar': [
            'heading',
            '|',
            'bold',
            'italic',
            'underline',
            'strikethrough',
            'link',
            '|',
            'bulletedList',
            'numberedList',
            'outdent',
            'indent',
            '|',
            'alignment',
            'blockQuote',
            'horizontalLine',
            'specialCharacters',
            'insertTable',
            '|',
            'undo',
            'redo',
            'findAndReplace',
            'removeFormat',
        ],
        'heading': {
            'options': [
                {'model': 'paragraph', 'title': 'Paragraph', 'class': 'ck-heading_paragraph'},
                {'model': 'heading2', 'view': 'h2', 'title': 'Heading', 'class': 'ck-heading_heading2'},
                {'model': 'heading3', 'view': 'h3', 'title': 'Subheading', 'class': 'ck-heading_heading3'},
            ],
        },
        'table': {'contentToolbar': ['tableColumn', 'tableRow', 'mergeTableCells']},
    },
    # Popup text: just bold, italic and links, since it sits in a small card (site popups plan D19).
    'popup': {
        'toolbar': ['bold', 'italic', '|', 'link', '|', 'undo', 'redo', 'removeFormat'],
    },
    'newsletter': {
        'toolbar': [
            'heading',
            '|',
            'bold',
            'italic',
            'underline',
            '|',
            'numberedList',
            'bulletedList',
            '|',
            'link',
            'uploadImage',
            '|',
            'blockQuote',
            'horizontalLine',
            '|',
            'removeFormat',
        ],
        'heading': {
            'options': [
                {'model': 'paragraph', 'title': 'Paragraph', 'class': 'ck-heading_paragraph'},
                {'model': 'heading2', 'view': 'h2', 'title': 'Heading', 'class': 'ck-heading_heading2'},
                {'model': 'heading3', 'view': 'h3', 'title': 'Subheading', 'class': 'ck-heading_heading3'},
            ],
        },
        'image': {
            'toolbar': [
                'imageTextAlternative',
                '|',
                'imageStyle:alignLeft',
                'imageStyle:alignCenter',
                'imageStyle:alignRight',
            ],
        },
        'height': 420,
    },
}

CKEDITOR_5_FILE_STORAGE = 'django.core.files.storage.FileSystemStorage'

# Easy Thumbnails
THUMBNAIL_ALIASES = {
    '': {
        'menu_thumb': {'size': (300, 300), 'crop': True},
        'menu_large': {'size': (800, 600), 'crop': 'smart'},
        'event_thumb': {'size': (400, 300), 'crop': True},
        'event_large': {'size': (1200, 800), 'crop': 'smart'},
    },
}

# Admin settings — server error (500) reports are emailed here in production.
# Restaurant name/phone/address live in the SiteSettings model, not settings.
ADMIN_EMAIL = config('ADMIN_EMAIL', default='')
ADMINS = [('SoHo Admin', ADMIN_EMAIL)] if ADMIN_EMAIL else []
