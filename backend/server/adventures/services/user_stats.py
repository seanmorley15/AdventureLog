from django.contrib.auth import get_user_model
from django.db.models import Sum, Avg, Max, Count, Q

from core.queries import in_any
from adventures.access.audience import member_collections_q
from adventures.models import Location, Collection, Activity, Visit
from adventures.utils.sports_types import SPORT_CATEGORIES
from worldtravel.models import City, Region, Country, VisitedCity
from worldtravel.visited import region_totals, visited_totals

User = get_user_model()


def counted_activities(user):
    """
    The activities a person's stats count, each once: theirs (``Activity.user``) on a visit, plus
    their day and Ideas activities that Log visit has not copied onto a visit, since the copy is the
    same track and counts instead (for whoever logged it).

    A visit activity is its uploader's (a guest link's is the place owner's), and a day or Ideas
    activity is stored as the trip owner's whoever uploads it, so until it is logged it counts for
    the owner. ``user`` is a user or a pk.
    """
    user_id = getattr(user, 'pk', user)
    return Activity.objects.filter(Q(visit__isnull=False) | Q(promoted_activity__isnull=True), user_id=user_id)


def travelled_visits(user):
    """The pks of the visits ``user`` (a user or a pk) travelled on, as a subquery."""
    user_field = Visit.travelers.field.m2m_reverse_name()
    return Visit.travelers.through.objects.filter(**{user_field: getattr(user, 'pk', user)}).values('visit_id')


