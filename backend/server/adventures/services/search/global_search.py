from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db.models import Case, Count, F, FloatField, IntegerField, Q, QuerySet, Value, When, Window
from django.db.models.functions import Concat, Lower

from adventures.models import (
    Activity,
    Checklist,
    Collection,
    Location,
    Lodging,
    Note,
    Transportation,
    Visit,
)
from django.contrib.auth import get_user_model
from worldtravel.models import City, Country, Region, VisitedCity
from worldtravel.visited import visited_region_ids as visited_region_ids_for
from core.errors import ServiceError
from core.queries import in_any
from core.visibility import visible_profiles_q


User = get_user_model()


ICONTAINS_SCORE = 0.45
PARTIAL_MATCH_SCORE = 0.35

# Between results whose names match equally well: what you made first, then the world, then people.
TYPE_ORDER = (
    'collection',
    'location',
    'lodging',
    'transportation',
    'activity',
    'note',
    'checklist',
    'country',
    'region',
    'city',
    'user',
)
ALL_SEARCH_TYPES = frozenset(TYPE_ORDER)


class SearchValidationError(ServiceError, ValueError):
    def __init__(self, message: str):
        super().__init__(message, code='invalid')


def _tokenize(term: str) -> list[str]:
    return [token for token in re.split(r'\s+', term.strip()) if len(token) >= 2]


def _safe_raw_token(token: str) -> str:
    cleaned = re.sub(r'[^\w\s-]', '', token, flags=re.UNICODE).strip()
    return cleaned.replace(' ', '')


def _icontains_filter(term: str, field_names: tuple[str, ...]) -> Q:
    filters = Q()
    if not term:
        return filters

    for field_name in field_names:
        filters |= Q(**{f'{field_name}__icontains': term})

    for token in _tokenize(term):
        for field_name in field_names:
            filters |= Q(**{f'{field_name}__icontains': token})

    return filters


def _fts_queries(term: str) -> tuple[SearchQuery, SearchQuery | None]:
    plain = SearchQuery(term, search_type='plain')
    raw_tokens = [_safe_raw_token(token) for token in _tokenize(term)]
    raw_tokens = [token for token in raw_tokens if len(token) >= 2]
    prefix = None
    if raw_tokens:
        prefix = SearchQuery(
            ' & '.join(f'{token}:*' for token in raw_tokens),
            search_type='raw',
        )
    return plain, prefix


def _apply_text_search(
    base_qs: QuerySet,
    vector: SearchVector,
    term: str,
    icontains_fields: tuple[str, ...],
) -> QuerySet:
    plain_query, prefix_query = _fts_queries(term)
    text_filter = Q(search=plain_query) | _icontains_filter(term, icontains_fields)
    if prefix_query is not None:
        text_filter |= Q(search=prefix_query)

    return (
        base_qs.annotate(search=vector, rank=SearchRank(vector, plain_query))
        .filter(text_filter)
    )


def _best_first(
    qs: QuerySet, term: str, *, title: str = 'name', also_equal: tuple[str, ...] = (), newest: str | None = None
) -> QuerySet:
    """
    Orders one kind of result by how well its name matches: the same, starting with the term,
    containing it, or matching in other text only. Then by rank and age. The last column is the key,
    so the order never changes between two pages.
    """
    same = Q(**{f'{title}__iexact': term})
    for name in also_equal:
        same |= Q(**{f'{name}__iexact': term})
    if 'rank' not in qs.query.annotations:
        qs = qs.annotate(rank=Value(ICONTAINS_SCORE, output_field=FloatField()))
    age = [F(newest).desc(nulls_last=True)] if newest else []
    return qs.annotate(
        tier=Case(
            When(same, then=0),
            When(**{f'{title}__istartswith': term}, then=1),
            When(**{f'{title}__icontains': term}, then=2),
            default=3,
            output_field=IntegerField(),
        ),
        sort_title=Lower(title),
    ).order_by('tier', '-rank', *age, 'sort_title', 'pk')


