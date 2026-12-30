"""Trails, activities, and visits."""

import logging
from adventures.serializers.common import _build_profile_pic_url
from adventures.services.travelers import visible_travelers
from adventures.services.visit_ratings import rating_summaries
from adventures.models import Activity, Collection, Trail, Visit
from djmoney.money import Money
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from core.serializers import CustomModelSerializer, reject_end_before_start
from core.public_url import build_media_url
from adventures.utils.geojson import cached_gpx_geojson
from adventures.utils.sports_types import SPORT_TYPE_CHOICES
from core.dates import ensure_aware_utc, normalize_all_day_visit_dates
from adventures.serializers.geo_fields import ActivityCoordinateMixin
from adventures.serializers.media import MediaFieldsMixin
from integrations.facade import (
    build_wanderer_trail_view_url,
    extract_wanderer_author_from_trail,
    fetch_trail_by_id,
    fetch_trail_geojson,
    is_trail_id,
    wanderer_integration_for,
)

logger = logging.getLogger(__name__)


def _loaded_trail_ids(value, depth=3):
    """
    Ids of the trails already loaded under ``value`` (a model, a list, or an evaluated queryset),
    following prefetched relations ``depth`` levels down. Never runs a query.
    """
    from django.db import models

    ids = set()
    seen = set()
    stack = [(value, depth)]
    while stack:
        current, level = stack.pop()
        if isinstance(current, Trail):
            ids.add(current.pk)
            continue
        if isinstance(current, models.QuerySet):
            current = current._result_cache
        if isinstance(current, (list, tuple)):
            stack.extend((child, level) for child in current)
        elif isinstance(current, models.Model) and level > 0 and id(current) not in seen:
            seen.add(id(current))
            for cached in getattr(current, '_prefetched_objects_cache', {}).values():
                stack.append((cached, level - 1))
    return ids


def readable_trail_activity_counts(context, trail_ids):
    """
    Linked-activity counts for ``trail_ids``, counting only activities the requester may read
    (``visit_access.readable_activities_q``). Counts are kept in the serializer context, so a
    trail is counted once per response; the trails already loaded under the response's root
    are counted with the first ones, so a page of locations needs one query.
    """
    from django.db.models import Count

    from adventures.services.visit_access import readable_activities_q

    memo = context.setdefault('_trail_activity_counts', {}) if isinstance(context, dict) else {}
    missing = {pk for pk in trail_ids if pk is not None and pk not in memo}
    if missing:
        rows = (
            Activity.objects.filter(readable_activities_q(context.get('request')), trail_id__in=missing)
            .values('trail_id')
            .annotate(n=Count('pk'))
        )
        found = {row['trail_id']: row['n'] for row in rows}
        for pk in missing:
            memo[pk] = found.get(pk, 0)
    return memo


def _response_trail_ids(serializer):
    """The trails loaded under the response's root instance, found once per response."""
    context = serializer.context
    if isinstance(context, dict) and '_response_trail_ids' in context:
        return context['_response_trail_ids']
    ids = _loaded_trail_ids(getattr(serializer.root, 'instance', None))
    if isinstance(context, dict):
        context['_response_trail_ids'] = ids
    return ids


class TrailListSerializer(serializers.ListSerializer):
    """Counts the activities of every trail in the list (and the response) before any is shown."""

    def to_representation(self, data):
        from django.db import models

        # As DRF does: a related manager is read with .all() (the prefetch cache); a queryset is iterated.
        items = list(data.all() if isinstance(data, models.manager.BaseManager) else data)
        if items:
            readable_trail_activity_counts(
                self.context, {trail.pk for trail in items} | _response_trail_ids(self)
            )
        return super().to_representation(items)


