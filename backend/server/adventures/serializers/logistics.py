"""Transportation, lodging, notes, and checklists."""

import logging
import gpxpy
from adventures.models import ChecklistItem, Note, Transportation, Checklist, Lodging
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from core.serializers import CustomModelSerializer, reject_end_before_start
from geopy.distance import geodesic
from adventures.utils.geojson import cached_gpx_distance_km
from core.geo import point_to_lat_lon
from adventures.serializers.geo_fields import CoordinateSerializerMixin, TransportationCoordinateMixin
from adventures.access.audience import audience_for_request, is_member
from adventures.services.day_plan.dates import is_all_day
from .media import MediaFieldsMixin

logger = logging.getLogger(__name__)


# ``collection_name``: the trip's name, for people who belong to that trip. Everyone else gets null.
class TripNameMixin(serializers.Serializer):

    collection_name = serializers.SerializerMethodField(
        help_text='The name of the trip (`collection`), shown only to people who belong to it.',
    )

    def get_collection_name(self, obj) -> str | None:
        collection = obj.collection
        request = self.context.get('request')
        if collection is None or request is None or not is_member(request, collection):
            return None
        return collection.name


class TransportationSerializer(TripNameMixin, MediaFieldsMixin, TransportationCoordinateMixin, CustomModelSerializer):
    distance = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()
    travel_duration_minutes = serializers.SerializerMethodField()

    class Meta:
        model = Transportation
        fields = [
            'id', 'user', 'type', 'name', 'description', 'rating', 'price', 'price_currency',
            'link', 'date', 'flight_number', 'from_location', 'to_location', 
            'is_public', 'collection', 'collection_name', 'created_at', 'updated_at', 'end_date',
            'origin_latitude', 'origin_longitude', 'destination_latitude', 'destination_longitude',
            'start_timezone', 'end_timezone', 'distance', 'images', 'attachments', 'start_code', 'end_code',
            'travel_duration_minutes'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'user', 'distance', 'travel_duration_minutes']

    def validate(self, attrs):
        attrs = super().validate(attrs)
        reject_end_before_start(self, attrs, 'date', 'end_date', 'Arrival cannot be before departure.')
        return attrs

    @extend_schema_field(serializers.FloatField(allow_null=True, help_text='Kilometers between the two ends.'))
    def get_distance(self, obj):
        gpx_distance = self._get_gpx_distance_km(obj)
        if gpx_distance is not None:
            return gpx_distance

        o_lat, o_lon = point_to_lat_lon(obj.origin)
        d_lat, d_lon = point_to_lat_lon(obj.destination)
        if o_lat is not None and o_lon is not None and d_lat is not None and d_lon is not None:
            try:
                origin = (o_lat, o_lon)
                destination = (d_lat, d_lon)
                return round(geodesic(origin, destination).km, 2)
            except ValueError:
                return None
        return None

    def _get_gpx_distance_km(self, obj):
        # Filter in Python so a prefetched attachment list is reused instead of queried again.
        for attachment in obj.attachments.all():
            if not attachment.file or not attachment.file.name.lower().endswith('.gpx'):
                continue
            distance_km = cached_gpx_distance_km(attachment.file, self._parse_gpx_distance_km)
            if distance_km is not None:
                return distance_km
        return None

    def _parse_gpx_distance_km(self, gpx_file_field):
        try:
            with gpx_file_field.open('r') as gpx_file:
                gpx = gpxpy.parse(gpx_file)

            total_meters = 0.0

            for track in gpx.tracks:
                for segment in track.segments:
                    segment_length = segment.length_3d() or segment.length_2d()
                    if segment_length:
                        total_meters += segment_length

            if total_meters == 0:
                for route in gpx.routes:
                    route_length = route.length()
                    if route_length:
                        total_meters += route_length

            if total_meters > 0:
                return round(total_meters / 1000, 2)
        except Exception as exc:
            logger.warning(
                "Failed to calculate GPX distance for file %s: %s",
                getattr(gpx_file_field, 'name', 'unknown'),
                exc,
            )
        return None

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_travel_duration_minutes(self, obj):
        if not obj.date or not obj.end_date:
            return None

        # All-day journeys (UTC midnight with no zone) have no duration; a zoned 7 PM departure does.
        arrival_zone = obj.end_timezone or obj.start_timezone
        if is_all_day(obj.date, obj.start_timezone) and is_all_day(obj.end_date, arrival_zone):
            return None

        try:
            total_minutes = int((obj.end_date - obj.date).total_seconds() // 60)
            return total_minutes if total_minutes >= 0 else None
        except Exception:
            logger.warning(
                "Failed to calculate travel duration for transportation %s",
                getattr(obj, "id", "unknown"),
                exc_info=True,
            )
            return None


class LodgingSerializer(TripNameMixin, MediaFieldsMixin, CoordinateSerializerMixin, CustomModelSerializer):
    images = serializers.SerializerMethodField()
    attachments = serializers.SerializerMethodField()

    class Meta:
        model = Lodging
        fields = [
            'id', 'user', 'name', 'description', 'rating', 'link', 'check_in', 'check_out', 
            'reservation_number', 'price', 'price_currency', 'latitude', 'longitude', 'location', 'is_public',
            'collection', 'collection_name', 'created_at', 'updated_at', 'type', 'timezone', 'images', 'attachments'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'user']
        extra_kwargs = {'reservation_number': {'help_text': 'Always null through a guest link.'}}

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get('request')
        if data.get('reservation_number') and request is not None:
            # A guest link is easily passed on, and a hotel changes a booking for whoever has its number.
            audience = audience_for_request(request, instance.collection)
            if audience and audience.is_guest:
                data['reservation_number'] = None
        return data

    def validate(self, attrs):
        attrs = super().validate(attrs)
        reject_end_before_start(self, attrs, 'check_in', 'check_out', 'Check-out cannot be before check-in.')
        return attrs


class NoteSerializer(CustomModelSerializer):

    class Meta:
        model = Note
        fields = [
            'id', 'user', 'name', 'content', 'date', 'links', 
            'is_public', 'is_private', 'collection', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'user']


class ChecklistItemSerializer(CustomModelSerializer):
    """
    An item as sent inside a checklist. The optional ``id`` says which of the checklist's
    existing items this is, so saving a checklist keeps its items instead of recreating them.
    """

    id = serializers.UUIDField(required=False)

    def to_internal_value(self, data):
        # A blank or null id is a new item: the web app sends `id: ''` for items it just added.
        if isinstance(data, dict) and data.get('id') in ('', None):
            data = {key: value for key, value in data.items() if key != 'id'}
        return super().to_internal_value(data)

    class Meta:
        model = ChecklistItem
        fields = [
            'id', 'user', 'name', 'is_checked', 'is_private', 'checklist', 'created_at', 'updated_at'
        ]
        read_only_fields = ['created_at', 'updated_at', 'user', 'checklist']


class ChecklistSerializer(CustomModelSerializer):
    items = ChecklistItemSerializer(many=True, source='checklistitem_set')
    
    class Meta:
        model = Checklist
        fields = [
            'id', 'user', 'name', 'date', 'is_public', 'collection', 'created_at', 'updated_at', 'items'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'user']
    
    def create(self, validated_data):
        items_data = validated_data.pop('checklistitem_set', [])
        checklist = Checklist.objects.create(**validated_data)
        self._sync_items(checklist, items_data)
        return checklist

    def update(self, instance, validated_data):
        # A PATCH without items changes only the checklist's own fields.
        items_data = validated_data.pop('checklistitem_set', None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        if items_data is not None:
            self._sync_items(instance, items_data)
        return instance

    @staticmethod
    def _sync_items(checklist, items_data):
        """
        Make the checklist's items match ``items_data``. An item sent with the id of one of
        this checklist's items is updated; the rest are created; items left out are deleted.
        An id that does not belong to this checklist is ignored, never adopted. Items always
        belong to the checklist's owner.
        """
        existing = {item.id: item for item in checklist.checklistitem_set.all()}
        kept = set()
        for item_data in items_data:
            item_data = dict(item_data)
            item_id = item_data.pop('id', None)
            item_data.pop('user', None)
            item_data.pop('checklist', None)
            item = existing.get(item_id)
            if item is None or item_id in kept:
                ChecklistItem.objects.create(checklist=checklist, user=checklist.user, **item_data)
                continue
            for attr, value in item_data.items():
                setattr(item, attr, value)
            item.save()
            kept.add(item_id)
        ChecklistItem.objects.filter(id__in=set(existing) - kept).delete()
