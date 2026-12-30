from .models import EndurainIntegration, ImmichIntegration, WandererIntegration
from rest_framework import serializers

from core.timezones import validate_timezone


class WandererIntegrationSerializer(serializers.ModelSerializer):
    api_key = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = WandererIntegration
        fields = ['id', 'server_url', 'api_key']
        read_only_fields = ['id']

    def to_representation(self, instance):
        return {
            'id': str(instance.id),
            'server_url': instance.server_url,
        }


class EndurainIntegrationSerializer(serializers.ModelSerializer):
    # Sent as a header, so nothing a header can't carry.
    api_key = serializers.RegexField(
        r'^[!-~]+$', max_length=512, write_only=True,
        error_messages={'invalid': "This API key contains spaces or characters it can't have. Copy it again."},
        help_text='An Endurain API key with the `activities:read` scope.',
    )

    class Meta:
        model = EndurainIntegration
        fields = ['id', 'server_url', 'api_key']
        read_only_fields = ['id']
        extra_kwargs = {'server_url': {'help_text': 'Your Endurain address.'}}


class ImmichIntegrationSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImmichIntegration
        fields = ['id', 'server_url', 'api_key', 'copy_locally']
        read_only_fields = ['id']
        # The key is accepted on create/update but never sent back to the client.
        extra_kwargs = {
            'api_key': {'write_only': True},
            'server_url': {'help_text': 'Your Immich address, e.g. `https://photos.example.com`. `/api` is found.'},
        }


class ImmichSearchQuerySerializer(serializers.Serializer):
    query = serializers.CharField(required=False, help_text='Smart (CLIP) search text.')
    date = serializers.DateField(required=False, help_text='Photos taken on this day.')
    tz = serializers.CharField(
        required=False, validators=[validate_timezone],
        help_text=(
            "The IANA zone `date` is a day in, e.g. the trip's. An unknown zone is refused. "
            'Without it the day runs midnight to midnight UTC.'
        ),
    )

    def validate(self, attrs):
        if not attrs.get('query') and not attrs.get('date'):
            raise serializers.ValidationError('Send query or date.')
        return attrs


class ImmichAssetQuerySerializer(serializers.Serializer):
    size = serializers.ChoiceField(
        choices=['preview', 'thumbnail'], default='preview',
        help_text='`thumbnail` is small, for grids; `preview` is large enough to view.',
    )


class ImmichAssetSerializer(serializers.Serializer):
    """An Immich asset as Immich returns it, plus the address to show it through AdventureLog."""

    id = serializers.CharField()
    image_url = serializers.URLField(help_text=(
        'A small thumbnail served through this server, usable in `<img>`. Drop `size` for a larger preview.'
    ))
    originalFileName = serializers.CharField(required=False)
    fileCreatedAt = serializers.DateTimeField(required=False)
    exifInfo = serializers.DictField(required=False)


class IntegrationStatusSerializer(serializers.Serializer):
    immich = serializers.DictField(
        help_text='`{exists, copy_locally, web_url}`: `web_url` is the Immich web app, or null.'
    )
    google_maps = serializers.BooleanField(help_text='Whether the server has a Google Maps key.')
    photon = serializers.BooleanField(help_text='Whether Photon handles place search and reverse geocoding.')
    search_as_you_type = serializers.BooleanField(
        help_text='Whether apps may search for places at every pause in typing. If not, search when asked to: '
                  "the server uses OpenStreetMap's public search, which does not allow more."
    )
    strava = serializers.DictField(help_text='`{global, user}`: the server can use Strava; you connected it.')
    wanderer = serializers.DictField(help_text='`{exists}`')
    endurain = serializers.DictField(help_text='`{exists}`')


class IntegrationTestResultSerializer(serializers.Serializer):
    ok = serializers.BooleanField(help_text='Whether the saved connection works right now.')
    code = serializers.CharField(allow_null=True, help_text='Why not, as a machine-readable code; null when `ok`.')
    message = serializers.CharField(allow_null=True, help_text='Why not, in words; null when `ok`.')
