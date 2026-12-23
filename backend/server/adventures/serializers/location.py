"""Places, their categories, and the lighter place shapes used on maps and calendars."""

from adventures.models import Location, Collection, Visit, Category
from django.db import transaction
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from core.serializers import CustomModelSerializer, memoized_count
from users.serializers import CustomUserDetailsSerializer, PublicProfileSerializer, without_private_fields
from worldtravel.serializers import CountrySerializer, RegionSerializer, CitySerializer
from adventures.serializers.geo_fields import CoordinateSerializerMixin
from adventures.services import travelers
from adventures.services.place_creator import creator_deletable_ids
from adventures.services.travelers import perspective_user
from .activity import (
    LocationVisitSerializer, RatingSummarySerializer, TrailSerializer, rating_summary, shown_visit_ids,
)
from .common import _build_profile_pic_url
from .media import AttachmentSerializer, LocationImageSerializer, MediaFieldsMixin

class CategorySerializer(serializers.ModelSerializer):
    num_locations = serializers.SerializerMethodField()
    read_only = serializers.SerializerMethodField(
        help_text="Someone else's category (of a place you travelled to): shown, never yours to change."
    )

    class Meta:
        model = Category
        fields = ['id', 'name', 'display_name', 'icon', 'num_locations', 'read_only']
        read_only_fields = ['id', 'num_locations', 'read_only']

    def get_read_only(self, obj) -> bool:
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        return bool(user is not None and user.is_authenticated and obj.user_id != user.pk)

    def validate_name(self, value):
        return value.lower()

    def create(self, validated_data):
        user = self.context['request'].user
        validated_data['name'] = validated_data['name'].lower()
        return Category.objects.create(user=user, **validated_data)

    def update(self, instance, validated_data):
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if 'name' in validated_data:
            instance.name = validated_data['name'].lower()
        instance.save()
        return instance
    
    @extend_schema_field(serializers.IntegerField())
    def get_num_locations(self, obj):
        # Locations nest their category, so this runs once per row. Count per category
        # for the whole owner in one query instead, and reuse it for every row.
        def counts():
            from django.db.models import Count

            return dict(
                Location.objects.filter(user_id=obj.user_id)
                .values_list('category')
                .annotate(total=Count('id'))
            )

        return memoized_count(self, 'category_counts', obj.user_id, counts).get(obj.pk, 0)


def is_created_by_viewer(serializer, obj):
    """True only for the signed-in person who added the place (see ``added_by_for_viewer`` for who is told who did)."""
    viewer = getattr(serializer.context.get('request'), 'user', None)
    return bool(viewer and viewer.is_authenticated and obj.created_by_id == viewer.id)


ADDED_BY_HELP = (
    'Who added the place: `{uuid, username, first_name, last_name, profile_pic}`. Shown only to that person, the '
    'place owner, and someone who shares a collection holding the place with them (both its owner or members); '
    'null for everyone else.'
)
CAN_DELETE_HELP = 'Whether you may delete the place: you own it, or you added it and it is still only yours.'
CAN_EDIT_HELP = (
    'Whether you may change the place: you own it, or you can edit a collection it is in (owner, editor or '
    'guest editor). Only the owner changes `is_public`.'
)


def _in_collection(collection, user_id):
    """Whether ``user_id`` owns or belongs to ``collection``, read from its loaded ``shared_with``."""
    return collection.user_id == user_id or any(m.pk == user_id for m in collection.shared_with.all())


def added_by_for_viewer(serializer, obj):
    """
    Who added the place, shown only to the person themselves, the place owner, and someone for
    whom a collection holding the place has both them and the person who added it as its owner
    or members. A member of an unrelated trip to the same place, public and guest views get None.
    Reads the loaded ``collections`` (with ``shared_with``) and ``created_by``, so a list of rows
    does not query per row.
    """
    creator_id = obj.created_by_id
    viewer = getattr(serializer.context.get('request'), 'user', None)
    if creator_id is None or not (viewer and viewer.is_authenticated):
        return None
    if viewer.id not in (creator_id, obj.user_id) and not any(
        _in_collection(collection, viewer.id) and _in_collection(collection, creator_id)
        for collection in obj.collections.all()
    ):
        return None
    creator = obj.created_by
    return {
        'uuid': str(creator.uuid),
        'username': creator.username,
        'first_name': creator.first_name,
        'last_name': creator.last_name,
        'profile_pic': _build_profile_pic_url(creator),
    }


