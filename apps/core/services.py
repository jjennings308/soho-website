"""Multi-step actions on core models, called by views and admin actions alike."""

from .models import SitePopup


def duplicate_popup(popup):
    """
    A copy of `popup`, switched off, with " (copy)" on the title (site popups plan D22). Copies every setting;
    the new popup gets its own sign-up source from the members signal on first save, so its sign-ups are counted apart.
    """
    suffix = ' (copy)'
    max_title = SitePopup._meta.get_field('title').max_length
    copy = SitePopup.objects.get(pk=popup.pk)  # a fresh instance, so the original object is left alone
    copy.pk = None
    copy._state.adding = True
    copy.title = popup.title[: max_title - len(suffix)] + suffix
    copy.is_active = False
    copy.save()
    return copy