def _location_subtitle_and_meta(location: Location) -> tuple[str, dict[str, Any]]:
    parts: list[str] = []
    meta: dict[str, Any] = {}

    if location.location:
        parts.append(location.location)

    if location.category_id:
        meta['category_icon'] = location.category.icon or '🌍'
        meta['category_name'] = location.category.display_name or location.category.name
        parts.append(meta['category_name'])

    if location.country_id and not parts:
        parts.append(location.country.name)

    return ' · '.join(parts), meta


@dataclass
class SearchHit:
    type: str
    id: str
    title: str
    subtitle: str
    url: str
    score: float
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            'type': self.type,
            'id': self.id,
            'title': self.title,
            'subtitle': self.subtitle,
            'url': self.url,
            'score': round(self.score, 4),
            'meta': self.meta,
        }


# One kind of result: every match, best first, and how to show one of them.
Matches = tuple[QuerySet, Callable[[Any], SearchHit]]


def _score(row) -> float:
    return float(row.rank or 0) or PARTIAL_MATCH_SCORE


def normalize_query(query: str) -> str:
    normalized = query.strip()
    if len(normalized) < 2:
        raise SearchValidationError('Search query must be at least 2 characters')
    if len(normalized) > 100:
        normalized = normalized[:100]
    return normalized


def _search_vector(*field_names: str) -> SearchVector:
    return SearchVector(*field_names, config='english')


def _collection_subtitle(collection: Collection | None) -> str:
    if collection is None:
        return ''
    return collection.name


def _collection_url(collection_id) -> str:
    return f'/collections/{collection_id}'


def _in_my_collections(model, user: User, path: str = 'collection') -> list[QuerySet]:
    """Parts for ``in_any``: the rows whose ``path`` is a collection ``user`` owns or is a member of."""
    return [model.objects.filter(**{f'{path}__{who}': user}).values('pk') for who in ('user', 'shared_with')]


def _search_locations(user: User, term: str) -> Matches:
    """
    Your locations (``where_ive_been_q``: the ones you own and the ones you travelled to) and every
    location in a collection you own or are a member of. The ones you travelled to are all in such a
    collection, so they need no part of their own.
    """
    vector = _search_vector('name', 'description', 'location')
    icontains_fields = ('name', 'description', 'location')
    base_qs = Location.objects.filter(
        in_any(Location.objects.filter(user=user).values('pk'), *_in_my_collections(Location, user, 'collections'))
    ).select_related('country', 'category')
    matched = _apply_text_search(base_qs, vector, term, icontains_fields)

    def show(location) -> SearchHit:
        subtitle, meta = _location_subtitle_and_meta(location)
        return SearchHit(
            type='location',
            id=str(location.id),
            title=location.name,
            subtitle=subtitle,
            url=f'/locations/{location.id}',
            score=_score(location),
            meta=meta,
        )

    return _best_first(matched, term, newest='updated_at'), show


def _search_collections(user: User, term: str) -> Matches:
    vector = _search_vector('name', 'description')
    icontains_fields = ('name', 'description')
    base_qs = Collection.objects.filter(
        in_any(
            Collection.objects.filter(user=user).values('pk'), Collection.objects.filter(shared_with=user).values('pk')
        )
    )
    matched = _apply_text_search(base_qs, vector, term, icontains_fields)

    def show(collection) -> SearchHit:
        is_shared = collection.user_id != user.id
        return SearchHit(
            type='collection',
            id=str(collection.id),
            title=collection.name,
            subtitle=collection.description or '',
            url=_collection_url(collection.id),
            score=_score(collection),
            meta={'is_shared': is_shared},
        )

    return _best_first(matched, term, newest='updated_at'), show