def _rows_being_serialized(serializer, obj):
    """The rows of the list ``obj`` is serialized in (already loaded), or just ``obj``."""
    from django.db.models import QuerySet

    rows = getattr(getattr(serializer, 'parent', None), 'instance', None)
    if isinstance(rows, (list, tuple)):
        return rows
    if isinstance(rows, QuerySet) and rows._result_cache is not None:
        return rows._result_cache
    return [obj]


def can_delete_for_viewer(serializer, obj):
    """
    The owner may delete; so may the person who added it, while it is only theirs (see
    ``creator_may_delete``). Everyone else is answered without a query. For the rows the viewer
    added, the checks run once for every such row of the list being serialized.
    """
    viewer = getattr(serializer.context.get('request'), 'user', None)
    if not (viewer and viewer.is_authenticated):
        return False
    if obj.user_id == viewer.id:
        return True
    if obj.created_by_id != viewer.id:
        return False
    context = serializer.context if isinstance(serializer.context, dict) else {}
    memo = context.setdefault('_creator_may_delete', {})
    if obj.pk not in memo:
        rows = [row for row in _rows_being_serialized(serializer, obj) if row.pk not in memo]
        if obj not in rows:
            rows.append(obj)
        deletable = creator_deletable_ids(rows, viewer)
        memo.update({row.pk: row.pk in deletable for row in rows})
    return memo[obj.pk]


def can_edit_for_viewer(serializer, obj):
    """The place owner, or anyone who can edit a collection holding it (``IsOwnerOrSharedWithFullAccess``)."""
    from adventures.access.audience import can_edit

    request = serializer.context.get('request')
    if request is None:
        return False
    viewer = getattr(request, 'user', None)
    if viewer is not None and viewer.is_authenticated and obj.user_id == viewer.id:
        return True
    # ``audience_for_request`` caches each collection's answer for the request.
    return any(can_edit(request, collection) for collection in obj.collections.all())


def known_collections(serializer, instance, representation):
    """Name only the collections the reader may know about (``visit_access.known_collection_ids``)."""
    from adventures.services.visit_access import known_collection_ids

    if 'collections' in representation:
        representation['collections'] = [
            str(pk) for pk in known_collection_ids(serializer.context.get('request'), instance)
        ]
    return representation