class TrailSerializer(CustomModelSerializer):
    provider = serializers.SerializerMethodField()
    wanderer_data = serializers.SerializerMethodField()
    wanderer_link = serializers.SerializerMethodField()
    geojson = serializers.SerializerMethodField(read_only=True)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._wanderer_integration_cache = {}
    
    class Meta:
        model = Trail
        list_serializer_class = TrailListSerializer
        fields = [
            'id', 'user', 'name', 'location', 'day', 'collection', 'span_end_index', 'day_index',
            'created_at', 'link',
            'wanderer_id', 'wanderer_author_username', 'wanderer_author_domain',
            'provider', 'wanderer_data', 'wanderer_link', 'geojson', 'activity_count',
        ]
        read_only_fields = ['id', 'created_at', 'user', 'provider', 'wanderer_link', 'day_index', 'activity_count']

    day_index = serializers.SerializerMethodField()
    activity_count = serializers.SerializerMethodField(
        help_text=(
            'How many activities you can see are linked to this trail: those on visits you can see, and on '
            'days or in Ideas of trips you are on. Deleting the trail keeps them, unlinked.'
        )
    )

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_day_index(self, obj):
        return obj.day.index if obj.day_id else None

    @extend_schema_field(serializers.IntegerField())
    def get_activity_count(self, obj):
        ids = {obj.pk} | _response_trail_ids(self)
        return readable_trail_activity_counts(self.context, ids).get(obj.pk, 0)

    def validate_wanderer_id(self, value):
        # An id stored before this check may be sent back unchanged.
        if value and value != getattr(self.instance, 'wanderer_id', None) and not is_trail_id(value):
            raise serializers.ValidationError('That is not a Wanderer trail id.')
        return value

    def validate(self, attrs):
        instance = getattr(self, 'instance', None)
        location = attrs.get('location', getattr(instance, 'location', None) if instance else None)
        day = attrs.get('day', getattr(instance, 'day', None) if instance else None)
        collection = attrs.get('collection', getattr(instance, 'collection', None) if instance else None)
        if sum(parent is not None for parent in (location, day, collection)) != 1:
            raise serializers.ValidationError(
                'A trail belongs to a location, a trip day, or Ideas.'
            )
        span = attrs.get('span_end_index', getattr(instance, 'span_end_index', None) if instance else None)
        if span is not None and day is None:
            raise serializers.ValidationError({'span_end_index': 'Only a trail on a day can span days.'})
        if span is not None and day is not None and span < day.index:
            raise serializers.ValidationError({'span_end_index': 'A span cannot end before it starts.'})
        return attrs

    def _get_wanderer_integration(self, user):
        """Cache wanderer integration to avoid multiple database queries"""
        if user.id not in self._wanderer_integration_cache:
            self._wanderer_integration_cache[user.id] = wanderer_integration_for(user)
        return self._wanderer_integration_cache[user.id]

    def _ensure_wanderer_author_fields(self, obj, integration, trail_data=None):
        """Backfill username/domain from Wanderer API when missing on existing trails."""
        if not obj.wanderer_id or not integration:
            return obj.wanderer_author_username, obj.wanderer_author_domain

        username = (obj.wanderer_author_username or '').strip() or None
        domain = (obj.wanderer_author_domain or '').strip() or None
        if username and domain:
            return username, domain


        if trail_data is None:
            try:
                trail_data = fetch_trail_by_id(integration, obj.wanderer_id)
            except Exception as exc:
                logger.warning(
                    "Could not fetch Wanderer trail %s for author backfill: %s",
                    obj.wanderer_id,
                    exc,
                )
                return username, domain

        resolved_username, resolved_domain = extract_wanderer_author_from_trail(trail_data)
        username = username or resolved_username
        domain = domain or resolved_domain

        updates = {}
        if username and username != obj.wanderer_author_username:
            updates['wanderer_author_username'] = username
            obj.wanderer_author_username = username
        if domain and domain != obj.wanderer_author_domain:
            updates['wanderer_author_domain'] = domain
            obj.wanderer_author_domain = domain
        if updates:
            Trail.objects.filter(pk=obj.pk).update(**updates)

        return username, domain

    def _build_wanderer_link(self, obj, integration, trail_data=None):
        if not obj.wanderer_id or not integration:
            return None


        username, domain = self._ensure_wanderer_author_fields(
            obj, integration, trail_data=trail_data
        )
        if not username or not domain:
            return None

        try:
            return build_wanderer_trail_view_url(
                integration.server_url,
                obj.wanderer_id,
                username,
                domain,
            )
        except Exception as exc:
            logger.warning(
                "Could not build Wanderer link for trail %s: %s",
                obj.wanderer_id,
                exc,
            )
            return None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_provider(self, obj):
        if obj.wanderer_id:
            return 'Wanderer'
        # check the link to get the provider such as Strava, AllTrails, etc.
        if obj.link:
            if 'strava' in obj.link:
                return 'Strava'
            elif 'alltrails' in obj.link:
                return 'AllTrails'
            elif 'komoot' in obj.link:
                return 'Komoot'
            elif 'outdooractive' in obj.link:
                return 'Outdooractive'
        return 'External Link'
    
    @extend_schema_field(serializers.JSONField(allow_null=True))
    def get_wanderer_data(self, obj):
        # The published story shows a trail's name and link, never Wanderer's own data.
        if not obj.wanderer_id or self.context.get('story'):
            return None

        integration = self._get_wanderer_integration(obj.user)
        if not integration:
            return None

        if hasattr(obj, '_wanderer_data'):
            return obj._wanderer_data


        try:
            trail_data = fetch_trail_by_id(integration, obj.wanderer_id)
            if not trail_data:
                return None
            obj._wanderer_data = trail_data
            self._ensure_wanderer_author_fields(obj, integration, trail_data=trail_data)
            obj._wanderer_link = self._build_wanderer_link(
                obj, integration, trail_data=trail_data
            )
            return trail_data
        except Exception as e:
            logger.error("Error fetching Wanderer trail data for %s: %s", obj.wanderer_id, e)
            return None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_wanderer_link(self, obj):
        if not obj.wanderer_id:
            return None

        integration = self._get_wanderer_integration(obj.user)
        if not integration:
            return None

        if hasattr(obj, '_wanderer_link') and obj._wanderer_link:
            return obj._wanderer_link

        return self._build_wanderer_link(obj, integration)

    @extend_schema_field(serializers.JSONField(allow_null=True, help_text='The GPX track as GeoJSON.'))
    def get_geojson(self, obj):
        if not obj.wanderer_id or self.context.get('story'):
            return None

        integration = self._get_wanderer_integration(obj.user)
        if not integration:
            return None


        trail_data = getattr(obj, '_wanderer_data', None)
        try:
            return fetch_trail_geojson(
                integration,
                obj.wanderer_id,
                trail_data=trail_data,
            )
        except Exception as exc:
            logger.warning(
                "Could not fetch GeoJSON for Wanderer trail %s: %s",
                obj.wanderer_id,
                exc,
            )
            return None

    def _sync_wanderer_author_fields(self, validated_data, user):
        wanderer_id = validated_data.get('wanderer_id')
        if wanderer_id is None:
            return validated_data
        if not wanderer_id:
            validated_data['wanderer_author_username'] = None
            validated_data['wanderer_author_domain'] = None
            return validated_data

        username = (validated_data.get('wanderer_author_username') or '').strip() or None
        domain = (validated_data.get('wanderer_author_domain') or '').strip().lstrip('@') or None

        if username and domain:
            validated_data['wanderer_author_username'] = username
            validated_data['wanderer_author_domain'] = domain
            return validated_data

        integration = self._get_wanderer_integration(user)
        if not integration:
            return validated_data


        try:
            trail_data = fetch_trail_by_id(integration, wanderer_id)
            resolved_username, resolved_domain = extract_wanderer_author_from_trail(trail_data)
            if resolved_username:
                validated_data['wanderer_author_username'] = resolved_username
            if resolved_domain:
                validated_data['wanderer_author_domain'] = resolved_domain
        except Exception as exc:
            logger.warning(
                "Could not resolve Wanderer author for trail %s: %s",
                wanderer_id,
                exc,
            )

        return validated_data

    def create(self, validated_data):
        user = validated_data.get('user')
        if user:
            validated_data = self._sync_wanderer_author_fields(validated_data, user)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        if 'wanderer_id' in validated_data or (
            'wanderer_author_username' in validated_data
            or 'wanderer_author_domain' in validated_data
        ):
            merged = {
                'wanderer_id': validated_data.get('wanderer_id', instance.wanderer_id),
                'wanderer_author_username': validated_data.get(
                    'wanderer_author_username',
                    instance.wanderer_author_username,
                ),
                'wanderer_author_domain': validated_data.get(
                    'wanderer_author_domain',
                    instance.wanderer_author_domain,
                ),
            }
            merged = self._sync_wanderer_author_fields(merged, instance.user)
            validated_data['wanderer_author_username'] = merged.get('wanderer_author_username')
            validated_data['wanderer_author_domain'] = merged.get('wanderer_author_domain')
        return super().update(instance, validated_data)