def _search_collection_entity(
    *,
    entity_type: str,
    model,
    user: User,
    term: str,
    vector_fields: tuple[str, ...],
) -> Matches:
    """Yours, and everyone's in a collection you own or are a member of."""
    vector = _search_vector(*vector_fields)
    base_qs = model.objects.filter(
        in_any(model.objects.filter(user=user).values('pk'), *_in_my_collections(model, user))
    ).select_related('collection')
    matched = _apply_text_search(base_qs, vector, term, vector_fields)

    def show(obj) -> SearchHit:
        collection = getattr(obj, 'collection', None)
        url = _collection_url(collection.id) if collection else '/collections'
        return SearchHit(
            type=entity_type,
            id=str(obj.id),
            title=obj.name,
            subtitle=_collection_subtitle(collection),
            url=url,
            score=_score(obj),
            meta={'collection_id': str(collection.id), 'collection_name': collection.name} if collection else {},
        )

    return _best_first(matched, term, newest='updated_at'), show


def _activity_link(activity: Activity) -> tuple[str, str, dict[str, Any]]:
    """Where an activity hit goes, its subtitle and meta: its place, its trip day, or its trip's Ideas."""
    if activity.visit_id:
        location = activity.visit.location
        return f'/locations/{location.id}', location.name, {'location_id': str(location.id), 'location_name': location.name}
    collection = activity.day.collection if activity.day_id else activity.collection
    if collection is None:
        return '/locations', activity.sport_type, {}
    url = _collection_url(collection.id)
    if activity.day_id and activity.day.index is not None:
        url += f'?view=itinerary&day={activity.day.index}'
    return url, collection.name, {'collection_id': str(collection.id), 'collection_name': collection.name}


def _search_activities(user: User, term: str) -> Matches:
    """
    Yours on visits you may read, and everyone's on a day or in the Ideas of a collection you own or
    are a member of: what the activity endpoint gives you (a day activity of yours in a trip you
    left is not).
    """
    from adventures.services.visit_access import readable_visits_q

    vector = _search_vector('name')
    icontains_fields = ('name',)
    readable = Visit.objects.filter(readable_visits_q(user)).values('pk')
    base_qs = Activity.objects.filter(
        in_any(
            Activity.objects.filter(user=user, visit__in=readable).values('pk'),
            *_in_my_collections(Activity, user, 'day__collection'),
            *_in_my_collections(Activity, user),
        )
    ).select_related('visit__location', 'day__collection', 'collection')
    matched = _apply_text_search(base_qs, vector, term, icontains_fields)

    def show(activity) -> SearchHit:
        url, subtitle, meta = _activity_link(activity)
        return SearchHit(
            type='activity',
            id=str(activity.id),
            title=activity.name,
            subtitle=subtitle,
            url=url,
            score=_score(activity),
            meta=meta,
        )

    return _best_first(matched, term, newest='start_date'), show


def _search_countries(term: str) -> Matches:
    vector = _search_vector('name', 'country_code')
    icontains_fields = ('name', 'country_code')
    base_qs = Country.objects.all()
    matched = _apply_text_search(base_qs, vector, term, icontains_fields)

    def show(country) -> SearchHit:
        return SearchHit(
            type='country',
            id=country.country_code,
            title=country.name,
            subtitle=country.country_code,
            url=f'/worldtravel/{country.country_code}',
            score=_score(country),
        )

    return _best_first(matched, term, also_equal=('country_code',)), show


def _search_regions(user: User, term: str) -> Matches:
    visited_region_ids = visited_region_ids_for(user.id)
    base_qs = Region.objects.filter(_icontains_filter(term, ('name',))).select_related('country')

    def show(region) -> SearchHit:
        country_code = region.country.country_code if region.country_id else region.id.split('-')[0]
        return SearchHit(
            type='region',
            id=region.id,
            title=region.name,
            subtitle=region.country.name if region.country_id else '',
            url=f'/worldtravel/{country_code}/{region.id}',
            score=_score(region),
            meta={'is_visited': region.id in visited_region_ids},
        )

    return _best_first(base_qs, term), show