class LocationListSerializer(MediaFieldsMixin, CoordinateSerializerMixin, serializers.ModelSerializer):
    """
    Lightweight serializer for location list endpoints (e.g. /filtered/).
    Omits visits/activities/geojson, attachments, trails, and geo objects that
    dominate payload size and CPU on the locations index page.
    """
    images = serializers.SerializerMethodField()
    category = serializers.SerializerMethodField()
    is_visited = serializers.SerializerMethodField()
    user = serializers.SerializerMethodField()
    created_by_you = serializers.SerializerMethodField()
    added_by = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    collections = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    rating_summary = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            'id', 'name', 'rating', 'rating_summary', 'tags', 'location', 'is_public', 'collections',
            'created_at', 'updated_at', 'images', 'link', 'longitude', 'latitude',
            'is_visited', 'category', 'user', 'created_by_you', 'added_by', 'can_delete', 'can_edit', 'price',
            'price_currency',
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.JSONField(allow_null=True, help_text='`{id, name, display_name, icon}`'))
    def get_category(self, obj):
        if not obj.category:
            return None
        return {
            'id': str(obj.category.id),
            'name': obj.category.name,
            'display_name': obj.category.display_name,
            'icon': obj.category.icon,
        }

    @extend_schema_field(serializers.BooleanField())
    def get_is_visited(self, obj):
        annotated = getattr(obj, 'annotated_is_visited', None)
        if annotated is not None:
            return bool(annotated)
        return obj.is_visited_status(perspective_user(self.context.get('request'), obj))

    @extend_schema_field(serializers.BooleanField(help_text='Whether you added the place.'))
    def get_created_by_you(self, obj):
        return is_created_by_viewer(self, obj)

    @extend_schema_field(RatingSummarySerializer)
    def get_rating_summary(self, obj):
        return rating_summary(self, obj)

    @extend_schema_field(serializers.JSONField(allow_null=True, help_text=ADDED_BY_HELP))
    def get_added_by(self, obj):
        return added_by_for_viewer(self, obj)

    @extend_schema_field(serializers.BooleanField(help_text=CAN_DELETE_HELP))
    def get_can_delete(self, obj):
        return can_delete_for_viewer(self, obj)

    @extend_schema_field(serializers.BooleanField(help_text=CAN_EDIT_HELP))
    def get_can_edit(self, obj):
        return can_edit_for_viewer(self, obj)

    @extend_schema_field(serializers.JSONField(allow_null=True, help_text='The owner.'))
    def get_user(self, obj):
        if not obj.user:
            return None
        return {
            'uuid': str(obj.user.uuid),
            'username': obj.user.username,
            'first_name': obj.user.first_name,
            'last_name': obj.user.last_name,
            'profile_pic': _build_profile_pic_url(obj.user),
            'public_profile': bool(getattr(obj.user, 'public_profile', False)),
            'profile_visibility': getattr(obj.user, 'profile_visibility', 'private'),
        }

    def to_representation(self, instance):
        return known_collections(self, instance, super().to_representation(instance))


class LocationCategorySerializer(CategorySerializer):
    """
    A category as sent inside a place. ``name`` is enough to pick one of the user's
    categories, by name or display name; a new one gets the name as its display name.
    """

    class Meta(CategorySerializer.Meta):
        extra_kwargs = {'display_name': {'required': False}, 'icon': {'required': False}}


