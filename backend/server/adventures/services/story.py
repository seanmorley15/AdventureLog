"""
The published story: what a public reader receives.

Built by whitelisting the member payload, never by deleting from it, so a new
field stays private until it is added here. Each group is off until the owner
turns it on:

- ``place_details``: place descriptions, links, and ratings. This copies them
  into the story only; the place record and its own page stay private.
- ``costs``: prices.
- ``reservations``: reservation and flight numbers, booking links.
- ``attachments``: attachment files.
- ``lodging_address``: lodging address and pin.
- ``coordinates``: place pins and addresses, transport endpoints, photo GPS.
- ``gpx``: day activity tracks, and the tracks of attached GPX files when ``attachments`` is on too.
- ``note_text``: note bodies and links, lodging and transport descriptions.
- ``checklist_text``: checklist item text.
- ``visit_notes``: the notes of this trip's visits the owner went on, only while
  the story names the owner (``story_visit_notes``, shared with the story PDF).

A note or checklist item marked ``is_private`` stays hidden even when its group
is on. Categories, tags, visits, and members are not part of the story, except
that a place's photos include the photos of this trip's visits there, each
naming its visit (``services.gallery``, shared with the story PDF), and the
``visit_notes`` group.
"""
from __future__ import annotations
from django.db.models import Q

from adventures.services.visit_ratings import rating_summaries
from core.visibility import can_see_profile_level

COLLECTION_FIELDS = (
    'id', 'name', 'description', 'type', 'start_date', 'end_date', 'timezone', 'day_count',
    'status', 'days_until_start', 'link', 'visibility', 'is_public', 'comment_access', 'created_at',
    'updated_at',
    'is_archived',
)
IMAGE_FIELDS = ('id', 'image', 'is_primary', 'source', 'content_type', 'object_id', 'visit')
ITEM_FIELDS = (
    'id', 'collection', 'content_type', 'object_id', 'item', 'date', 'is_global', 'order', 'day',
    'day_index', 'span_end_index', 'is_optional', 'start_time', 'end_time', 'timezone',
    'start_datetime', 'end_datetime', 'object_name',
)
DAY_FIELDS = ('id', 'collection', 'index', 'date', 'name', 'description')


def names_owner(collection, viewer):
    """Whether the story names its owner: only when ``viewer`` may see the owner's profile."""
    return can_see_profile_level(viewer, collection.user.profile_visibility)


def story_visit_notes(collection, viewer=None):
    """
    Per location id, the visits whose notes the ``visit_notes`` group shows, oldest first: this
    trip's visits (``gallery.story_visit_ids``) that someone the story names went on. The story names
    only its owner (``names_owner``); a visit with no travelers is its place owner's. Empty while the
    group is off. The web story and the story PDF both read it.
    """
    from adventures.services.travelers import trip_visits

    if not collection.story_group('visit_notes') or not names_owner(collection, viewer):
        return {}
    owner = collection.user
    visits = (
        trip_visits(collection)
        .filter(Q(travelers=owner) | Q(travelers__isnull=True, location__user=owner))
        .exclude(notes__isnull=True).exclude(notes='')
        .order_by('start_date', 'created_at')
    )
    notes = {}
    for visit in visits:
        notes.setdefault(visit.location_id, []).append(visit)
    return notes


def _visit_note(visit):
    return {
        'id': str(visit.pk),
        'start_date': visit.start_date.isoformat() if visit.start_date else None,
        'end_date': visit.end_date.isoformat() if visit.end_date else None,
        'timezone': visit.timezone,
        'notes': visit.notes,
    }


def _pick(data, fields):
    return {key: data[key] for key in fields if key in data}


def _images(images, groups):
    result = []
    for image in images or []:
        if not image:
            continue
        picked = _pick(image, IMAGE_FIELDS)
        if groups.get('coordinates'):
            picked.update(_pick(image, ('latitude', 'longitude')))
        result.append(picked)
    return result


def _attachments(attachments, groups):
    if not groups.get('attachments'):
        return []
    fields = ('id', 'file', 'extension', 'name')
    if groups.get('gpx'):
        fields += ('geojson',)
    return [_pick(a, fields) for a in attachments or [] if a]


def _location(data, groups, location_public, rating, visit_notes):
    picked = _pick(data, ('id', 'name', 'is_visited'))
    # Its own photos and this trip's visits' photos there (built for the story's trip).
    picked['images'] = _images(data.get('images'), groups)
    picked['visit_notes'] = [_visit_note(visit) for visit in visit_notes]
    if location_public or groups.get('place_details'):
        # A place its owner published keeps its own description and link. The
        # place_details group copies them into this story without publishing the place.
        picked.update(_pick(data, ('description', 'link')))
        picked['rating'] = rating
    if groups.get('coordinates'):
        picked.update(_pick(data, ('latitude', 'longitude', 'location', 'city', 'region', 'country')))
    if groups.get('costs'):
        picked.update(_pick(data, ('price', 'price_currency')))
    picked['attachments'] = _attachments(data.get('attachments'), groups)
    return picked


def _lodging(data, groups):
    picked = _pick(data, ('id', 'name', 'type', 'check_in', 'check_out', 'timezone', 'collection'))
    picked['images'] = _images(data.get('images'), groups)
    if groups.get('lodging_address'):
        picked.update(_pick(data, ('location', 'latitude', 'longitude')))
    if groups.get('reservations'):
        picked.update(_pick(data, ('reservation_number', 'link')))
    if groups.get('costs'):
        picked.update(_pick(data, ('price', 'price_currency')))
    if groups.get('note_text'):
        picked.update(_pick(data, ('description',)))
    picked['attachments'] = _attachments(data.get('attachments'), groups)
    return picked