def _search_cities(user: User, term: str) -> Matches:
    visited_city_ids = set(
        VisitedCity.objects.filter(user=user).values_list('city_id', flat=True)
    )
    base_qs = City.objects.filter(_icontains_filter(term, ('name',))).select_related('region__country')

    def show(city) -> SearchHit:
        country_code = city.region.country.country_code if city.region_id and city.region.country_id else ''
        return SearchHit(
            type='city',
            id=city.id,
            title=city.name,
            subtitle=f'{city.region.name}, {city.region.country.name}' if city.region_id else '',
            url=f'/worldtravel/{country_code}/{city.region_id}' if country_code and city.region_id else '/worldtravel',
            score=_score(city),
            meta={'is_visited': city.id in visited_city_ids},
        )

    return _best_first(base_qs, term), show


def _search_users(term: str, viewer=None) -> Matches:
    # Profiles the searcher may see: public ones and those shown to signed-in users.
    base_qs = User.objects.filter(
        _icontains_filter(term, ('username', 'first_name', 'last_name'))
        & visible_profiles_q(viewer)
    ).annotate(full_name=Concat('first_name', Value(' '), 'last_name'))

    def show(profile_user) -> SearchHit:
        display_name = profile_user.get_full_name() or profile_user.username
        return SearchHit(
            type='user',
            id=str(profile_user.uuid),
            title=display_name,
            subtitle=f'@{profile_user.username}',
            url=f'/profile/{profile_user.username}',
            score=_score(profile_user),
        )

    return _best_first(base_qs, term, title='full_name', also_equal=('username', 'first_name', 'last_name')), show


def global_search(
    user: User,
    query: str,
    *,
    types: set[str] | None = None,
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    term = normalize_query(query)
    search_types = types or ALL_SEARCH_TYPES
    invalid_types = search_types - ALL_SEARCH_TYPES
    if invalid_types:
        raise SearchValidationError(f'Invalid search types: {", ".join(sorted(invalid_types))}')

    limit = max(1, min(limit, 50))
    offset = max(0, offset)

    searchers: dict[str, Any] = {
        'location': lambda: _search_locations(user, term),
        'collection': lambda: _search_collections(user, term),
        'lodging': lambda: _search_collection_entity(
            entity_type='lodging',
            model=Lodging,
            user=user,
            term=term,
            vector_fields=('name', 'description', 'location'),
        ),
        'transportation': lambda: _search_collection_entity(
            entity_type='transportation',
            model=Transportation,
            user=user,
            term=term,
            vector_fields=('name', 'description', 'from_location', 'to_location'),
        ),
        'note': lambda: _search_collection_entity(
            entity_type='note',
            model=Note,
            user=user,
            term=term,
            vector_fields=('name', 'content'),
        ),
        'checklist': lambda: _search_collection_entity(
            entity_type='checklist',
            model=Checklist,
            user=user,
            term=term,
            vector_fields=('name',),
        ),
        'activity': lambda: _search_activities(user, term),
        'country': lambda: _search_countries(term),
        'region': lambda: _search_regions(user, term),
        'city': lambda: _search_cities(user, term),
        'user': lambda: _search_users(term, user),
    }

    facets: dict[str, int] = {}
    ranked: list[tuple[tuple[int, int, int], Any, Callable[[Any], SearchHit]]] = []
    end = offset + limit
    for search_type in sorted(search_types):
        matches, show = searchers[search_type]()
        # Nothing past `end` in its own kind can be on this page. The count of all matches comes with
        # the rows, so the text is searched once.
        rows = list(matches.annotate(matched=Window(Count('pk')))[:end])
        facets[search_type] = rows[0].matched if rows else 0
        kind = TYPE_ORDER.index(search_type)
        ranked += [((row.tier, kind, place), row, show) for place, row in enumerate(rows)]

    ranked.sort(key=lambda entry: entry[0])

    return {
        'query': term,
        'total': sum(facets.values()),
        'limit': limit,
        'offset': offset,
        'results': [show(row).to_dict() for _, row, show in ranked[offset:end]],
        'facets': facets,
    }