class LocationSerializer(MediaFieldsMixin, CoordinateSerializerMixin, CustomModelSerializer):
    images = serializers.SerializerMethodField()
    visits = LocationVisitSerializer(many=True, read_only=False, required=False)
    attachments = AttachmentSerializer(many=True, read_only=True)
    category = LocationCategorySerializer(read_only=False, required=False)
    is_visited = serializers.SerializerMethodField()
    country = CountrySerializer(read_only=True, allow_null=True)
    region = RegionSerializer(read_only=True, allow_null=True)
    city = CitySerializer(read_only=True, allow_null=True)
    collections = serializers.PrimaryKeyRelatedField(
        many=True, 
        queryset=Collection.objects.all(), 
        required=False
    )
    trails = TrailSerializer(many=True, read_only=True, required=False)
    user = serializers.SerializerMethodField(help_text='The owner. The owner themselves also sees their account fields.')
    created_by_you = serializers.SerializerMethodField(help_text='Whether you added the place (see `added_by` for who else is told).')
    added_by = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    rating_summary = serializers.SerializerMethodField()

    class Meta:
        model = Location
        fields = [
            'id', 'name', 'description', 'rating', 'rating_summary', 'tags', 'location', 
            'is_public', 'collections', 'created_at', 'updated_at', 'images', 'link', 'longitude', 
            'latitude', 'visits', 'is_visited', 'category', 'attachments', 'user', 'created_by_you', 'added_by', 'can_delete', 'can_edit', 'city', 'country', 'region', 'trails',
            'price', 'price_currency'
        ]
        read_only_fields = [
            'id', 'created_at', 'updated_at', 'user', 'created_by_you', 'added_by', 'can_delete', 'can_edit', 'is_visited',
        ]

    @extend_schema_field(LocationImageSerializer(many=True))
    def get_images(self, instance):
        """
        The gallery: the location's own photos, then the photos of the visits the reader sees there
        (``shown_visit_ids``), oldest visit first, each naming its visit. In a published story, the
        photos of that trip's visits instead, everyone's (``gallery.story_visit_ids``, once per story).
        Reads what ``optimize_locations`` loaded, so a list costs no query per photo.
        """
        from adventures.services.gallery import gallery_photos, story_visit_ids

        if self.context.get('story_trip') is not None:
            if '_story_visit_ids' not in self.context:
                self.context['_story_visit_ids'] = story_visit_ids(self.context['story_trip'])
            shown = self.context['_story_visit_ids']
        else:
            shown = shown_visit_ids(self, instance)
        data = LocationImageSerializer(gallery_photos(instance, shown), many=True, context=self.context).data
        return [photo for photo in data if photo is not None]

    @extend_schema_field(serializers.BooleanField())
    def get_created_by_you(self, instance):
        return is_created_by_viewer(self, instance)

    @extend_schema_field(RatingSummarySerializer)
    def get_rating_summary(self, instance):
        return rating_summary(self, instance)

    @extend_schema_field(serializers.JSONField(allow_null=True, help_text=ADDED_BY_HELP))
    def get_added_by(self, instance):
        return added_by_for_viewer(self, instance)

    @extend_schema_field(serializers.BooleanField(help_text=CAN_DELETE_HELP))
    def get_can_delete(self, instance):
        return can_delete_for_viewer(self, instance)

    @extend_schema_field(serializers.BooleanField(help_text=CAN_EDIT_HELP))
    def get_can_edit(self, instance):
        return can_edit_for_viewer(self, instance)

    @extend_schema_field(PublicProfileSerializer(allow_null=True))
    def get_user(self, instance):
        """The owner's profile. Only the owner sees their own account details (password settings, sharing counts)."""
        if not instance.user_id:
            return None
        request = self.context.get('request')
        viewer = getattr(request, 'user', None)
        viewer_is_owner = bool(viewer and viewer.is_authenticated and viewer.id == instance.user_id)

        def owner_details():
            data = CustomUserDetailsSerializer(instance.user, context=self.context).data
            return data if viewer_is_owner else without_private_fields(data)

        # The same owner repeats on every place in a list: build their payload once.
        return memoized_count(self, f'user_details_{viewer_is_owner}', instance.user_id, owner_details)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        is_nested = self.context.get('nested', False)
        allowed_nested_fields = set(self.context.get('allowed_nested_fields', []))

        if not is_nested:
            # CustomModelSerializer writes the owner as a uuid; a place shows the whole profile.
            representation['user'] = self.get_user(instance)
        else:
            # Slim representation for nested contexts, but keep allowed fields
            fields_to_remove = [
                'visits', 'attachments', 'trails', 'collections',
                'user', 'created_by_you', 'added_by', 'can_delete', 'can_edit', 'city', 'country', 'region'
            ]
            for field in fields_to_remove:
                # Keep field if explicitly allowed for nested mode
                if field not in allowed_nested_fields:
                    representation.pop(field, None)

        return known_collections(self, instance, representation)


    def validate_collections(self, collections):
        """Validate that collections are compatible with the location being created/updated"""
        
        if not collections:
            return collections
            
        user = self.context['request'].user
        # A guest link has no account: the view checks it may edit each collection (``can_edit``),
        # and a place it creates belongs to the collection's owner.
        guest = not getattr(user, 'is_authenticated', False)

        # Get the location being updated (if this is an update operation)
        if self.instance:
            location_owner = getattr(self.instance, 'user', None)
        else:
            location_owner = list(collections)[0].user if guest else user
        
        # For updates, we need to check if collections are being added or removed
        current_collections = set(self.instance.collections.all()) if self.instance else set()
        new_collections_set = set(collections)
        
        collections_to_add = new_collections_set - current_collections
        collections_to_remove = current_collections - new_collections_set
        
        # Validate collections being added
        for collection in collections_to_add:
            
            # Check if user has permission to use this collection
            user_has_shared_access = guest or collection.shared_with.filter(id=user.id).exists()

            if collection.user != user and not user_has_shared_access:
                raise serializers.ValidationError(
                    "The requested collection does not belong to the current user."
                )
            
            # Check location owner compatibility - both directions
            if collection.user != location_owner:
                
                # If user owns the collection but not the location, location owner must have shared access
                if collection.user == user:
                    location_owner_has_shared_access = collection.shared_with.filter(id=location_owner.id).exists() if location_owner else False
                    
                    if not location_owner_has_shared_access:
                        raise serializers.ValidationError(
                            f"Locations must be associated with collections owned by the same user or shared collections. Collection owner: {collection.user.username} Location owner: {location_owner.username if location_owner else 'None'}"
                        )
                
                # If using someone else's collection, location owner must have shared access
                else:
                    location_owner_has_shared_access = collection.shared_with.filter(id=location_owner.id).exists() if location_owner else False
                    
                    if not location_owner_has_shared_access:
                        raise serializers.ValidationError(
                            "Location cannot be added to collection unless the location owner has shared access to the collection."
                        )
        
        # Links to collections the requester is not told about are kept by the view, not removed.
        if collections_to_remove:
            from adventures.services.visit_access import known_collection_ids
            known = set(known_collection_ids(self.context['request'], self.instance))
            collections_to_remove = {c for c in collections_to_remove if c.pk in known}

        # Validate collections being removed - allow if user owns the collection OR owns the location
        for collection in collections_to_remove:
            user_owns_collection = collection.user == user
            user_owns_location = location_owner == user if location_owner else False
            user_has_shared_access = collection.shared_with.filter(id=user.id).exists()
            
            if not (user_owns_collection or user_owns_location or user_has_shared_access):
                raise serializers.ValidationError(
                    "You don't have permission to remove this location from one of the collections it's linked to."
                )
        
        return collections

    def validate_category(self, category_data):
        if isinstance(category_data, Category):
            return category_data
        if category_data:
            user = self.context['request'].user
            name = category_data.get('name', '').strip()
            if not getattr(user, 'is_authenticated', False):
                # A guest link has no categories; the place owner's is picked on save.
                category_data['name'] = name.lower()
                return category_data
            # The UI only shows display names, so a client may send "Tours & Activities" for
            # the category named "tour". Match either, ignoring case, before creating one (#1307).
            categories = Category.objects.filter(user=user)
            existing_category = (
                categories.filter(name=name.lower()).first()
                or categories.filter(display_name__iexact=name).first()
            )
            if existing_category:
                return existing_category
            category_data['name'] = name.lower()
        return category_data
    
    def get_or_create_category(self, category_data, owner=None):
        """
        The category to put on a place, from the place owner's own categories. ``owner``
        is the place owner; it differs from the requester when a collaborator creates a
        place inside someone else's collection, and a place can only use its owner's
        categories.
        """
        user = owner or self.context['request'].user

        if isinstance(category_data, Category):
            if category_data.user_id == user.pk:
                return category_data
            name = category_data.name.lower()
            display_name = category_data.display_name
            icon = category_data.icon
        elif isinstance(category_data, dict):
            name = category_data.get('name', '').lower()
            display_name = category_data.get('display_name', name)
            icon = category_data.get('icon', '🌍')

        category, created = Category.objects.get_or_create(
            user=user,
            name=name,
            defaults={
                'display_name': display_name,
                'icon': icon
            }
        )
        return category
    
    @extend_schema_field(serializers.BooleanField())
    def get_is_visited(self, obj):
        # A view that knows whose status to show (a profile: its owner's) annotates it.
        annotated = getattr(obj, 'annotated_is_visited', None)
        if annotated is not None:
            return bool(annotated)
        return obj.is_visited_status(perspective_user(self.context.get('request'), obj))

    def create(self, validated_data):
        validated_data = self._pop_lat_lon(validated_data)
        category_data = validated_data.pop('category', None)
        collections_data = validated_data.pop('collections', [])
        visits_data = validated_data.pop('visits', [])
        
        location = Location.objects.create(**validated_data)

        # Handle category
        if category_data:
            category = self.get_or_create_category(category_data, owner=location.user)
            location.category = category
        
        # Handle collections - set after location is saved
        if collections_data:
            location.collections.set(collections_data)
            
        location.save()
        if visits_data:
            self._sync_visits(location, visits_data, self.context['request'])

        return location

    @transaction.atomic
    def update(self, instance, validated_data):
        validated_data = self._pop_lat_lon(validated_data)
        category_data = validated_data.pop('category', None)
        visits_data = validated_data.pop('visits', None)
        collections_data = validated_data.pop('collections', None)

        # Update regular fields
        for attr, value in validated_data.items():
            setattr(instance, attr, value)

        # A place only uses its owner's categories, whoever edits it (the view checks they may).
        if category_data:
            instance.category = self.get_or_create_category(category_data, owner=instance.user)

        # Save the location first so that user-supplied field values (including
        # is_public) are persisted before the m2m_changed signal fires.
        instance.save()

        # Handle collections - only update if collections were provided.
        # NOTE: .set() triggers the m2m_changed signal which may override
        # is_public based on collection publicity.  By saving first we ensure
        # the user's explicit value reaches the DB before the signal runs.
        if collections_data is not None:
            instance.collections.set(collections_data)

        # Handle visits - the list sent is the full set for this place
        if visits_data is not None:
            self._sync_visits(instance, visits_data, self.context['request'])

        return instance

    @staticmethod
    def _sync_visits(location, visits_data, request):
        """
        Make the place's visits match ``visits_data``. A visit sent with the id of one of
        this place's visits is updated; the rest are created, with the person saving as their
        traveler, as ``POST /api/visits/`` does; visits left out are deleted
        one by one so their photos and files go with them, except that a visit others travelled
        on only loses the person saving, and one they are not on stays as it is (see
        ``travelers.detach_if_traveler``). An id that does not belong to this place, or names a
        visit they may not see (``visit_access``), is ignored, never adopted. Changing a visit
        they may not change is a 403 ``visit_not_editable``; sending it back unchanged is not.
        """
        from adventures.services.day_plan.visit_sync import move_stop_to_visit
        from adventures.services.visited import ensure_not_in_future
        from adventures.services.visit_access import (
            ensure_can_change_visit,
            ensure_can_move_trip_visit,
            ensure_visit_in_trip_dates,
            visible_visit_ids,
        )

        user = request.user
        existing = {visit.id: visit for visit in location.visits.all()}
        hidden = set()
        if not (user.is_authenticated and user.pk == location.user_id):
            shown = visible_visit_ids(request, [location.pk])
            hidden = {pk for pk in existing if pk not in shown}
            existing = {pk: visit for pk, visit in existing.items() if pk in shown}
        kept = set()
        for visit_data in visits_data:
            visit_data = dict(visit_data)
            visit_id = visit_data.pop('id', None)
            visit_data.pop('location', None)
            if visit_id in hidden:
                continue
            visit = existing.get(visit_id)
            if visit is None:
                ensure_not_in_future(
                    visit_data.get('start_date'), visit_data.get('timezone'), end=visit_data.get('end_date'),
                )
                ensure_visit_in_trip_dates(
                    request, location, visit_data.get('start_date'), visit_data.get('end_date'),
                    visit_data.get('timezone'),
                )
                visit = Visit.objects.create(location=location, created_by=travelers.account_of(user), **visit_data)
                # The owner default covers a guest link, which has no account to name.
                if getattr(user, 'is_authenticated', False) and user.pk != location.user_id:
                    travelers.set_travelers(visit, [user], user, fresh=True)
                continue
            kept.add(visit.id)
            changed = {attr: value for attr, value in visit_data.items() if getattr(visit, attr) != value}
            if not changed:
                continue
            ensure_can_change_visit(request, visit)
            if changed.keys() & {'start_date', 'end_date', 'timezone'}:
                ensure_can_move_trip_visit(request, visit)
                ensure_not_in_future(
                    visit_data.get('start_date', visit.start_date), visit_data.get('timezone', visit.timezone),
                    end=visit_data.get('end_date', visit.end_date),
                )
                ensure_visit_in_trip_dates(
                    request, location, visit_data.get('start_date', visit.start_date),
                    visit_data.get('end_date', visit.end_date), visit_data.get('timezone', visit.timezone),
                    visit.collection,
                )
            for attr, value in changed.items():
                setattr(visit, attr, value)
            visit.save()
            if changed.keys() & {'start_date', 'end_date', 'timezone'}:
                move_stop_to_visit(visit)
        for visit_id, visit in existing.items():
            if visit_id not in kept:
                travelers.detach_if_traveler(visit, user)


