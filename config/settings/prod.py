"""
Production settings
"""

from .base import *
from .hosts import checked_site_url, comma_list, https_origins

DEBUG = False
# No default: refuse to start without a real key rather than run on the
# insecure development fallback from base.py.
SECRET_KEY = config('SECRET_KEY')
ALLOWED_HOSTS = config('ALLOWED_HOSTS', cast=comma_list)
# Required: no localhost fallback in production; its host must be one of ALLOWED_HOSTS.
SITE_URL = checked_site_url(config('SITE_URL', default=''), ALLOWED_HOSTS)
# Behind nginx Django's same-origin check usually suffices; these cover every served hostname (both names during the
# move to sohopittsburgh.com). Override with a comma list in .env.
CSRF_TRUSTED_ORIGINS = config('CSRF_TRUSTED_ORIGINS', default=','.join(https_origins(ALLOWED_HOSTS)), cast=comma_list)

# Database
"""
# SQLite
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}
"""
# POSTGRES
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': config('DB_NAME', default='soho_db'),
        'USER': config('DB_USER', default='soho_user'),
        'PASSWORD': config('DB_PASSWORD'),
        'HOST': config('DB_HOST', default='localhost'),
        'PORT': config('DB_PORT', default='5432'),
    }
}

# Security Settings
SECURE_SSL_REDIRECT = False  # Nginx handles SSL termination and the http→https redirect
SILENCED_SYSTEM_CHECKS = ['security.W008']  # the warning about the line above
# Trust nginx's scheme header so request.is_secure() and build_absolute_uri()
# produce https:// links (email confirm/unsubscribe URLs). Requires nginx:
#   proxy_set_header X-Forwarded-Proto $scheme;
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# HSTS
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# Email
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
DEFAULT_FROM_EMAIL = config('EMAIL_HOST_USER', default='noreply@sohopittsburgh.com')
# Error and job emails come from SERVER_EMAIL; Django's default (root@localhost) is not an address the SMTP provider
# lets us send as, so they use the same sender as everything else (plan S7, 2026-12-06).
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_HOST = config('EMAIL_HOST')
EMAIL_PORT = config('EMAIL_PORT', default=587, cast=int)
EMAIL_USE_TLS = config('EMAIL_USE_TLS', default=True, cast=bool)
EMAIL_USE_SSL = config('EMAIL_USE_SSL', default=False, cast=bool)
EMAIL_HOST_USER = config('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD')

# Static files - served by Nginx directly, no WhiteNoise needed.
# collectstatic writes content-hashed copies for automatic cache-busting
# (see config/staticfiles.py). Tailwind is never built here.
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'config.staticfiles.HashedStaticFilesStorage'},
}

# The error-email flood guard counts in its own small file cache (apps/core/alerts.py): shared by both Gunicorn
# workers, and still there when the database, which holds the default cache, is what's failing.
CACHES['alerts'] = {
    'BACKEND': 'django.core.cache.backends.filebased.FileBasedCache',
    'LOCATION': '/tmp/soho-alerts',
}

# Logging — errors go to logs/django_errors.log; server errors are also emailed to ADMINS (set ADMIN_EMAIL in .env)
# through apps.core.alerts.AlertEmailHandler: no POST data, cookies, headers or local variables, and one email per
# distinct error per hour (plan S7; replaced Django's AdminEmailHandler).
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {'format': '{asctime} {levelname} {name}: {message}', 'style': '{'},
    },
    'handlers': {
        'file': {
            'level': 'ERROR',
            'class': 'logging.FileHandler',
            'filename': BASE_DIR / 'logs' / 'django_errors.log',
            'formatter': 'verbose',
        },
        'mail_admins': {
            'level': 'ERROR',
            'class': 'apps.core.alerts.AlertEmailHandler',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file', 'mail_admins'],
            'level': 'ERROR',
            'propagate': True,
        },
        # Our own code, e.g. failed subscription/newsletter emails
        'apps': {
            'handlers': ['file'],
            'level': 'ERROR',
            'propagate': True,
        },
    },
}