class ActivitySerializer(ActivityCoordinateMixin, CustomModelSerializer):
    geojson = serializers.SerializerMethodField()
    day_index = serializers.SerializerMethodField()
    promoted_visit = serializers.SerializerMethodField()
    promoted_location = serializers.SerializerMethodField()
    visit_location = serializers.UUIDField(source='visit.location_id', read_only=True, allow_null=True)
    day_collection = serializers.UUIDField(source='day.collection_id', read_only=True, allow_null=True)

    class Meta:
        model = Activity
        fields = [
            'id', 'user', 'visit', 'day', 'collection', 'trail', 'gpx_file', 'name', 'sport_type',
            'distance', 'moving_time', 'elapsed_time', 'rest_time', 'elevation_gain',
            'elevation_loss', 'elev_high', 'elev_low', 'start_date', 'start_date_local',
            'timezone', 'average_speed', 'max_speed', 'average_cadence', 'average_heart_rate',
            'max_heart_rate', 'calories',
            'start_lat', 'start_lng', 'end_lat', 'end_lng', 'external_service_id', 'source_attribution',
            'geojson', 'day_index', 'promoted_activity', 'promoted_visit', 'promoted_location',
            'visit_location', 'day_collection',
        ]
        read_only_fields = ['id', 'user', 'promoted_activity', 'day_index', 'promoted_visit', 'promoted_location']

    def validate(self, attrs):
        instance = getattr(self, 'instance', None)
        visit = attrs.get('visit', getattr(instance, 'visit', None) if instance else None)
        day = attrs.get('day', getattr(instance, 'day', None) if instance else None)
        collection = attrs.get('collection', getattr(instance, 'collection', None) if instance else None)
        if sum(parent is not None for parent in (visit, day, collection)) != 1:
            raise serializers.ValidationError(
                'An activity belongs to a visit, a trip day, or Ideas.'
            )
        return attrs

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_day_index(self, obj):
        return obj.day.index if obj.day_id else None

    @extend_schema_field(serializers.UUIDField(allow_null=True))
    def get_promoted_visit(self, obj):
        copy = obj.promoted_activity if obj.promoted_activity_id else None
        if copy is None or not copy.visit_id:
            return None
        return str(copy.visit_id)

    @extend_schema_field(serializers.UUIDField(allow_null=True))
    def get_promoted_location(self, obj):
        copy = obj.promoted_activity if obj.promoted_activity_id else None
        if copy is None or not copy.visit_id or not copy.visit.location_id:
            return None
        return str(copy.visit.location_id)

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if instance.gpx_file:
            representation['gpx_file'] = build_media_url(instance.gpx_file.name)
        return representation
    
    @extend_schema_field(serializers.JSONField(allow_null=True, help_text='The GPX track as GeoJSON.'))
    def get_geojson(self, obj):
        # In the story, tracks are shown only when the owner turned the GPX group on.
        if self.context.get('story') and not self.context.get('story_gpx'):
            return None
        return cached_gpx_geojson(obj.gpx_file)