class MapPinSerializer(CoordinateSerializerMixin, serializers.ModelSerializer):
    is_visited = serializers.SerializerMethodField()
    category = CategorySerializer(read_only=True, required=False)
    
    class Meta:
        model = Location
        fields = ['id', 'name', 'latitude', 'longitude', 'is_visited', 'category']
        read_only_fields = ['id', 'name', 'latitude', 'longitude', 'is_visited', 'category']
    
    @extend_schema_field(serializers.BooleanField())
    def get_is_visited(self, obj):
        annotated = getattr(obj, 'annotated_is_visited', None)
        if annotated is not None:
            return bool(annotated)
        return obj.is_visited_status(perspective_user(self.context.get('request'), obj))


# --- Requests and responses of the location endpoints ------------------------------------

LOCATION_ORDERING = ['name', '-name', 'updated_at', '-updated_at', 'date', '-date', 'rating', '-rating',
                     'created_at', '-created_at']


class LocationListQuerySerializer(serializers.Serializer):
    category = serializers.CharField(
        required=False, help_text='Comma-separated category names. All categories by default.'
    )
    is_visited = serializers.BooleanField(
        required=False, allow_null=True, default=None,
        help_text='`true`: only places with a started visit you travelled on. `false`: only places without one.',
    )
    in_collection = serializers.BooleanField(
        required=False, allow_null=True, default=None,
        help_text='`true`: only places in at least one collection. `false`: only places in none.',
    )
    q = serializers.CharField(
        required=False, allow_blank=True,
        help_text='Only places whose name, description or address contains this text (case-insensitive).',
    )
    country = serializers.CharField(
        required=False, allow_blank=True, help_text='Only places in this country, by its two-letter code (e.g. `FR`).'
    )
    region = serializers.CharField(
        required=False, allow_blank=True, help_text='Only places in this region, by its id (e.g. `FR-IDF`).'
    )
    ownership = serializers.ChoiceField(
        choices=['all', 'owned', 'shared'], default='all',
        help_text='`owned`: only locations you own. `shared`: only ones owned by someone else that you travelled '
        'to or reach through a collection you belong to.',
    )
    ordering = serializers.ChoiceField(
        choices=LOCATION_ORDERING, default='-updated_at',
        help_text='`date` sorts by the latest visit you travelled on and `rating` by the average of its visit '
        "ratings, else the location's own rating (`rating_summary`); places without one come last.",
    )


