"""
Which popups a page may offer (site popups plan D1, D5, D12, D20b).

The server only builds the candidate list: live popups that this page allows, at most MAX_CANDIDATES. What the
browser knows (the subscribed flag, how long ago the visitor closed one, how many times) is applied in the page's
JavaScript, which shows at most one popup per page view.
"""

from .models import SitePopup

MAX_CANDIDATES = 5

# Never on these, whatever a popup's show_on says: the staff portal, Django admin, and the pages people reach from
# an email or sign-up (subscribe, confirm, preferences, unsubscribe), where a popup would get in the way.
NEVER_NAMESPACES = {'staff', 'admin', 'members'}
NEVER_VIEW_NAMES = {'core:privacy', 'core:terms', 'core:accessibility'}
MENU_NAMESPACE = 'menu'
HOME_VIEW_NAME = 'core:home'


def _page_allows(popup, match):
    if popup.show_on == SitePopup.SHOW_ALL:
        return True
    if popup.show_on == SitePopup.SHOW_HOME:
        return match.view_name == HOME_VIEW_NAME
    return match.namespace != MENU_NAMESPACE  # all_but_menu


def popups_for_request(request, *, can_preview=False):
    """
    The popups this request may offer, as a list of SitePopup (each with `is_preview` set).

    - Error pages (no URL matched) and the pages in NEVER_* get none. Error templates also empty the popup block.
    - Logged-in staff get none (D12), except through `?popup_preview=<id>`, which only `can_preview` honours: it
      returns just that popup, even if it is off or outside its dates, flagged `is_preview` so the browser skips its
      cooldown and subscribed checks.
    """
    match = request.resolver_match
    if match is None or match.namespace in NEVER_NAMESPACES or match.view_name in NEVER_VIEW_NAMES:
        return []

    if can_preview and 'popup_preview' in request.GET:
        raw = request.GET['popup_preview']
        popup = (
            SitePopup.objects.select_related('signup_source').filter(pk=int(raw)).first() if raw.isdigit() else None
        )
        if popup is not None and _page_allows(popup, match):
            popup.is_preview = True
            return [popup]
        return []

    user = request.user
    if user.is_authenticated and user.is_staff:
        return []

    live = SitePopup.objects.live().select_related('signup_source')
    candidates = [popup for popup in live if _page_allows(popup, match)][:MAX_CANDIDATES]
    for popup in candidates:
        popup.is_preview = False
    return candidates
