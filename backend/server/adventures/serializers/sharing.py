"""Who a collection is shared with: invites, members and their roles, guest links."""

from rest_framework import serializers

from adventures.models import Collection, CollectionMember

from .activity import TravelerSerializer

ROLES = CollectionMember.Role.choices


class InviteCreateSerializer(serializers.Serializer):
    user = serializers.UUIDField(help_text='The `uuid` of a user with a public profile.')
    role = serializers.ChoiceField(choices=ROLES, default='editor')


class MemberRoleSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ROLES)


class GuestLinkCreateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=ROLES, default='viewer')
    label = serializers.CharField(required=False, allow_blank=True, default='', max_length=100)
    expires_at = serializers.DateTimeField(
        required=False, allow_null=True, help_text='When the link stops working. Must be in the future.'
    )


class LeaveCollectionSerializer(serializers.Serializer):
    keep_copies = serializers.BooleanField(
        default=True,
        help_text='Keep your own copies of the locations you visited on this trip, with your visits.',
    )
    take_uploads = serializers.BooleanField(
        default=True,
        help_text=(
            'With `keep_copies`: the photos, files and activities you added to the visits you leave are '
            'taken out of the originals and kept only in your copies. `false` leaves them on the originals too. '
            "Other people's uploads are never touched."
        ),
    )


class LeavePreviewSerializer(serializers.Serializer):
    locations = serializers.IntegerField(
        help_text='Locations in the collection the member travelled to but does not own: copied when kept.'
    )
    others_uploads = serializers.IntegerField(
        help_text=(
            'Photos, attachments and activities other people added to visits the member is the only '
            'traveler on. Those visits are deleted, so these go too.'
        ),
    )


class MemberLeavePreviewSerializer(LeavePreviewSerializer):
    my_uploads = serializers.IntegerField(
        help_text=(
            'Photos, files and activities you added to visits you leave that others travelled on too, '
            'so they stay: what `take_uploads` would take out of them into your copies.'
        ),
    )


class ReleasePreviewSerializer(serializers.Serializer):
    """What taking a place away from the people who travelled there would do."""

    people_released = TravelerSerializer(
        many=True,
        help_text='People who travelled to the place, do not own it and could no longer reach it. '
        'Each would get their own copy of it with their visits, and come off the original visits.',
    )
    includes_you = serializers.BooleanField(help_text='Whether you are one of `people_released`.')
    visits_deleted = serializers.IntegerField(
        help_text='Visits that only people being released travelled on. They go with the original place.'
    )
    others_uploads = serializers.IntegerField(
        help_text='Photos, attachments and activities that people who are not released added to those visits. They go too.'
    )


class UnlinkPreviewSerializer(ReleasePreviewSerializer):
    removed_placements = serializers.IntegerField(help_text='Plan placements of the place in the collection that would go.')


class BulkUnlinkSerializer(serializers.Serializer):
    location_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=500,
        help_text='Locations in the collection to take out of it. Every one must be in the collection, or nothing happens.',
    )
    preview = serializers.BooleanField(
        default=False, help_text='Change nothing: say what the unlink would do (`BulkUnlinkPreview`).'
    )


class BulkUnlinkPreviewSerializer(UnlinkPreviewSerializer):
    travelers_losing_access = TravelerSerializer(
        many=True,
        help_text='The same people as `people_released`: who would get their own copy of a location they '
        'travelled to, summed over every location.',
    )
    places = serializers.IntegerField(help_text='Locations someone would get a copy of.')


class BulkUnlinkResultSerializer(serializers.Serializer):
    unlinked = serializers.IntegerField(help_text='Locations taken out of the collection.')
    removed_placements = serializers.IntegerField(help_text='Plan placements removed with them.')


class LocationDeletePreviewSerializer(ReleasePreviewSerializer):
    removed_placements = serializers.IntegerField(help_text='Plan placements of the place, in every collection, that would go.')