def _transportation(data, groups):
    picked = _pick(data, (
        'id', 'name', 'type', 'date', 'end_date', 'start_timezone', 'end_timezone',
        'from_location', 'to_location', 'start_code', 'end_code', 'collection',
        'distance', 'travel_duration_minutes',
    ))
    picked['images'] = _images(data.get('images'), groups)
    if groups.get('coordinates'):
        picked.update(_pick(data, (
            'origin_latitude', 'origin_longitude', 'destination_latitude', 'destination_longitude',
        )))
    if groups.get('reservations'):
        picked.update(_pick(data, ('flight_number', 'link')))
    if groups.get('costs'):
        picked.update(_pick(data, ('price', 'price_currency')))
    if groups.get('note_text'):
        picked.update(_pick(data, ('description',)))
    picked['attachments'] = _attachments(data.get('attachments'), groups)
    return picked


def _note(data, groups):
    picked = _pick(data, ('id', 'name', 'date', 'collection'))
    if groups.get('note_text'):
        picked.update(_pick(data, ('content', 'links')))
    return picked


def _checklist(data, groups):
    picked = _pick(data, ('id', 'name', 'date', 'collection'))
    items = []
    if groups.get('checklist_text'):
        items = [
            _pick(item, ('id', 'name', 'is_checked'))
            for item in data.get('items') or []
            if not item.get('is_private')
        ]
    picked['items'] = items
    return picked


def _activity(data, groups):
    picked = _pick(data, (
        'id', 'day', 'collection', 'trail', 'name', 'sport_type', 'distance', 'moving_time',
        'elapsed_time', 'elevation_gain', 'elevation_loss', 'day_index',
    ))
    if groups.get('gpx'):
        picked.update(_pick(data, ('gpx_file', 'geojson')))
    if groups.get('coordinates'):
        picked.update(_pick(data, ('start_lat', 'start_lng', 'end_lat', 'end_lng')))
    return picked


def _trail(data, groups):
    return _pick(data, ('id', 'name', 'day', 'collection', 'span_end_index', 'day_index', 'link', 'provider', 'wanderer_link'))


def story_locations(rows, collection, viewer=None):
    """
    The story's locations, from the member payload of the ones loaded in ``collection.locations`` (all
    of them, or one page of a long list).
    """
    groups = {name: collection.story_group(name) for name in collection.STORY_GROUPS}
    places = list(collection.locations.all())
    public_location_ids = {str(place.pk) for place in places if place.is_public}
    # The rating the trip's owner sees, everyone's visit ratings counted (``visit_ratings``), as in the
    # story PDF. Shown only where the place's details are (``_location``).
    ratings = {str(pk): summary['average'] for pk, summary in rating_summaries(collection.user, places).items()}
    visit_notes = {str(pk): visits for pk, visits in story_visit_notes(collection, viewer).items()}
    return [
        _location(
            loc, groups, str(loc.get('id')) in public_location_ids, ratings.get(str(loc.get('id'))),
            visit_notes.get(str(loc.get('id')), []),
        )
        for loc in rows or []
    ]


def _named_owner(data, collection, viewer):
    """The owner as the story's only collaborator, or nobody when ``viewer`` may not see their profile."""
    owner = next((c for c in data.get('collaborators') or [] if c.get('is_owner')), None)
    if not owner or not names_owner(collection, viewer):
        return []
    return [_pick(owner, ('uuid', 'username', 'first_name', 'last_name', 'profile_pic', 'public_profile', 'is_owner'))]


def story_card(card, collection, viewer=None):
    """The card of ``collection`` for someone who only reads its story, from the member card."""
    groups = {name: collection.story_group(name) for name in collection.STORY_GROUPS}
    picked = _pick(card, (*COLLECTION_FIELDS, 'user', 'location_count'))
    picked['primary_image'] = (_images([card.get('primary_image')], groups) or [None])[0]
    picked['location_images'] = _images(card.get('location_images'), groups)
    picked['collaborators'] = _named_owner(card, collection, viewer)
    picked['shared_with'] = []
    picked['share_secret'] = None
    return picked


def build_story_payload(data, collection, viewer=None):
    """
    The story a public reader receives, from the member payload of ``collection``. The owner is
    named when ``viewer`` may see their profile.
    """
    groups = {name: collection.story_group(name) for name in collection.STORY_GROUPS}

    story = _pick(data, COLLECTION_FIELDS)
    story['story_groups'] = groups
    story['primary_image'] = (_images([data.get('primary_image')], groups) or [None])[0]

    story['collaborators'] = _named_owner(data, collection, viewer)

    story['locations'] = story_locations(data.get('locations'), collection, viewer)
    story['lodging'] = [_lodging(item, groups) for item in data.get('lodging') or []]
    story['transportations'] = [_transportation(item, groups) for item in data.get('transportations') or []]

    private_notes = set(
        str(pk) for pk in collection.note_set.filter(is_private=True).values_list('id', flat=True)
    )
    story['notes'] = [_note(n, groups) for n in data.get('notes') or [] if str(n.get('id')) not in private_notes]
    story['checklists'] = [_checklist(c, groups) for c in data.get('checklists') or []]

    story['itinerary'] = [
        _pick(item, ITEM_FIELDS)
        for item in data.get('itinerary') or []
        if str(item.get('object_id')) not in private_notes
    ]
    story['itinerary_days'] = [_pick(day, DAY_FIELDS) for day in data.get('itinerary_days') or []]
    story['day_activities'] = [_activity(a, groups) for a in data.get('day_activities') or []]
    story['day_trails'] = [_trail(t, groups) for t in data.get('day_trails') or []]
    story['day_images'] = _images(data.get('day_images'), groups)
    return story
