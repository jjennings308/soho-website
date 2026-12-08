"""Request/response middleware for the core app."""


class NoIndexMiddleware:
    """Staging only (config/settings/staging.py): every response says noindex, nofollow, alongside robots.txt's
    Disallow and nginx's basic auth (production cutover plan, phase 1)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response['X-Robots-Tag'] = 'noindex, nofollow'
        return response