class CollectionDeletePreviewSerializer(ReleasePreviewSerializer):
    places = serializers.IntegerField(help_text='Places in the collection that someone would get a copy of.')
    lodging = serializers.IntegerField(help_text='Lodging bookings that go with the collection.')
    transportation = serializers.IntegerField(help_text='Transportation bookings that go with the collection.')
    notes = serializers.IntegerField(help_text='Notes that go with the collection.')
    checklists = serializers.IntegerField(help_text='Checklists that go with the collection.')
    day_files = serializers.IntegerField(
        help_text='Activities, trails and photos attached to the trip days or to Ideas that go with it.'
    )
    comments = serializers.IntegerField(help_text='Comments on the collection, including replies, that go with it.')


class AddTravelersSerializer(serializers.Serializer):
    user_uuids = serializers.ListField(
        child=serializers.UUIDField(), max_length=100,
        help_text='The people to add. Each must be the owner or a member of the collection.',
    )
    visit_ids = serializers.ListField(
        child=serializers.UUIDField(), max_length=1000, required=False,
        help_text="Only these of the trip's visits (see the preview's `candidates`). Leave it out for all of "
        "them. One that is not the trip's is a 400 `visit_not_in_trip`.",
    )

    def validate_user_uuids(self, value):
        """Turn the uuids into users, ignoring repeats. One that names nobody is refused like a non-member."""
        from adventures.services.travelers import NOT_IN_TRIP, users_for_uuids

        return users_for_uuids(value, NOT_IN_TRIP)


class AddTravelersCandidateSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    location_id = serializers.UUIDField()
    location_name = serializers.CharField()
    start_date = serializers.DateField(allow_null=True, help_text="In the visit's own time zone.")
    end_date = serializers.DateField(allow_null=True)
    already_on = serializers.BooleanField(help_text='Everyone you named is already on it.')


class AddTravelersPreviewSerializer(serializers.Serializer):
    visits = serializers.IntegerField(help_text='How many visits would gain someone.')
    locations = serializers.IntegerField(help_text='At how many locations.')
    candidates = AddTravelersCandidateSerializer(
        many=True, help_text="Every visit of the trip, whatever `visit_ids` chooses: the checklist to choose from.",
    )


class _PersonSerializer(serializers.Serializer):
    uuid = serializers.UUIDField()
    username = serializers.CharField()
    first_name = serializers.CharField(allow_blank=True)
    last_name = serializers.CharField(allow_blank=True)


class SharingMemberSerializer(_PersonSerializer):
    profile_pic = serializers.CharField(allow_null=True)
    role = serializers.ChoiceField(choices=ROLES)


class SharingInviteSerializer(_PersonSerializer):
    role = serializers.ChoiceField(choices=ROLES)


class GuestLinkSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    token = serializers.CharField(help_text='Add `?guest=<token>` to the collection page address to use the link.')
    role = serializers.ChoiceField(choices=ROLES)
    label = serializers.CharField(allow_blank=True)
    expires_at = serializers.DateTimeField(allow_null=True)
    revoked_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()
    is_active = serializers.BooleanField()


class SharingStateSerializer(serializers.Serializer):
    owner = _PersonSerializer()
    members = SharingMemberSerializer(many=True)
    invites = SharingInviteSerializer(many=True, help_text='Invites waiting for an answer.')
    guest_links = GuestLinkSerializer(many=True)
    visibility = serializers.ChoiceField(choices=Collection.Visibility.choices)
    story_groups = serializers.DictField(
        child=serializers.BooleanField(), help_text='Which parts of the plan the public story shows.'
    )
    comment_access = serializers.CharField(help_text='Who can comment on the story.')
    share_secret = serializers.CharField(allow_null=True, help_text='The `?s=` secret of the unlisted link.')
    allow_public_links = serializers.BooleanField(help_text='Whether this server allows public and unlisted collections.')
    is_admin = serializers.BooleanField(help_text='Whether you can change that server setting.')


class ShareableUsersQuerySerializer(serializers.Serializer):
    q = serializers.CharField(
        required=False, allow_blank=True, default='', help_text='Search by name or username (2+ characters).'
    )
    limit = serializers.IntegerField(default=20, min_value=1, max_value=50)


class ShareableUserSerializer(_PersonSerializer):
    profile_pic = serializers.CharField(allow_null=True)
    status = serializers.CharField(help_text='Always `available`.')
