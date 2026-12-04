"""The notification inbox."""

from rest_framework import serializers

from adventures.models import Notification


class NotificationQuerySerializer(serializers.Serializer):
    unread = serializers.BooleanField(default=False, help_text='Only notifications you have not read.')


class NotificationActorSerializer(serializers.Serializer):
    name = serializers.CharField(help_text='How to name them: their name, a guest link label, or empty.')
    username = serializers.CharField(allow_null=True)
    uuid = serializers.UUIDField(allow_null=True)
    profile_pic = serializers.CharField(allow_null=True)
    can_view_profile = serializers.BooleanField(help_text='Whether their profile page opens for you.')


class NotificationVisitSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    location_name = serializers.CharField()
    start_date = serializers.DateField(allow_null=True, help_text="In the visit's own time zone.")
    end_date = serializers.DateField(allow_null=True)
    still_on = serializers.BooleanField(help_text='You are still one of its travelers.')
    only_traveler = serializers.BooleanField(
        help_text='You are its only traveler, so leaving it deletes it (with what others added to it).'
    )


class NotificationSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=Notification.Kind.choices, help_text='What happened.')
    actor = NotificationActorSerializer(help_text='Who did it.')
    visit_id = serializers.UUIDField(
        allow_null=True, help_text='The visit, when it was one visit. `POST /api/visits/{id}/leave/` removes you.'
    )
    location_id = serializers.UUIDField(
        allow_null=True, help_text='The place, when it was one place and you can still read it.'
    )
    location_name = serializers.CharField(help_text='Empty when you can no longer read the place.')
    collection_id = serializers.UUIDField(allow_null=True, help_text='The trip, while you are still a member.')
    collection_name = serializers.CharField(
        help_text='Empty when you are no longer a member of the trip, except for `collection_member_removed`, '
        'which keeps the name it had when you were removed.'
    )
    copied = serializers.IntegerField(
        allow_null=True,
        help_text='`collection_member_removed` only (null otherwise): how many locations were copied to your account.',
    )
    visits = NotificationVisitSerializer(
        many=True,
        help_text='The visits it is about that you can still see (empty for other kinds). '
        '`POST /api/notifications/{id}/leave-visits/` takes you off the ones you choose.',
    )
    pending = serializers.IntegerField(
        help_text='`visit_traveler_added` only (0 otherwise): how many of its visits you have yet to confirm. '
        'They do not count as visited until you do.'
    )
    count = serializers.IntegerField(help_text='How many visits. More than 1 is the summary form.')
    locations = serializers.IntegerField(help_text='How many places those visits were at.')
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    created_at = serializers.DateTimeField()
    read = serializers.BooleanField()


class LeaveVisitsSerializer(serializers.Serializer):
    visit_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=1000,
        help_text="The notification's visits to take you off. Others are skipped.",
    )


class LeaveVisitsResultSerializer(serializers.Serializer):
    left = serializers.ListField(child=serializers.UUIDField(), help_text='You came off these; they stay for the others.')
    deleted = serializers.ListField(
        child=serializers.UUIDField(), help_text='You were the last traveler, so these were deleted.'
    )
    skipped = serializers.ListField(
        child=serializers.UUIDField(),
        help_text='Not visits of this notification, already gone, or visits you are no longer on.',
    )


class MarkNotificationsReadSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=True, max_length=1000,
        help_text='Only these. Leave it out to mark every notification read.',
    )
