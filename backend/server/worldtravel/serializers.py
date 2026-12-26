from .models import Country, Region, VisitedRegion, City, VisitedCity
from core.openapi import ErrorSerializer
from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from core.serializers import CustomModelSerializer, memoized_count
from core.public_url import build_media_url
from core.geo import point_to_lat_lon


class ReadOnlyLatLonMixin:
    """Expose a model `coordinates` PointField as read-only latitude/longitude."""

    def to_representation(self, instance):
        data = super().to_representation(instance)
        lat, lon = point_to_lat_lon(instance.coordinates)
        data['latitude'] = lat
        data['longitude'] = lon
        return data


class CountrySerializer(ReadOnlyLatLonMixin, serializers.ModelSerializer):
    flag_url = serializers.SerializerMethodField()
    num_regions = serializers.SerializerMethodField()
    num_visits = serializers.SerializerMethodField()

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_flag_url(self, obj):
        flag_path = f"flags/{obj.country_code.lower()}.png"
        return build_media_url(flag_path)
    
    @extend_schema_field(serializers.IntegerField())
    def get_num_regions(self, obj):
        # Annotated by the viewsets that list countries; per-row count otherwise.
        if hasattr(obj, 'num_regions_annotated'):
            return obj.num_regions_annotated
        return memoized_count(self, 'country_regions', obj.pk, lambda: Region.objects.filter(country=obj).count())
    
    @extend_schema_field(serializers.IntegerField())
    def get_num_visits(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        
        if hasattr(obj, 'num_visits_annotated'):
            return obj.num_visits_annotated

        if user and user.is_authenticated:
            return memoized_count(
                self,
                'country_visits',
                (obj.pk, user.pk),
                lambda: VisitedRegion.objects.filter(region__country=obj, user=user).count(),
            )
        
        return 0

    class Meta:
        model = Country
        exclude = ['coordinates']
        read_only_fields = ['id', 'name', 'native_name', 'country_code', 'subregion', 'flag_url', 'num_regions', 'num_visits', 'longitude', 'latitude', 'capital']


class RegionSerializer(ReadOnlyLatLonMixin, serializers.ModelSerializer):
    num_cities = serializers.SerializerMethodField()
    country_name = serializers.CharField(source='country.name', read_only=True)
    territory_country_code = serializers.CharField(
        source='territory.country_code', read_only=True, allow_null=True,
        help_text='Set when this region is also a country of its own. Visits are marked on that country\'s pages.',
    )
    territory_country_name = serializers.CharField(source='territory.name', read_only=True, allow_null=True)

    class Meta:
        model = Region
        exclude = ['coordinates', 'territory']
        read_only_fields = [
            'id', 'name', 'native_name', 'country', 'longitude', 'latitude', 'num_cities', 'country_name',
            'territory_country_code', 'territory_country_name',
        ]

    @extend_schema_field(serializers.IntegerField())
    def get_num_cities(self, obj):
        if hasattr(obj, 'num_cities_annotated'):
            return obj.num_cities_annotated
        return memoized_count(self, 'region_cities', obj.pk, lambda: City.objects.filter(region=obj).count())

    def to_representation(self, instance):
        data = super().to_representation(instance)
        lat, lon = instance.resolved_lat_lon()
        data['latitude'] = lat
        data['longitude'] = lon
        return data

class CitySerializer(ReadOnlyLatLonMixin, serializers.ModelSerializer):
    region_name = serializers.CharField(source='region.name', read_only=True)
    country_name = serializers.CharField(source='region.country.name', read_only=True
    )
    class Meta:
        model = City
        exclude = ['coordinates']
        read_only_fields = ['id', 'name', 'region', 'longitude', 'latitude', 'region_name', 'country_name']

class VisitedRegionSerializer(CustomModelSerializer):
    longitude = serializers.FloatField(source='region.longitude', read_only=True, allow_null=True)
    latitude = serializers.FloatField(source='region.latitude', read_only=True, allow_null=True)
    name = serializers.CharField(source='region.name', read_only=True)

    class Meta:
        model = VisitedRegion
        fields = ['id', 'user', 'region', 'longitude', 'latitude', 'name', 'source']
        read_only_fields = ['user', 'id', 'longitude', 'latitude', 'name', 'source']

class VisitedCitySerializer(CustomModelSerializer):
    longitude = serializers.FloatField(source='city.longitude', read_only=True, allow_null=True)
    latitude = serializers.FloatField(source='city.latitude', read_only=True, allow_null=True)
    name = serializers.CharField(source='city.name', read_only=True)

    class Meta:
        model = VisitedCity
        fields = ['id', 'user', 'city', 'longitude', 'latitude', 'name', 'source']
        read_only_fields = ['user', 'id', 'longitude', 'latitude', 'name', 'source']


class ExplainingVisitSerializer(serializers.Serializer):
    location = serializers.CharField(help_text='The name of the location visited.')
    date = serializers.DateField(help_text="The visit's first day, in its own time zone.")
    url = serializers.CharField(help_text='The location\'s page in the app, e.g. `/locations/<id>`.')


class VisitedPlaceConflictSerializer(ErrorSerializer):
    """A `409` for unmarking a visited region or city."""

    country_code = serializers.CharField(
        required=False, help_text='The country whose pages the region is marked from (`conflict`).'
    )
    visits = ExplainingVisitSerializer(
        many=True, required=False,
        help_text='Your visits that make it visited (`region_has_visits`, `city_has_visits`), oldest first.',
    )