class ActivityAnalyzeRequestSerializer(serializers.Serializer):
    file = serializers.FileField(help_text='A GPX, FIT, TCX, KML or KMZ file.')


class ActivityAnalysisValuesSerializer(serializers.Serializer):
    """The activity fields a track file can fill, in meters, seconds and m/s. Missing ones are left out."""

    name = serializers.CharField(required=False)
    sport_type = serializers.ChoiceField(choices=SPORT_TYPE_CHOICES, required=False)
    distance = serializers.FloatField(required=False, help_text='Meters.')
    moving_time = serializers.DurationField(required=False)
    elapsed_time = serializers.DurationField(required=False)
    rest_time = serializers.DurationField(required=False)
    elevation_gain = serializers.FloatField(required=False, help_text='Meters.')
    elevation_loss = serializers.FloatField(required=False, help_text='Meters.')
    elev_high = serializers.FloatField(required=False, help_text='Meters.')
    elev_low = serializers.FloatField(required=False, help_text='Meters.')
    start_date = serializers.DateTimeField(required=False, help_text='UTC.')
    average_speed = serializers.FloatField(required=False, help_text='Meters per second.')
    max_speed = serializers.FloatField(required=False, help_text='Meters per second.')
    average_cadence = serializers.FloatField(required=False)
    average_heart_rate = serializers.FloatField(required=False, help_text='Beats per minute.')
    max_heart_rate = serializers.FloatField(required=False, help_text='Beats per minute.')
    calories = serializers.FloatField(required=False)
    start_lat = serializers.FloatField(required=False)
    start_lng = serializers.FloatField(required=False)
    end_lat = serializers.FloatField(required=False)
    end_lng = serializers.FloatField(required=False)


