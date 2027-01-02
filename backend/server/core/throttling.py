from django.conf import settings
from rest_framework.throttling import UserRateThrottle


class ConditionalUserRateThrottle(UserRateThrottle):
    def get_rate(self):
        if not getattr(settings, "ENABLE_RATE_LIMITS", False):
            return None
        return super().get_rate()


class SettingsRateThrottle(ConditionalUserRateThrottle):
    """
    A per-user limit, when rate limits are on, read from ``RATE_LIMIT_RATES[scope]`` on each request
    (so a changed setting applies at once), else ``default_rate``.
    """

    default_rate = None

    def get_rate(self):
        if not getattr(settings, "ENABLE_RATE_LIMITS", False):
            return None
        rates = getattr(settings, "RATE_LIMIT_RATES", {}) or {}
        return rates.get(self.scope, self.default_rate)
