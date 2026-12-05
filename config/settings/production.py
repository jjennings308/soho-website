"""Old name for config.settings.prod, kept so a server or shell still set to config.settings.production keeps
working (standards-alignment S4, 2026-12-05). Remove once the systemd unit and every .envrc use
config.settings.prod."""

from .prod import *
