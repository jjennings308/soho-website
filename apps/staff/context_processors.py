from django.utils.functional import SimpleLazyObject

from apps.core.popups import popups_for_request

from .permissions import is_manager


def site_popups(request):
    """
    `popup_candidates`: the popups this page may offer (apps/core/popups.py). It lives here because only the staff app
    (the top layer) may know who a Staff Manager is, and managers alone can use `?popup_preview=<id>`. Lazy, so the
    query only runs on pages whose template reads it, not on the many partials rendered with a request.
    """
    return {
        'popup_candidates': SimpleLazyObject(lambda: popups_for_request(request, can_preview=is_manager(request.user)))
    }
