"""Building the JSON of a backup from the database.

One exporter serves both kinds of file. A whole-account backup carries everything the user
owns, including who their collections are shared with, and everything members added to those
collections: a restore replaces them, additions included. The user's lodging, transport, notes and
checklists in other people's collections are marked ``in_others_collection`` with their own id as
``original_id``: a restore leaves those rows in place (Q35), so it skips one that is still there.
A collection archive carries one collection and what belongs to it, and leaves out sharing so the
file can be passed around without handing over access.

Both carry only the user's own travel: the visits they travelled on, at places they can still open
(``where_ive_been_q``). Other people's places are carried as private. A whole-account backup marks
other people's places ``travelled_copy``, with the original's id as ``travelled_from``. One in the
user's collections is carried as in a collection archive. One they only travelled to is carried as
their own copy would hold it (``travelers.take_my_visits``): only their visits and what they added
to them, the place's own photos without the owner's Immich ones, and no attachments or trails.
Restored, these become the importer's own places.
"""

from datetime import datetime

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.contenttypes.models import ContentType
from django.db.models import Prefetch, Q

from adventures.models import (
    Collection, CollectionItineraryDay, ContentImage, Location, Lodging, Note, Checklist, Transportation, Visit,
)
from adventures.utils.collection_type import BACKUP_SCHEMA
from adventures.services.day_plan.files import day_file_activities, day_file_images, day_file_trails
from adventures.services.visited import where_ive_been_q

from . import serialization as ser
from .media import ArchiveMedia

COLLECTION_ARCHIVE = 'collection'

# Everything a backup lists comes in a fixed order (ending in pk), so the same data always gives
# the same file. Rows a restore creates get new timestamps in file order, so ``created_at`` keeps
# the order through a restore and a second export.
CREATED = ('created_at', 'pk')
VISIT_ORDER = ('start_date', 'end_date', 'created_at', 'pk')
ACTIVITY_ORDER = ('start_date', 'name', 'pk')
TRAIL_ORDER = ('created_at', 'name', 'pk')


