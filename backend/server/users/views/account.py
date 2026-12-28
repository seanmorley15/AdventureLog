"""The signed-in user's own account: details, media use, password sign-in, and deletion."""

from contextlib import nullcontext

from django.contrib.auth import logout
from allauth.socialaccount.models import SocialAccount
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adventures.models import CollectionInvite
from adventures.views.mixins import preview_response
from adventures.services.discussion import unread_comment_count
from adventures.services.notifications import unread_notification_count
from adventures.services.media_quota import (
    get_media_storage_limit_bytes,
    get_uploaded_file_size,
    get_user_media_usage,
    media_storage_room,
)
from core.exceptions import APIError
from users.impact_serializers import DeletionPreviewSerializer, PrivacyPreviewSerializer
from users.serializers import (
    AccountSerializer,
    CustomUserDetailsSerializer,
    DeleteAccountSerializer,
    MediaUsageSerializer,
    PasswordLoginSerializer,
)
from users.services import account_impact
from users.services.account_deletion import AccountDeletionError, delete_user_account
from users.throttling import AccountPreviewThrottle


@extend_schema_view(
    partial_update=extend_schema(
        summary='Update your profile',
        description=(
            'Change your profile and preferences. Send JSON, or `multipart/form-data` to upload a new '
            '`profile_pic`.\n\n'
            '`profile_visibility` is `private`, `signed_in` (shown to signed-in users, who can also invite '
            'you) or `public`; the older `public_profile` switch is kept in step with it. Making your '
            'profile private also removes you from collections other people shared with you '
            'and cancels invites you have not answered. The response then includes '
            '`left_shared_collections`, `revoked_collection_invites` and `kept_copies` (places you travelled to there that you now hold as your own copies) with how many were affected. `GET /api/account/privacy-preview/` says the same beforehand.'
        ),
        request=CustomUserDetailsSerializer,
        responses={
            200: CustomUserDetailsSerializer,
            413: OpenApiResponse(description='The new profile picture would exceed your media storage.'),
        },
    ),
)
class AccountViewSet(viewsets.GenericViewSet):
    """
    The signed-in user's account.

    Routed with ``core.routers.SingletonRouter``: there is one account per user at
    ``/api/account/``, so no id appears in the path.
    """

    openapi_tags = ['Account']
    serializer_class = CustomUserDetailsSerializer
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    # The app loads the account on every page; a global rate limit would sign people out. The two
    # previews, which walk every shared trip, have their own limit (AccountPreviewThrottle).
    throttle_classes = []

    def account_extras(self, user):
        """Fields added to ``GET /api/account/`` by deployments that know more (hosted billing)."""
        return {}

    @extend_schema(responses=AccountSerializer)
    def retrieve(self, request):
        """
        Get your account

        Your profile plus what the app's header shows: how many collection invites are waiting
        how many comments you have not read and how many notifications. On hosted servers the subscription is included.
        """
        user = request.user
        user_data = CustomUserDetailsSerializer(user, context={'request': request}).data
        # The serializer already counted the pending invites; do not run the query twice.
        pending_invites = user_data.get('pending_collection_invite_count')
        if pending_invites is None:
            pending_invites = CollectionInvite.objects.filter(invited_user=user).count()
        return Response({
            'user': user_data,
            'pending_invite_count': pending_invites,
            'unread_comment_count': unread_comment_count(user),
            'unread_notification_count': unread_notification_count(user),
            **self.account_extras(user),
        })

    def partial_update(self, request):
        user = request.user
        profile_pic = request.FILES.get('profile_pic')
        room = nullcontext()
        if profile_pic:
            exclude_names = [user.profile_pic.name] if user.profile_pic and user.profile_pic.name else []
            room = media_storage_room(user, get_uploaded_file_size(profile_pic), exclude_names=exclude_names)
        with room:
            serializer = CustomUserDetailsSerializer(user, data=request.data, partial=True, context={'request': request})
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return Response(serializer.data)

    @extend_schema(
        request=DeleteAccountSerializer,
        responses={
            204: OpenApiResponse(description='The account and everything it owns were deleted.'),
            403: OpenApiResponse(description='Staff accounts cannot delete themselves here.'),
            502: OpenApiResponse(description='The hosted billing provider could not be cleaned up; nothing was deleted.'),
        },
    )
    def destroy(self, request):
        """
        Delete your account

        Permanently deletes the account and everything it owns. Send your username as
        `confirmation`, and your `password` unless the account signs in only through a social
        provider. On hosted servers the subscription is cancelled first. Ends the session.
        """
        user = request.user
        if user.is_staff or user.is_superuser:
            raise APIError(
                'Staff accounts cannot be deleted here. Use the admin site.',
                code='permission_denied',
                status=status.HTTP_403_FORBIDDEN,
            )
        serializer = DeleteAccountSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        try:
            delete_user_account(user)
        except AccountDeletionError as exc:
            raise APIError(
                'Unable to delete your account because billing cleanup failed. '
                'Please try again or contact support.',
                code='billing_cleanup_failed',
                status=status.HTTP_502_BAD_GATEWAY,
            ) from exc
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses=DeletionPreviewSerializer)
    @action(detail=False, methods=['get'], url_path='deletion-preview', throttle_classes=[AccountPreviewThrottle])
    def deletion_preview(self, request):
        """
        Preview deleting your account

        What deleting the account would do, changing nothing: what you own that goes, who gets
        their own copy of your places they travelled to, and visits you leave behind.
        """
        data = account_impact.deletion_preview(request.user)
        return preview_response(DeletionPreviewSerializer(data, context={'request': request}).data)

    @extend_schema(responses=PrivacyPreviewSerializer)
    @action(detail=False, methods=['get'], url_path='privacy-preview', throttle_classes=[AccountPreviewThrottle])
    def privacy_preview(self, request):
        """
        Preview making your profile private

        What `profile_visibility: private` would do, changing nothing: how many shared trips you
        would leave, how many places you keep as copies, and what would go.
        """
        return preview_response(PrivacyPreviewSerializer(account_impact.privacy_preview(request.user)).data)

    @extend_schema(responses=MediaUsageSerializer)
    @action(detail=False, methods=['get'], url_path='media-usage')
    def media_usage(self, request):
        """
        Get your media storage use

        Bytes and file counts for images, attachments and profile pictures, and the storage
        limit (`null` when the server sets none).
        """
        usage = get_user_media_usage(request.user)
        usage['limit_bytes'] = get_media_storage_limit_bytes()
        return Response(usage)

    @extend_schema(request=None, responses=PasswordLoginSerializer)
    @action(detail=False, methods=['post'], url_path='password-login/disable')
    def disable_password_login(self, request):
        """
        Turn off password sign-in

        Only for accounts with a linked social provider, which then becomes the only way to sign
        in. Answers `400 no_social_account` otherwise.
        """
        user = request.user
        if not SocialAccount.objects.filter(user=user).exists():
            raise APIError('Link a social account before turning off password sign-in.', code='no_social_account')
        user.disable_password = True
        user.save(update_fields=['disable_password'])
        return Response({'disable_password': True})

    @extend_schema(request=None, responses=PasswordLoginSerializer)
    @action(detail=False, methods=['post'], url_path='password-login/enable')
    def enable_password_login(self, request):
        """Turn password sign-in back on"""
        user = request.user
        user.disable_password = False
        user.save(update_fields=['disable_password'])
        return Response({'disable_password': False})