class LocationDuplicateRequestSerializer(serializers.Serializer):
    collection = serializers.UUIDField(
        required=False, allow_null=True, help_text='Put the copy in this collection (you must be able to edit it).'
    )
    take_my_visits = serializers.BooleanField(
        default=False,
        help_text=(
            'Move your visits to the copy, which keeps the original name, and take you off the '
            "original's visits. Not for a location you own."
        ),
    )


class DuplicateCheckSerializer(serializers.Serializer):
    name = serializers.CharField(required=False, allow_blank=True, default='')
    latitude = serializers.FloatField(required=False, allow_null=True, min_value=-90, max_value=90)
    longitude = serializers.FloatField(required=False, allow_null=True, min_value=-180, max_value=180)
    location = serializers.CharField(required=False, allow_blank=True, allow_null=True, help_text='The address label.')
    exclude_id = serializers.UUIDField(required=False, allow_null=True, help_text='Ignore this location (the one being edited).')

    def validate(self, attrs):
        if not attrs.get('name', '').strip() and attrs.get('latitude') is None and attrs.get('longitude') is None:
            raise serializers.ValidationError('Send a name or coordinates.')
        return attrs


class DuplicateMatchSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    location = serializers.CharField(allow_null=True)
    latitude = serializers.FloatField(allow_null=True)
    longitude = serializers.FloatField(allow_null=True)
    category = CategorySerializer(allow_null=True)
    owner = serializers.UUIDField(
        help_text="The owner's uuid. Adding it to a collection needs them to own it or be a member."
    )
    is_visited = serializers.BooleanField(help_text='You travelled on a visit here that has started.')
    visit_count = serializers.IntegerField()
    score = serializers.FloatField(help_text='How likely it is the same place, 0 to 1.')
    distance_meters = serializers.FloatField(allow_null=True)
    reasons = serializers.ListField(child=serializers.CharField(), help_text='Why it matched, e.g. `name`, `nearby`.')


