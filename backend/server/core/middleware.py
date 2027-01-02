import os

from core.timezones import _viewer_timezone, timezone_or_none


class OverrideHostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        public_url = os.getenv('PUBLIC_URL', None)
        if public_url:
            # Extract host and scheme
            scheme, host = public_url.split("://")
            request.META['HTTP_HOST'] = host
            request.META['wsgi.url_scheme'] = scheme

            # Set X-Forwarded-Proto for Django
            request.META['HTTP_X_FORWARDED_PROTO'] = scheme

        response = self.get_response(request)
        return response


class ViewerTimezoneMiddleware:
    """Keeps the ``X-AdventureLog-Timezone`` header for ``viewer_timezone()`` while the request runs."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _viewer_timezone.set(timezone_or_none(request.headers.get('X-AdventureLog-Timezone')))
        try:
            return self.get_response(request)
        finally:
            _viewer_timezone.reset(token)