class ActivityAnalysisSerializer(serializers.Serializer):
    """What an activity file contains, without saving anything."""

    values = ActivityAnalysisValuesSerializer(help_text='The fields the file can fill.')
    sources = serializers.DictField(
        child=serializers.ChoiceField(choices=['device', 'computed']),
        help_text="Where each value came from: a total the device or provider reported (`device`), "
        "or worked out from the track points (`computed`).",
    )
    format = serializers.ChoiceField(choices=['gpx', 'fit', 'tcx', 'kml'], help_text='The detected file format.')
    point_count = serializers.IntegerField(help_text='Recorded positions in the file.')
    has_timestamps = serializers.BooleanField(help_text='Without timestamps there are no times or speeds.')
    has_elevation = serializers.BooleanField()
    utc_offset_minutes = serializers.IntegerField(
        allow_null=True, help_text="The recording device's offset from UTC, when the file says (FIT)."
    )
    warnings = serializers.ListField(
        child=serializers.ChoiceField(choices=['no_timestamps', 'no_elevation']),
        help_text='Things the file lacks that the review form should mention.',
    )
    geojson = serializers.JSONField(allow_null=True, help_text='The track as GeoJSON, with elevation as the third coordinate.')


class TravelerSerializer(serializers.Serializer):
    """A person who travelled on a visit, or who could be named as one."""

    uuid = serializers.UUIDField()
    username = serializers.CharField()
    first_name = serializers.CharField(allow_blank=True)
    last_name = serializers.CharField(allow_blank=True)
    profile_pic = serializers.SerializerMethodField()

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_profile_pic(self, obj):
        return _build_profile_pic_url(obj)


class VisitTravelerSerializer(TravelerSerializer):
    """A traveler on a visit."""