class DuplicateCheckResultSerializer(serializers.Serializer):
    matches = DuplicateMatchSerializer(many=True)


class LocationSuggestQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default='', help_text='Search by name (2+ characters).')
    collection = serializers.UUIDField(
        required=False, help_text='Sort by distance from the middle of this collection.'
    )
    limit = serializers.IntegerField(default=24, min_value=1, max_value=50)
    offset = serializers.IntegerField(default=0, min_value=0)


class LocationSuggestResponseSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    results = MapPinSerializer(many=True)
    anchored = serializers.BooleanField(help_text='True when sorted by distance from the collection.')


class CollectionMembershipQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, default='', help_text='Filter collections by name.')


class PlacementSerializer(serializers.Serializer):
    day_index = serializers.IntegerField(allow_null=True, help_text='The day it is on, or null for ideas and trip-wide.')
    is_global = serializers.BooleanField(help_text='Placed for the whole trip.')


class CollectionMembershipSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    is_shared = serializers.BooleanField(help_text='True when someone else owns the collection.')
    owner_name = serializers.CharField()
    role = serializers.CharField(allow_null=True, help_text='Your role: `owner`, `editor` or `viewer`.')
    is_linked = serializers.BooleanField(help_text='Whether the place is in the collection.')
    can_link = serializers.BooleanField()
    can_unlink = serializers.BooleanField()
    placements = PlacementSerializer(many=True, help_text='Where it sits in the day plan.')


class CollectionLinkResultSerializer(serializers.Serializer):
    linked = serializers.BooleanField()
    removed_placements = serializers.IntegerField(
        required=False, help_text='On unlink: itinerary placements of the place that were removed.'
    )


class ShareImageQuerySerializer(serializers.Serializer):
    download = serializers.BooleanField(default=False, help_text='Send as an attachment instead of inline.')


class TravelerCandidatesQuerySerializer(serializers.Serializer):
    collection = serializers.UUIDField(
        required=False,
        help_text='Only the people of this trip (its owner and members), plus the location owner: who Log visit '
        'can name. It must hold the location and you must be its owner or a member.',
    )


class SunTimesQuerySerializer(serializers.Serializer):
    date = serializers.DateField(help_text='YYYY-MM-DD.')


class SunTimesSerializer(serializers.Serializer):
    date = serializers.DateField()
    sunrise = serializers.CharField(help_text='Local time at the place, e.g. `6:12:03 AM`.')
    sunset = serializers.CharField()
