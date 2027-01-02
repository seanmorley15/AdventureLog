import os

from django.http import JsonResponse
from django.conf import settings
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseNotFound, HttpResponseRedirect
from django.views.generic import RedirectView
from django.views.static import serve
from django.core.files.storage import default_storage
from adventures.access.file_permissions import (
    check_file_permission,
    is_day_owned_media,
    is_hidden_public_visit_media,
    is_public_media_path,
    is_protected_media_path,
    normalize_media_request_path,
)

# What this server can do that the mobile app checks for before using it.
CAPABILITIES = ['mobile_auth_v1', 'conditional_writes_v1', 'client_ids_v1']


class ServerInfoView(APIView):
    openapi_tags = ['Server']
    permission_classes = [AllowAny]

    @extend_schema(
        responses=inline_serializer('ServerInfo', fields={
            'public_url': serializers.URLField(help_text='The address of this server, used in links and media URLs.'),
            'allow_public_access': serializers.BooleanField(
                help_text='Whether people who are not signed in can see public collections, places, '
                'profiles and guest links on this server (`ALLOW_PUBLIC_ACCESS`).'
            ),
            'version': serializers.CharField(help_text='The AdventureLog release this server runs.'),
            'capabilities': serializers.ListField(
                child=serializers.CharField(),
                help_text='Features clients can rely on: `mobile_auth_v1` (app sign-in with a session token), '
                '`conditional_writes_v1` (`ETag` and `If-Match`) and `client_ids_v1` '
                '(a client may choose the id of what it creates).',
            ),
        })
    )
    def get(self, request):
        """Get server information"""
        return Response({
            'public_url': settings.PUBLIC_URL,
            'allow_public_access': settings.ALLOW_PUBLIC_ACCESS,
            'version': settings.ADVENTURELOG_RELEASE_VERSION,
            'capabilities': CAPABILITIES,
        })


def health_check(request):
    """For container health checks and monitors. Not part of the API."""
    from django.db import connection
    try:
        connection.ensure_connection()
        return JsonResponse({'ok': True, 'db': 'connected'})
    except Exception:
        return JsonResponse({'ok': False, 'db': 'disconnected'}, status=503)


class FrontendSignupRedirectView(RedirectView):
    """Send server-rendered signup to the frontend, reading FRONTEND_URL per request."""

    query_string = True

    def get_redirect_url(self, *args, **kwargs):
        self.url = f'{settings.FRONTEND_URL.rstrip("/")}/signup'
        return super().get_redirect_url(*args, **kwargs)

# File types a browser may open itself. Anything else is downloaded: a stored HTML or SVG file opened
# here would be a page of this site, with the reader signed in.
INLINE_EXTENSIONS = {
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf', '.txt', '.mp4', '.mov', '.mp3', '.wav', '.flac', '.ogg', '.m4a',
    '.aac', '.opus',
}


def _opens_in_browser(path):
    return os.path.splitext(path)[1].lower() in INLINE_EXTENSIONS


def _redirect_storage(path):
    # A bucket is another site, so its files cannot act as this one. Only a signed address may
    # ask for a download; a public bucket would refuse the parameter.
    if not _opens_in_browser(path) and settings.AWS_QUERYSTRING_AUTH and not settings.AWS_S3_CUSTOM_DOMAIN:
        return HttpResponseRedirect(
            default_storage.url(path, parameters={'ResponseContentDisposition': 'attachment'})
        )
    return HttpResponseRedirect(default_storage.url(path))

def _resolve_user(request):
    user = request.user

    if not user.is_authenticated:
        from users.authentication import APIKeyAuthentication
        from rest_framework.exceptions import AuthenticationFailed
        try:
            result = APIKeyAuthentication().authenticate(request)
            if result is not None:
                user, _ = result
        except AuthenticationFailed:
            return None

    if not user.is_authenticated:
        token = request.META.get('HTTP_X_SESSION_TOKEN')
        if token:
            from users.authentication import user_from_session_token
            # A bad token is treated as no user, like a bad API key.
            return user_from_session_token(token)

    return user


def _serve_media_file(request, path):
    if settings.USE_S3_MEDIA:
        return _redirect_storage(path)
    if settings.DEBUG:
        response = serve(request, path, document_root=settings.MEDIA_ROOT)
    else:
        response = HttpResponse()
        response['Content-Type'] = ''
        response['X-Accel-Redirect'] = '/protectedMedia/' + path
    if not _opens_in_browser(path):
        response['Content-Disposition'] = 'attachment'
    return response


def serve_protected_media(request, path):
    normalized_path = normalize_media_request_path(path)
    if normalized_path is None:
        return HttpResponseForbidden()

    if is_public_media_path(normalized_path):
        return _serve_media_file(request, normalized_path)

    if not is_protected_media_path(normalized_path):
        return HttpResponseForbidden()

    path_parts = normalized_path.split('/', 1)
    if len(path_parts) < 2 or not path_parts[1]:
        return HttpResponseForbidden()

    user = _resolve_user(request)
    media_type = path_parts[0] + '/'
    file_id = path_parts[1]
    authenticated = bool(user and getattr(user, 'is_authenticated', False))
    if authenticated:
        # An API key or app session token names the person only here; checks that read the request
        # (visit rules, collection audiences) must see them too. A guest link on the request still counts.
        request.user = user

    # Owners and members, guest links (cookie), and story readers. See check_file_permission.
    if check_file_permission(file_id, user if authenticated else None, media_type, request):
        return _serve_media_file(request, normalized_path)

    if is_day_owned_media(file_id, media_type) or is_hidden_public_visit_media(
        file_id, media_type, user if authenticated else None
    ):
        return HttpResponseNotFound()

    return HttpResponseForbidden()