class UserStatsService:
    """Build travel and activity statistics for a user profile."""

    def get_visited_locations_count(self, user, within=None):
        """
        Locations with a visit that counts as visited for the person (its start day has begun in its
        own time zone and they are one of its travelers: the rule in ``is_location_visited``),
        counted in the database. ``within`` (a location queryset) counts only those, so a count
        shown beside it never exceeds it.
        """
        from adventures.services.visited import counted_q

        visits = Visit.objects.filter(counted_q(user))
        if within is not None:
            visits = visits.filter(location__in=within.values('pk'))
        return (
            visits
            .values('location_id')
            .distinct()
            .count()
        )

    def get_locations_count(self, user):
        """
        The places ``get_visited_locations_count`` counts from: the ones the person owns plus every
        place they are a traveler on, started or not, so visited never exceeds it.
        """
        travelled = Visit.objects.filter(travelers=user).values('location_id')
        return Location.objects.filter(in_any(Location.objects.filter(user=user).values('pk'), travelled)).count()

    def _can_view_location(self, request_user, profile_user, location):
        if not location:
            return False

        if request_user.is_authenticated and request_user.id == profile_user.id:
            return True

        return bool(location.is_public)

    def _build_activity_record(self, activity, metric_key, metric_value, profile_user, request_user):
        if not activity:
            return None

        location = activity.visit.location if activity.visit_id and activity.visit else None
        can_view_location = self._can_view_location(request_user, profile_user, location)

        return {
            'metric_key': metric_key,
            'metric_value': round(float(metric_value or 0), 2),
            'activity_id': str(activity.id),
            'activity_name': activity.name if activity.name else None,
            'sport_type': activity.sport_type,
            'start_date': activity.start_date.isoformat() if activity.start_date else None,
            'location_id': str(location.id) if (location and can_view_location) else None,
            'location_name': location.name if (location and can_view_location) else None,
        }

    def get_activity_stats_by_category(self, user_activities, profile_user, request_user):
        category_stats = {}

        present_sports = set(user_activities.order_by().values_list('sport_type', flat=True).distinct())

        for category, sports in SPORT_CATEGORIES.items():
            activities = user_activities.filter(sport_type__in=sports)

            if present_sports.intersection(sports):
                stats = activities.aggregate(
                    count=Count('id'),
                    total_distance=Sum('distance'),
                    total_moving_time=Sum('moving_time'),
                    total_elevation_gain=Sum('elevation_gain'),
                    total_elevation_loss=Sum('elevation_loss'),
                    avg_distance=Avg('distance'),
                    max_distance=Max('distance'),
                    avg_elevation_gain=Avg('elevation_gain'),
                    max_elevation_gain=Max('elevation_gain'),
                    avg_speed=Avg('average_speed'),
                    max_speed=Max('max_speed'),
                    total_calories=Sum('calories'),
                    max_calories=Max('calories'),
                )

                total_moving_seconds = 0
                if stats['total_moving_time']:
                    total_moving_seconds = int(stats['total_moving_time'].total_seconds())

                per_sport = {
                    row['sport_type']: row
                    for row in activities.order_by().values('sport_type').annotate(
                        count=Count('id'),
                        total_distance=Sum('distance'),
                        total_elevation_gain=Sum('elevation_gain'),
                    )
                }
                sport_breakdown = {}
                for sport in sports:
                    sport_stats = per_sport.get(sport)
                    if sport_stats:
                        sport_breakdown[sport] = {
                            'count': sport_stats['count'],
                            'total_distance': round(sport_stats['total_distance'] or 0, 2),
                            'total_elevation_gain': round(sport_stats['total_elevation_gain'] or 0, 2),
                        }

                category_stats[category] = {
                    'count': stats['count'],
                    'total_distance': round(stats['total_distance'] or 0, 2),
                    'total_moving_time': total_moving_seconds,
                    'total_elevation_gain': round(stats['total_elevation_gain'] or 0, 2),
                    'total_elevation_loss': round(stats['total_elevation_loss'] or 0, 2),
                    'avg_distance': round(stats['avg_distance'] or 0, 2),
                    'max_distance': round(stats['max_distance'] or 0, 2),
                    'avg_elevation_gain': round(stats['avg_elevation_gain'] or 0, 2),
                    'max_elevation_gain': round(stats['max_elevation_gain'] or 0, 2),
                    'avg_speed': round(stats['avg_speed'] or 0, 2),
                    'max_speed': round(stats['max_speed'] or 0, 2),
                    'total_calories': round(stats['total_calories'] or 0, 2),
                    'sports': sport_breakdown,
                    'record_holders': {
                        'max_distance': self._build_activity_record(
                            activities.exclude(distance__isnull=True)
                            .select_related('visit__location')
                            .order_by('-distance', '-start_date')
                            .first(),
                            'distance',
                            stats['max_distance'],
                            profile_user,
                            request_user,
                        ),
                        'max_speed': self._build_activity_record(
                            activities.exclude(max_speed__isnull=True)
                            .select_related('visit__location')
                            .order_by('-max_speed', '-start_date')
                            .first(),
                            'max_speed',
                            stats['max_speed'],
                            profile_user,
                            request_user,
                        ),
                        'max_elevation_gain': self._build_activity_record(
                            activities.exclude(elevation_gain__isnull=True)
                            .select_related('visit__location')
                            .order_by('-elevation_gain', '-start_date')
                            .first(),
                            'elevation_gain',
                            stats['max_elevation_gain'],
                            profile_user,
                            request_user,
                        ),
                        'max_calories': self._build_activity_record(
                            activities.exclude(calories__isnull=True)
                            .select_related('visit__location')
                            .order_by('-calories', '-start_date')
                            .first(),
                            'calories',
                            stats['max_calories'],
                            profile_user,
                            request_user,
                        ),
                    },
                }

        return category_stats

    def get_overall_activity_stats(self, user_activities, profile_user, request_user):
        stats = user_activities.aggregate(
            total_count=Count('id'),
            total_distance=Sum('distance'),
            total_moving_time=Sum('moving_time'),
            total_elevation_gain=Sum('elevation_gain'),
            total_elevation_loss=Sum('elevation_loss'),
            total_calories=Sum('calories'),
            max_distance=Max('distance'),
            max_speed=Max('max_speed'),
            max_elevation_gain=Max('elevation_gain'),
            max_calories=Max('calories'),
        )

        if not stats['total_count']:
            return {
                'total_count': 0,
                'total_distance': 0,
                'total_moving_time': 0,
                'total_elevation_gain': 0,
                'total_elevation_loss': 0,
                'total_calories': 0,
                'record_holders': {
                    'max_distance': None,
                    'max_speed': None,
                    'max_elevation_gain': None,
                    'max_calories': None,
                },
            }

        total_moving_seconds = 0
        if stats['total_moving_time']:
            total_moving_seconds = int(stats['total_moving_time'].total_seconds())

        return {
            'total_count': stats['total_count'],
            'total_distance': round(stats['total_distance'] or 0, 2),
            'total_moving_time': total_moving_seconds,
            'total_elevation_gain': round(stats['total_elevation_gain'] or 0, 2),
            'total_elevation_loss': round(stats['total_elevation_loss'] or 0, 2),
            'total_calories': round(stats['total_calories'] or 0, 2),
            'record_holders': {
                'max_distance': self._build_activity_record(
                    user_activities.exclude(distance__isnull=True)
                    .select_related('visit__location')
                    .order_by('-distance', '-start_date')
                    .first(),
                    'distance',
                    stats['max_distance'],
                    profile_user,
                    request_user,
                ),
                'max_speed': self._build_activity_record(
                    user_activities.exclude(max_speed__isnull=True)
                    .select_related('visit__location')
                    .order_by('-max_speed', '-start_date')
                    .first(),
                    'max_speed',
                    stats['max_speed'],
                    profile_user,
                    request_user,
                ),
                'max_elevation_gain': self._build_activity_record(
                    user_activities.exclude(elevation_gain__isnull=True)
                    .select_related('visit__location')
                    .order_by('-elevation_gain', '-start_date')
                    .first(),
                    'elevation_gain',
                    stats['max_elevation_gain'],
                    profile_user,
                    request_user,
                ),
                'max_calories': self._build_activity_record(
                    user_activities.exclude(calories__isnull=True)
                    .select_related('visit__location')
                    .order_by('-calories', '-start_date')
                    .first(),
                    'calories',
                    stats['max_calories'],
                    profile_user,
                    request_user,
                ),
            },
        }

    def get_shown_place_counts(self, visited):
        """
        ``(cities, regions, countries)`` of the locations ``visited``, each place counted once as
        World Travel counts it. A location with no region yet counts by its own country.
        """
        rows = list(visited.values_list('city_id', 'region_id', 'region__country_id', 'region__territory_id', 'country_id'))
        regions = {region: (country, territory) for _, region, country, territory, _ in rows if region}
        region_count, countries = region_totals(regions.values())
        countries |= {country for _, region, _, _, country in rows if region is None and country}
        cities = {city for city, *_ in rows if city}
        return len(cities), region_count, len(countries)

    def build_user_stats(self, user, request_user, *, include_categories=True, shown_locations=None,
                         shown_collections=None):
        """
        Everything a person keeps, or with ``shown_locations`` and ``shown_collections`` (what their
        profile lists to someone else) only that: the places, regions, cities, countries and tracks
        counted are those of the listed locations they went to, and the trips are the listed ones.
        """
        total_cities = City.objects.count()
        total_regions = Region.objects.count()
        total_countries = Country.objects.count()
        user_activities = counted_activities(user)

        if shown_locations is None:
            location_count = self.get_locations_count(user)
            visited_location_count = self.get_visited_locations_count(user)
            # Collections they own plus the ones they are a member of.
            trips_count = Collection.objects.filter(member_collections_q(user)).count()
            visited_city_count = VisitedCity.objects.filter(user=user.id).count()
            # A place the dataset lists twice (Puerto Rico as a country and as a US region) counts once.
            visited_region_count, visited_country_count = visited_totals(user.id)
        else:
            from adventures.services.visited import visited_by

            visited = shown_locations.filter(visited_by(user))
            location_count = shown_locations.count()
            visited_location_count = self.get_visited_locations_count(user, within=shown_locations)
            trips_count = shown_collections.count() if shown_collections is not None else 0
            visited_city_count, visited_region_count, visited_country_count = self.get_shown_place_counts(visited)
            # Only tracks on visits the profile shows: ones they went on, at a listed place they visited.
            user_activities = user_activities.filter(
                visit__in=travelled_visits(user), visit__location__in=visited.values('pk')
            )

        overall_activity_stats = self.get_overall_activity_stats(user_activities, user, request_user)

        payload = {
            'location_count': location_count,
            'visited_location_count': visited_location_count,
            'trips_count': trips_count,
            'visited_city_count': visited_city_count,
            'total_cities': total_cities,
            'visited_region_count': visited_region_count,
            'total_regions': total_regions,
            'visited_country_count': visited_country_count,
            'total_countries': total_countries,
            'activities_overall': overall_activity_stats,
            'activity_distance': overall_activity_stats['total_distance'],
            'activity_moving_time': overall_activity_stats['total_moving_time'],
            'activity_elevation': overall_activity_stats['total_elevation_gain'],
            'activity_count': overall_activity_stats['total_count'],
        }

        if include_categories:
            payload['activities_by_category'] = self.get_activity_stats_by_category(
                user_activities, user, request_user
            )

        return payload