class BackupExporter:
    def __init__(self, user, collection=None):
        self.user = user
        self.collection = collection
        self.whole_account = collection is None

        if self.whole_account:
            # Oldest first: without an order the database returns them in whatever order it stores them.
            self.collections = list(user.collection_set.order_by('created_at', 'pk'))
            self.locations = list(user.location_set.order_by(*CREATED)) + list(
                Location.objects.filter(where_ive_been_q(user) | Q(collections__user=user))
                .exclude(user=user).distinct()
                .select_related('city', 'region', 'country', 'category').order_by('name', 'pk')
            )
            # What they own, and everything in their collections.
            rows = Q(user=user) | Q(collection__user=user)
        else:
            self.collections = [collection]
            self.locations = list(
                collection.locations.all().select_related('city', 'region', 'country', 'category').order_by(*CREATED)
            )
            rows = Q(collection=collection)
        self.transportation = list(Transportation.objects.filter(rows).order_by(*CREATED))
        self.notes = list(Note.objects.filter(rows).order_by(*CREATED))
        self.checklists = list(Checklist.objects.filter(rows).order_by(*CREATED))
        self.lodging = list(Lodging.objects.filter(rows).order_by(*CREATED))

        # Places in the exported collections, whoever owns them.
        self.collected_ids = set(
            Location.objects.filter(collections__in=self.collections).values_list('pk', flat=True)
        )
        self.collection_export_ids = {c.id: i for i, c in enumerate(self.collections)}
        self.export_ids = {
            'location': {obj.id: i for i, obj in enumerate(self.locations)},
            'transportation': {obj.id: i for i, obj in enumerate(self.transportation)},
            'note': {obj.id: i for i, obj in enumerate(self.notes)},
            'lodging': {obj.id: i for i, obj in enumerate(self.lodging)},
            'checklist': {obj.id: i for i, obj in enumerate(self.checklists)},
        }
        self.image_refs = {}
        self.visit_refs = {}
        self.placement_positions = {}

    # ---- what of a place is the user's

    def _travelled(self, location):
        """Someone else's place that is only here because the user travelled to it (a whole-account backup only)."""
        return location.user_id != self.user.pk and location.pk not in self.collected_ids

    def _visits(self, location):
        """The visits to ``location`` the user travelled on, oldest first."""
        return location.visits.filter(
            pk__in=Visit.objects.filter(travelers=self.user).values('pk')
        ).select_related('created_by').order_by(*VISIT_ORDER)

    def _mine(self, location, related):
        """``related`` (photos, files or activities of a visit), only the user's on a travelled place."""
        return related.filter(user=self.user) if self._travelled(location) else related.all()

    def _visit_activities(self, location, visit):
        return self._mine(location, visit.activities).order_by(*ACTIVITY_ORDER)

    def _visit_images(self, location, visit):
        """A visit's photos (``_mine``), without other people's Immich ones: only their account shows them."""
        return self._mine(location, visit.images).exclude(
            ~Q(user=self.user) & (Q(image__isnull=True) | Q(image=''))
        )

    def _place_images(self, location):
        """The place's photos; on someone else's place without the owner's Immich ones (only their account shows them)."""
        images = location.images.all()
        if location.user_id != self.user.pk:
            images = images.exclude(image__isnull=True).exclude(image='') | images.filter(user=self.user)
        return images

    def _place_attachments(self, location):
        return location.attachments.none() if self._travelled(location) else location.attachments.all()

    def _place_trails(self, location):
        return location.trails.none() if self._travelled(location) else location.trails.order_by(*TRAIL_ORDER)

    # ---- the JSON

    def build(self):
        data = {
            'version': getattr(settings, 'ADVENTURELOG_RELEASE_VERSION', 'unknown'),
            'backup_schema': BACKUP_SCHEMA,
        }
        if self.whole_account:
            data['export_date'] = datetime.now().isoformat()
            data['user_email'] = self.user.email
            data['user_username'] = self.user.username
        else:
            data['archive_kind'] = COLLECTION_ARCHIVE
        data.update({
            'categories': [], 'collections': [], 'locations': [], 'transportation': [],
            'notes': [], 'checklists': [], 'lodging': [], 'visited_cities': [], 'visited_regions': [],
            'itinerary_days': [], 'itinerary_items': [], 'day_trails': [], 'day_activities': [],
            'day_images': [],
        })

        if self.whole_account:
            data['visited_cities'] = [
                {'city': v.city_id, 'source': v.source} for v in self.user.visitedcity_set.order_by('id')
            ]
            data['visited_regions'] = [
                {'region': v.region_id, 'source': v.source} for v in self.user.visitedregion_set.order_by('id')
            ]
        data['categories'] = self._categories()

        data['locations'] = [self._location(i, location) for i, location in enumerate(self.locations)]
        data['transportation'] = [self._transportation(i, obj) for i, obj in enumerate(self.transportation)]
        data['notes'] = [self._note(i, obj) for i, obj in enumerate(self.notes)]
        data['checklists'] = [self._checklist(i, obj) for i, obj in enumerate(self.checklists)]
        data['lodging'] = [self._lodging(i, obj) for i, obj in enumerate(self.lodging)]
        data['itinerary_items'] = self._itinerary_items()

        for index, collection in enumerate(self.collections):
            data['collections'].append(self._collection(index, collection))
            for day in collection.itinerary_days.all().order_by('index', 'date', 'pk'):
                data['itinerary_days'].append({
                    'collection_export_id': index,
                    'index': day.index,
                    'date': ser.iso(day.date),
                    'name': day.name,
                    'description': day.description,
                })
            self._day_files(data, collection, index)

        self._primary_images(data)
        return data

    def _categories(self):
        if self.whole_account:
            categories = list(self.user.category_set.order_by('name', 'pk'))
            # Someone else's place has its owner's category; carried by name unless the user has one.
            names = {c.name for c in categories}
            for location in self.locations:
                if location.category_id and location.category.name not in names:
                    names.add(location.category.name)
                    categories.append(location.category)
        else:
            categories, seen = [], set()
            for location in self.locations:
                if location.category_id and location.category_id not in seen:
                    seen.add(location.category_id)
                    categories.append(location.category)
        return [
            {'name': c.name, 'display_name': c.display_name, 'icon': c.icon}
            for c in categories
        ]

    def _collection(self, index, collection):
        sharing = self.whole_account
        return {
            'export_id': index,
            'name': collection.name,
            'description': collection.description,
            'is_public': collection.is_public,
            'start_date': ser.iso(collection.start_date),
            'end_date': ser.iso(collection.end_date),
            'type': collection.type,
            'timezone': collection.timezone,
            'is_archived': collection.is_archived,
            'link': collection.link,
            'shared_with_user_ids': (
                [str(uuid) for uuid in collection.shared_with.order_by('pk').values_list('uuid', flat=True)]
                if sharing else []
            ),
            'visibility': collection.visibility,
            'story_groups': {name: True for name in Collection.STORY_GROUPS if collection.story_group(name)},
            'comment_access': collection.comment_access,
            'comments': self._comments(collection),
            'members': (
                [
                    {'user_uuid': str(member.user.uuid), 'role': member.role}
                    for member in collection.members.select_related('user').order_by(*CREATED)
                ] if sharing else []
            ),
            'guest_links': (
                [
                    {
                        'token': link.token,
                        'role': link.role,
                        'label': link.label,
                        'expires_at': ser.iso(link.expires_at),
                        'revoked_at': ser.iso(link.revoked_at),
                    }
                    for link in collection.guest_links.order_by(*CREATED)
                ] if sharing else []
            ),
        }

    def _comments(self, collection):
        """Both threads, oldest first. A reply names its parent by position."""
        comments = list(
            collection.comments.select_related('author_user', 'author_guest', 'day')
            .prefetch_related(Prefetch('mentions', queryset=get_user_model().objects.order_by('pk')))
            .order_by(*CREATED)
        )
        position = {comment.pk: i for i, comment in enumerate(comments)}
        return [
            {
                'export_id': i,
                'parent_export_id': position.get(comment.parent_id),
                'is_story': comment.is_story,
                'day_index': comment.day.index if comment.day_id else None,
                # Position of the placement in this file's itinerary_items.
                'placement_ref': self.placement_positions.get(comment.placement_id),
                'anchor_label': comment.anchor_label,
                'body': comment.body,
                'author_user_uuid': str(comment.author_user.uuid) if comment.author_user_id else None,
                # A guest token is a secret that opens the collection, so a shareable archive omits it.
                'author_guest_token': (
                    comment.author_guest.token if comment.author_guest_id and self.whole_account else None
                ),
                'author_name': comment.author_name,
                'mention_uuids': [str(user.uuid) for user in comment.mentions.all()],
                'created_at': comment.created_at.isoformat(),
                'edited_at': ser.iso(comment.edited_at),
            }
            for i, comment in enumerate(comments)
        ]

    def _remember_images(self, images, content_type, **where):
        # The same order as ``ser.serialize_images``, so ``image_index`` names the right photo.
        for image_index, image in enumerate(images.all().order_by(*ser.IMAGE_ORDER)):
            self.image_refs[image.id] = {
                'content_type': content_type,
                **where,
                'image_index': image_index,
                'immich_id': image.immich_id,
                'filename': ser.storage_basename(image.image.name) if image.image else None,
            }

    def _activity(self, activity):
        """The fields of an activity wherever it lives: on a visit, a day, or in Ideas."""
        start_lat, start_lng = ser.lat_lon_floats(activity.start_point)
        end_lat, end_lng = ser.lat_lon_floats(activity.end_point)
        return {
            'name': activity.name,
            'sport_type': activity.sport_type,
            'distance': ser.float_or_none(activity.distance),
            'moving_time': ser.seconds_or_none(activity.moving_time),
            'elapsed_time': ser.seconds_or_none(activity.elapsed_time),
            'rest_time': ser.seconds_or_none(activity.rest_time),
            'elevation_gain': ser.float_or_none(activity.elevation_gain),
            'elevation_loss': ser.float_or_none(activity.elevation_loss),
            'elev_high': ser.float_or_none(activity.elev_high),
            'elev_low': ser.float_or_none(activity.elev_low),
            'start_date': ser.iso(activity.start_date),
            'start_date_local': ser.iso(activity.start_date_local),
            'timezone': activity.timezone,
            'average_speed': ser.float_or_none(activity.average_speed),
            'max_speed': ser.float_or_none(activity.max_speed),
            'average_cadence': ser.float_or_none(activity.average_cadence),
            'average_heart_rate': ser.float_or_none(activity.average_heart_rate),
            'max_heart_rate': ser.float_or_none(activity.max_heart_rate),
            'calories': ser.float_or_none(activity.calories),
            'start_lat': start_lat,
            'start_lng': start_lng,
            'end_lat': end_lat,
            'end_lng': end_lng,
            'external_service_id': activity.external_service_id,
            'gpx_filename': ser.storage_basename(activity.gpx_file.name) if activity.gpx_file else None,
            'images': ser.serialize_images(activity.images),
        }

    def _visit_activity(self, activity):
        return {**self._activity(activity), 'trail_name': activity.trail.name if activity.trail else None}

    def _location(self, index, location):
        lat, lon = ser.lat_lon_strings(location.coordinates)
        price, price_currency = ser.money_fields(location.price)
        data = {
            'export_id': index,
            'name': location.name,
            'location': location.location,
            'tags': location.tags,
            'description': location.description,
            'rating': location.rating,
            'price': price,
            'price_currency': price_currency,
            'link': location.link,
            'is_public': location.is_public,
            'longitude': lon,
            'latitude': lat,
            'city': location.city_id,
            'region': location.region_id,
            'country': location.country_id,
            # Country PKs are not stable across installs; the ISO code is.
            'country_code': location.country.country_code if location.country_id else None,
            'category_name': location.category.name if location.category else None,
            # Sorted: the M2M comes back in UUID order, which differs run to run.
            'collection_export_ids': sorted(
                self.collection_export_ids[collection_id]
                for collection_id in location.collections.values_list('id', flat=True)
                if collection_id in self.collection_export_ids
            ),
            'visits': [],
            'trails': [],
            'images': [],
            'attachments': [],
        }

        if location.user_id != self.user.pk:
            # Restored, it is the importer's: public, it would show everyone the visits they went on.
            data['is_public'] = False
            if self.whole_account:
                data['travelled_copy'] = True
                data['travelled_from'] = str(location.pk)  # tells a restore which visits are still there

        for visit_index, visit in enumerate(self._visits(location)):
            self.visit_refs[visit.id] = [index, visit_index]
            images = self._visit_images(location, visit)
            cost, cost_currency = ser.money_fields(visit.cost)
            data['visits'].append({
                'export_id': visit_index,
                'start_date': ser.iso(visit.start_date),
                'end_date': ser.iso(visit.end_date),
                'timezone': visit.timezone,
                'notes': visit.notes,
                'rating': visit.rating,
                'cost': cost,
                'cost_currency': cost_currency,
                # The trip it was marked from; null when that trip is not in this file.
                'collection_export_id': self._collection_ref(visit),
                # Who marked it, as comment authors are kept: a restore keeps it only when that was the importer.
                'created_by_user_uuid': str(visit.created_by.uuid) if visit.created_by_id else None,
                'activities': [self._visit_activity(a) for a in self._visit_activities(location, visit)],
                'images': ser.serialize_images(images),
                'attachments': ser.serialize_attachments(self._mine(location, visit.attachments)),
            })
            self._remember_images(images, 'visit', location_export_id=index, visit_export_id=visit_index)

        data['trails'] = [ser.serialize_trail(trail) for trail in self._place_trails(location)]
        data['images'] = ser.serialize_images(self._place_images(location))
        self._remember_images(self._place_images(location), 'location', location_export_id=index)
        data['attachments'] = ser.serialize_attachments(self._place_attachments(location))
        return data

    def _collection_ref(self, obj):
        return self.collection_export_ids.get(obj.collection_id)

    def _others_collection_marker(self, obj):
        """For a whole-account backup, marks a row in someone else's collection with its id (absent otherwise)."""
        if self.whole_account and obj.collection_id and obj.collection_id not in self.collection_export_ids:
            return {'in_others_collection': True, 'original_id': str(obj.id)}
        return {}

    def _transportation(self, index, transport):
        origin_lat, origin_lon = ser.lat_lon_strings(transport.origin)
        destination_lat, destination_lon = ser.lat_lon_strings(transport.destination)
        price, price_currency = ser.money_fields(transport.price)
        self._remember_images(transport.images, 'transportation', object_export_id=index)
        return {
            'export_id': index,
            'type': transport.type,
            'name': transport.name,
            'description': transport.description,
            'rating': transport.rating,
            'price': price,
            'price_currency': price_currency,
            'link': transport.link,
            'date': ser.iso(transport.date),
            'end_date': ser.iso(transport.end_date),
            'start_timezone': transport.start_timezone,
            'end_timezone': transport.end_timezone,
            'flight_number': transport.flight_number,
            'start_code': transport.start_code,
            'end_code': transport.end_code,
            'from_location': transport.from_location,
            'origin_latitude': origin_lat,
            'origin_longitude': origin_lon,
            'destination_latitude': destination_lat,
            'destination_longitude': destination_lon,
            'to_location': transport.to_location,
            'is_public': transport.is_public,
            'collection_export_id': self._collection_ref(transport),
            **self._others_collection_marker(transport),
            'images': ser.serialize_images(transport.images),
            'attachments': ser.serialize_attachments(transport.attachments),
        }

    def _note(self, index, note):
        self._remember_images(note.images, 'note', object_export_id=index)
        return {
            'export_id': index,
            'name': note.name,
            'content': note.content,
            'links': note.links,
            'date': ser.iso(note.date),
            'is_public': note.is_public,
            'is_private': note.is_private,
            'collection_export_id': self._collection_ref(note),
            **self._others_collection_marker(note),
            'images': ser.serialize_images(note.images),
            'attachments': ser.serialize_attachments(note.attachments),
        }

    def _checklist(self, index, checklist):
        return {
            'export_id': index,
            'name': checklist.name,
            'date': ser.iso(checklist.date),
            'is_public': checklist.is_public,
            'collection_export_id': self._collection_ref(checklist),
            **self._others_collection_marker(checklist),
            'items': [
                {'name': item.name, 'is_checked': item.is_checked, 'is_private': item.is_private}
                for item in checklist.checklistitem_set.order_by(*CREATED)
            ],
        }

    def _lodging(self, index, lodging):
        lat, lon = ser.lat_lon_strings(lodging.coordinates)
        price, price_currency = ser.money_fields(lodging.price)
        self._remember_images(lodging.images, 'lodging', object_export_id=index)
        return {
            'export_id': index,
            'name': lodging.name,
            'type': lodging.type,
            'description': lodging.description,
            'rating': lodging.rating,
            'link': lodging.link,
            'check_in': ser.iso(lodging.check_in),
            'check_out': ser.iso(lodging.check_out),
            'timezone': lodging.timezone,
            'reservation_number': lodging.reservation_number,
            'price': price,
            'price_currency': price_currency,
            'latitude': lat,
            'longitude': lon,
            'location': lodging.location,
            'is_public': lodging.is_public,
            'collection_export_id': self._collection_ref(lodging),
            **self._others_collection_marker(lodging),
            'images': ser.serialize_images(lodging.images),
            'attachments': ser.serialize_attachments(lodging.attachments),
        }

    def _primary_images(self, data):
        for index, collection in enumerate(self.collections):
            primary = collection.primary_image
            if primary and primary.id in self.image_refs:
                data['collections'][index]['primary_image'] = self.image_refs[primary.id]

    def _itinerary_items(self):
        items = []
        for index, collection in enumerate(self.collections):
            for row in collection.itinerary_items.select_related('day', 'content_type').order_by(
                'date', 'order', 'created_at', 'pk'
            ):
                kind = row.content_type.model
                reference = self.export_ids.get(kind, {}).get(row.object_id)
                if reference is None:
                    continue
                self.placement_positions[row.id] = len(items)
                items.append({
                    'collection_export_id': index,
                    'content_type': kind,
                    'item_reference': reference,
                    'date': ser.iso(row.date),
                    'is_global': row.is_global,
                    'order': row.order,
                    'day_index': row.day.index if row.day_id else None,
                    'span_end_index': row.span_end_index,
                    'is_optional': row.is_optional,
                    'start_time': ser.iso(row.start_time),
                    'end_time': ser.iso(row.end_time),
                    'timezone': row.timezone,
                    'logged_visit_ref': self.visit_refs.get(row.logged_visit_id),
                })
        return items

    def _day_files(self, data, collection, collection_export_id):
        """Trails, activities, and photos whose parent is a day or Ideas."""
        trail_keys = {}
        for trail in day_file_trails(collection):
            export_id = len(data['day_trails'])
            trail_keys[trail.id] = export_id
            data['day_trails'].append({
                'export_id': export_id,
                'collection_export_id': collection_export_id,
                'day_index': trail.day.index if trail.day_id else None,
                'name': trail.name,
                'link': trail.link,
                'wanderer_id': trail.wanderer_id,
                'wanderer_author_username': trail.wanderer_author_username,
                'wanderer_author_domain': trail.wanderer_author_domain,
                'span_end_index': trail.span_end_index,
                'images': ser.serialize_images(trail.images),
            })
        for activity in day_file_activities(collection):
            data['day_activities'].append({
                **self._activity(activity),
                'collection_export_id': collection_export_id,
                'day_index': activity.day.index if activity.day_id else None,
                'trail_export_id': trail_keys.get(activity.trail_id),
            })
        day_type = ContentType.objects.get_for_model(CollectionItineraryDay)
        collection_type = ContentType.objects.get_for_model(Collection)
        for image in day_file_images(collection).select_related('content_type'):
            if image.content_type_id not in (day_type.id, collection_type.id):
                continue
            entry = ser.serialize_images(ContentImage.objects.filter(pk=image.pk))
            if not entry:
                continue
            payload = entry[0]
            payload['collection_export_id'] = collection_export_id
            if image.content_type_id == day_type.id:
                day = CollectionItineraryDay.objects.filter(pk=image.object_id).first()
                payload['day_index'] = day.index if day else None
            else:
                payload['day_index'] = None
            data['day_images'].append(payload)

    # ---- the files

    def write_media(self, archive):
        """Add every stored file the JSON refers to."""
        media = ArchiveMedia(archive)
        for location in self.locations:
            for image in self._place_images(location).order_by(*ser.IMAGE_ORDER):
                media.add_image(image)
            for attachment in self._place_attachments(location).order_by(*ser.ATTACHMENT_ORDER):
                media.add_attachment(attachment)
            for visit in self._visits(location):
                for image in self._visit_images(location, visit).order_by(*ser.IMAGE_ORDER):
                    media.add_image(image)
                for attachment in self._mine(location, visit.attachments).order_by(*ser.ATTACHMENT_ORDER):
                    media.add_attachment(attachment)
                for activity in self._visit_activities(location, visit):
                    media.add_gpx(activity)
                    for image in activity.images.order_by(*ser.IMAGE_ORDER):
                        media.add_image(image)
            for trail in self._place_trails(location):
                for image in trail.images.order_by(*ser.IMAGE_ORDER):
                    media.add_image(image)

        for collection in self.collections:
            for activity in day_file_activities(collection):
                media.add_gpx(activity)
            for image in day_file_images(collection):
                media.add_image(image)

        for record in (*self.transportation, *self.notes, *self.lodging):
            for image in record.images.order_by(*ser.IMAGE_ORDER):
                media.add_image(image)
            for attachment in record.attachments.order_by(*ser.ATTACHMENT_ORDER):
                media.add_attachment(attachment)
