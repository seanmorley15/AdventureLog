from core.throttling import ConditionalUserRateThrottle, SettingsRateThrottle


class ImageProxyThrottle(ConditionalUserRateThrottle):
    scope = "image_proxy"


class ImageImportThrottle(ConditionalUserRateThrottle):
    scope = "image_import"


class PlacePhotoThrottle(ConditionalUserRateThrottle):
    scope = "place_photo"


class ExternalGeocodeThrottle(ConditionalUserRateThrottle):
    scope = "external_geocode"


class ExternalRecommendationsThrottle(ConditionalUserRateThrottle):
    scope = "external_recommendations"


class ExternalWikipediaThrottle(ConditionalUserRateThrottle):
    scope = "external_wikipedia"


class ExternalSunriseSunsetThrottle(ConditionalUserRateThrottle):
    scope = "external_sunrise_sunset"


class SharingPreviewThrottle(SettingsRateThrottle):
    """
    The ``…-preview/`` endpoints of collections and locations (unlink, delete, leave, remove a
    member, add travelers) walk the places and visits involved, so they have their own per-user
    limit when rate limits are on. Read from settings on each request, like the account previews.
    """

    scope = "sharing_preview"
    default_rate = "60/minute"


class AddTravelersThrottle(SettingsRateThrottle):
    """
    ``POST …/add-travelers/`` walks a whole trip and tells everyone it adds, so it has its own
    per-user limit when rate limits are on.
    """

    scope = "add_travelers"
    default_rate = "30/minute"


class LeaveVisitsThrottle(SettingsRateThrottle):
    """
    ``POST /api/notifications/{id}/leave-visits/`` takes someone off many visits at once, so it has
    its own per-user limit when rate limits are on, like ``add-travelers``.
    """

    scope = "leave_visits"
    default_rate = "30/minute"
