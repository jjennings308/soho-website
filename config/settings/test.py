"""Test settings: `manage.py test` uses these unless DJANGO_SETTINGS_MODULE says otherwise (standards-alignment S4).
The dev settings with a fast password hasher and mail kept in memory."""

from .dev import *

PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