class VisitSerializer(MediaFieldsMixin, serializers.ModelSerializer):
    """A visit to a location: when, who went, its rating, cost and notes, and its photos, files and activities."""

    activities = ActivitySerializer(many=True, read_only=True, required=False)
    images = serializers.SerializerMethodField(
        help_text="The visit's photos. Whoever may change the visit adds and removes them.",
    )
    attachments = serializers.SerializerMethodField(help_text="The visit's files.")
    travelers = serializers.SerializerMethodField(
        help_text='Who travelled. Left out unless you own the location, belong to a collection holding it, or '
        'travelled. Except for the location owner, it lists only the owner, you, and people you share a '
        'collection holding the location with.',
    )
    traveler_uuids = serializers.ListField(
        child=serializers.UUIDField(), write_only=True, required=False, max_length=100,
        help_text='Replace the travelers you can see. Each must be the location owner or share a collection '
        'holding the location with you (see `traveler-candidates`). Travelers you cannot see are kept. '
        'A new visit defaults to you.',
    )

    you_went = serializers.SerializerMethodField(
        help_text='Whether this visit counts as visited for you: it has started and you were on it.',
    )

    collection = serializers.PrimaryKeyRelatedField(
        queryset=Collection.objects.all(), required=False, allow_null=True,
        help_text='The trip it was marked visited from. Shown only to its owner, its members and its guest links, '
        'while it still holds the location; null for everyone else. Set it when creating a visit from a trip you '
        'can edit that holds the location. It cannot be changed afterwards.',
    )
    device_timezone = serializers.CharField(
        write_only=True, required=False, allow_null=True, allow_blank=True, max_length=64,
        help_text='The time zone of the device recording a new visit, used when `timezone` is not sent. The '
        "visit then records the zone of the trip's stop for that day, else this one, else the collection's "
        '(the first in which the visit\'s day has begun). A zone the server does not know is ignored, never '
        'refused. Ignored on updates.',
    )
    place_on_day = serializers.BooleanField(
        write_only=True, required=False,
        help_text="With `collection`: when the location has no stop on that trip's plan, put one on the visit's "
        'day, marked visited by it. Only in a trip with dates, for one of its days; otherwise nothing is placed. '
        'Ignored on updates.',
    )

    class Meta:
        model = Visit
        fields = [
            'id', 'start_date', 'end_date', 'timezone', 'notes', 'rating', 'cost', 'cost_currency', 'activities',
            'images', 'attachments', 'location', 'collection', 'travelers', 'traveler_uuids', 'device_timezone',
            'place_on_day', 'you_went', 'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def validate_cost(self, value):
        """
        A cost sent without ``cost_currency`` (the money field leaves it a bare number) takes the visit's
        own currency, else the requester's preferred one.
        """
        if value is None or isinstance(value, Money):
            return value
        user = getattr(self.context.get('request'), 'user', None)
        currency = getattr(self.instance, 'cost_currency', None) or getattr(user, 'default_currency', None) or 'USD'
        return Money(value, currency)

    def validate_traveler_uuids(self, value):
        """Turn the uuids into users. One that names nobody is refused like someone who may not be named."""
        from adventures.services.travelers import users_for_uuids

        return users_for_uuids(value)

    def get_you_went(self, obj) -> bool:
        from adventures.services.visited import counts_for

        user = getattr(self.context.get('request'), 'user', None)
        return bool(user and user.is_authenticated and counts_for(obj, user))

    @extend_schema_field(VisitTravelerSerializer(many=True))
    def get_travelers(self, obj):
        people = visible_travelers(self.context.get('request'), obj) or []
        return VisitTravelerSerializer(people, many=True).data

    def to_representation(self, instance):
        from adventures.services.visit_access import visit_trip_for

        data = super().to_representation(instance)
        request = self.context.get('request')
        if visible_travelers(request, instance) is None:
            data.pop('travelers', None)
        # The trip is named only to its people (``visit_trip_for``): an unlisted trip opens by its id.
        if 'collection' in data and data['collection'] is not None and visit_trip_for(request, instance) is None:
            data['collection'] = None
        # What it cost is private: not for someone who sees it only because its place is public.
        if data.get('cost') is not None and not cost_visible(self, instance):
            data['cost'] = data['cost_currency'] = None
        return data

    def validate(self, attrs):
        dates_sent = 'start_date' in attrs or 'end_date' in attrs
        for field in ('start_date', 'end_date'):
            if field in attrs and attrs[field] is not None:
                attrs[field] = ensure_aware_utc(attrs[field])

        instance = getattr(self, 'instance', None)
        start = attrs.get('start_date', getattr(instance, 'start_date', None) if instance else None)
        end = attrs.get('end_date', getattr(instance, 'end_date', None) if instance else None)

        if start is not None:
            normalized_start, normalized_end = normalize_all_day_visit_dates(start, end)
            attrs['start_date'] = normalized_start
            if normalized_end is not None:
                attrs['end_date'] = normalized_end

        # After the all-day normalization, so a legacy end-of-day end is judged by its day. The
        # normalization fills both dates in, so a PATCH that sent neither is left unchecked here.
        if dates_sent:
            reject_end_before_start(self, attrs, 'start_date', 'end_date', 'A visit cannot end before it starts.')
        return attrs

    def create(self, validated_data):
        validated_data.pop('traveler_uuids', None)  # the view applies them after saving
        validated_data.pop('device_timezone', None)  # the view has turned it into ``timezone``
        validated_data.pop('place_on_day', None)  # the view places the stop
        if not validated_data.get('end_date') and validated_data.get('start_date'):
            validated_data['end_date'] = validated_data['start_date']
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop('traveler_uuids', None)
        validated_data.pop('device_timezone', None)
        validated_data.pop('place_on_day', None)
        return super().update(instance, validated_data)


def _location_rows(serializer, location):
    """
    The locations of the list ``location`` is serialized in (already loaded), or just it. Called from
    a location's own serializer or from one nested in it (its visits).
    """
    from django.db.models import QuerySet

    node = getattr(serializer, 'parent', None)
    while node is not None:
        rows = getattr(node, 'instance', None)
        if isinstance(rows, QuerySet):
            rows = rows._result_cache
        if isinstance(rows, (list, tuple)) and any(getattr(row, 'pk', None) == location.pk for row in rows):
            return rows
        node = getattr(node, 'parent', None)
    return [location]


def shown_visit_ids(serializer, location):
    """
    The ids of ``location``'s visits the viewer may see (``visit_access.shown_visits_q``), or None
    for all of them: the place's owner sees every visit. A public place adds its owner's visits for
    everyone else, and nothing more. One query answers every row of the list being serialized.
    """
    from adventures.services import visit_access

    request = serializer.context.get('request')
    user = getattr(request, 'user', None)
    signed_in = bool(user and user.is_authenticated)
    if signed_in and user.pk == location.user_id:
        return None
    if request is None:
        return None
    return _memo_visit_ids(serializer, location, '_shown_visit_ids', visit_access.shown_visit_ids)


def cost_visible(serializer, visit):
    """
    Whether the viewer may see what ``visit`` cost: they may see the visit itself
    (``visit_access.visible_visits_q``), not only because its place is public. One query answers
    every row of the list being serialized.
    """
    from adventures.services import visit_access

    request = serializer.context.get('request')
    user = getattr(request, 'user', None)
    if request is None or (user and user.is_authenticated and user.pk == visit.location.user_id):
        return True
    return visit.pk in _memo_visit_ids(serializer, visit.location, '_visible_visit_ids', visit_access.visible_visit_ids)


def _memo_visit_ids(serializer, location, key, fetch):
    """``fetch(request, location_ids)`` for every row of the list ``location`` is in, once, kept in the context."""
    context = serializer.context if isinstance(serializer.context, dict) else {}
    memo = context.setdefault(key, {'locations': set(), 'visits': set()})
    if location.pk not in memo['locations']:
        rows = [row.pk for row in _location_rows(serializer, location) if row.pk not in memo['locations']]
        memo['visits'] |= fetch(serializer.context.get('request'), rows)
        memo['locations'].update(rows)
    return memo['visits']


class RatingSummarySerializer(serializers.Serializer):
    average = serializers.FloatField(allow_null=True, help_text='Out of 5, to one decimal place.')
    count = serializers.IntegerField(help_text='How many visits the average is of; 0 when it is not of visits.')
    source = serializers.ChoiceField(
        choices=['visits', 'location'], allow_null=True,
        help_text='`visits`: the average of the rated visits you may see. `location`: none is rated, so it is '
        "the location's own rating. Null: neither is rated.",
    )


def rating_summary(serializer, location):
    """
    ``visit_ratings.rating_summaries`` for ``location`` as the viewer sees it. One query answers every
    row of the list. With no request (an internal serialization) it is as the place's owner sees it:
    every visit counts.
    """
    context = serializer.context if isinstance(serializer.context, dict) else {}
    memo = context.setdefault('_rating_summaries', {})
    if location.pk not in memo:
        request = serializer.context.get('request')
        if request is None:
            memo.update(rating_summaries(location.user, [location]))
        else:
            memo.update(rating_summaries(request, [row for row in _location_rows(serializer, location) if row.pk not in memo]))
    return memo[location.pk]


class VisibleVisitListSerializer(serializers.ListSerializer):
    """A location's visits, without the ones the viewer may not see (see ``shown_visit_ids``)."""

    def to_representation(self, data):
        location = getattr(data, 'instance', None)
        visits = data.all() if hasattr(data, 'all') else data
        if location is not None:
            shown = shown_visit_ids(self, location)
            if shown is not None:
                visits = [visit for visit in visits if visit.pk in shown]
        return [self.child.to_representation(visit) for visit in visits]


class LocationVisitSerializer(VisitSerializer):
    """
    A visit as sent inside a location. The optional ``id`` says which of the location's
    existing visits this is, so saving a place keeps those visits (and their activities)
    instead of recreating them. Visits the viewer may not see are left out
    (``VisibleVisitListSerializer``).
    """

    id = serializers.UUIDField(required=False)
    # Declared again because ``Meta.read_only_fields`` has no effect on a declared field.
    collection = serializers.PrimaryKeyRelatedField(
        read_only=True, allow_null=True,
        help_text='The trip it was marked visited from. Shown only to its owner, its members and its guest links, '
        'while it still holds the location; null for everyone else. Saving a location never changes it.',
    )
    collection_name = serializers.SerializerMethodField(
        help_text='The name of the trip it was marked visited from (`collection`), shown when `collection` is.',
    )

    class Meta(VisitSerializer.Meta):
        list_serializer_class = VisibleVisitListSerializer
        # Travelers are not changed by saving a location, so they are read only here. Its visits carry
        # their own zone: the device's is only for ``POST /api/visits/``.
        fields = [
            *(name for name in VisitSerializer.Meta.fields if name not in ('traveler_uuids', 'device_timezone', 'place_on_day')),
            'collection_name',
        ]
        # A location's own form never ties a visit to a trip: that is Mark visited's job.
        read_only_fields = ['location', 'created_at', 'updated_at']

    def get_collection_name(self, obj) -> str | None:
        from adventures.services.visit_access import visit_trip_for

        trip = visit_trip_for(self.context.get('request'), obj)
        return trip.name if trip is not None else None
