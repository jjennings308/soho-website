"""Old name for config.settings.dev, kept so a server or shell still set to config.settings.development keeps
working (standards-alignment S4, 2026-12-05). Remove once the systemd unit and every .envrc use
config.settings.dev."""

from .dev import *
