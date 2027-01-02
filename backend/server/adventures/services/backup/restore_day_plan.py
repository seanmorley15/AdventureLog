"""Restoring a backup's day plan: the days, what hangs off them, and the itinerary placements.

``DayPlanRestore`` is a mixin for ``BackupRestorer``. It reads the restorer's state
(``data``, ``archive``, ``user``, ``summary``, ``collections``, ``days``, ``placements`` and the
record registries) and its ``_images`` and ``_restore_file`` helpers, and fills in ``days`` and ``placements``. Files
older than schema 3 stored no days, so ``_build_day_plans`` builds them from the records' dates.
"""

import logging
from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_datetime

from adventures.models import (
    Activity, Collection, CollectionItineraryDay, CollectionItineraryItem, Trail,
)
from adventures.models.activity import validate_track_file_extension
from adventures.services import day_plan
from core.geo import make_point

from . import serialization as ser

logger = logging.getLogger(__name__)


def _seconds(value):
    return timedelta(seconds=float(value)) if value not in (None, '') else None


class DayPlanRestore:

    def _days(self):
        """Schema 3 and later store the days. Older files only stored placements by date."""
        for day_data in self.data.get('itinerary_days', []):
            collection = self.collections.get(day_data.get('collection_export_id'))
            if not collection:
                continue
            day = CollectionItineraryDay.objects.create(
                collection=collection,
                index=day_data.get('index'),
                date=day_data.get('date'),
                name=day_data.get('name'),
                description=day_data.get('description'),
            )
            if day.index is not None:
                self.days[(day_data.get('collection_export_id'), day.index)] = day
        self._day_files()

    def _day_files(self):
        """Schema 4: trails, activities, and photos whose parent is a day or Ideas."""
        trail_ids = {}
        trail_type = ContentType.objects.get_for_model(Trail)
        activity_type = ContentType.objects.get_for_model(Activity)
        day_type = ContentType.objects.get_for_model(CollectionItineraryDay)
        collection_type = ContentType.objects.get_for_model(Collection)

        def parent_of(item):
            """(collection, day) for a day file, or None when its collection or day is missing."""
            export_id = item.get('collection_export_id')
            collection = self.collections.get(export_id)
            if not collection:
                return None
            day_index = item.get('day_index')
            day = self.days.get((export_id, day_index)) if day_index else None
            if day_index and day is None:
                return None
            return collection, day

        for trail_data in self.data.get('day_trails') or []:
            parent = parent_of(trail_data)
            if parent is None:
                continue
            collection, day = parent
            parsed = ser.parse_trail(trail_data)
            if not parsed:
                self.summary['trails_skipped'] = self.summary.get('trails_skipped', 0) + 1
                continue
            trail = Trail(
                user=self.user,
                location=None,
                day=day,
                collection=None if day else collection,
                name=parsed['name'],
                link=parsed['link'],
                wanderer_id=parsed['wanderer_id'],
                wanderer_author_username=parsed['wanderer_author_username'],
                wanderer_author_domain=parsed['wanderer_author_domain'],
                span_end_index=trail_data.get('span_end_index') if day else None,
            )
            try:
                trail.save()  # checks the link and the Wanderer id
            except ValidationError as exc:
                logger.warning('Skipped trail import for a day (%r): %s', parsed['name'], exc)
                self.summary['trails_skipped'] = self.summary.get('trails_skipped', 0) + 1
                continue
            trail_ids[trail_data.get('export_id')] = trail
            self._images(trail_data.get('images') or [], trail_type, trail.id)
            self.summary['trails'] = self.summary.get('trails', 0) + 1

        for activity_data in self.data.get('day_activities') or []:
            parent = parent_of(activity_data)
            if parent is None:
                continue
            collection, day = parent
            activity = Activity(
                user=self.user,
                visit=None,
                day=day,
                collection=None if day else collection,
                trail=trail_ids.get(activity_data.get('trail_export_id')),
                name=activity_data.get('name') or 'Activity',
                sport_type=activity_data.get('sport_type') or 'General',
                distance=activity_data.get('distance'),
                moving_time=_seconds(activity_data.get('moving_time')),
                elapsed_time=_seconds(activity_data.get('elapsed_time')),
                rest_time=_seconds(activity_data.get('rest_time')),
                elevation_gain=activity_data.get('elevation_gain'),
                elevation_loss=activity_data.get('elevation_loss'),
                elev_high=activity_data.get('elev_high'),
                elev_low=activity_data.get('elev_low'),
                start_date=parse_datetime(activity_data['start_date']) if activity_data.get('start_date') else None,
                start_date_local=parse_datetime(activity_data['start_date_local']) if activity_data.get('start_date_local') else None,
                timezone=activity_data.get('timezone'),
                average_speed=activity_data.get('average_speed'),
                max_speed=activity_data.get('max_speed'),
                average_cadence=activity_data.get('average_cadence'),
                average_heart_rate=activity_data.get('average_heart_rate'),
                max_heart_rate=activity_data.get('max_heart_rate'),
                calories=activity_data.get('calories'),
                start_point=make_point(activity_data.get('start_lng'), activity_data.get('start_lat')),
                end_point=make_point(activity_data.get('end_lng'), activity_data.get('end_lat')),
                external_service_id=activity_data.get('external_service_id'),
            )
            gpx_filename = activity_data.get('gpx_filename')
            if gpx_filename and self._restore_file(activity, 'gpx_file', 'gpx', gpx_filename, validate_track_file_extension):
                self.summary['gpx_files'] = self.summary.get('gpx_files', 0) + 1
            activity.save()
            self._images(activity_data.get('images') or [], activity_type, activity.id)
            self.summary['activities'] = self.summary.get('activities', 0) + 1

        for image_data in self.data.get('day_images') or []:
            parent = parent_of(image_data)
            if parent is None:
                continue
            collection, day = parent
            if day is not None:
                self._images([image_data], day_type, day.id)
            else:
                self._images([image_data], collection_type, collection.id)

    def _itinerary_items(self, has_day_plan):
        registries = {
            'location': self.locations,
            'transportation': self.transportation,
            'note': self.notes,
            'lodging': self.lodging,
            'checklist': self.checklists,
        }
        for position, data in enumerate(self.data.get('itinerary_items', [])):
            collection = self.collections.get(data['collection_export_id'])
            if not collection:
                continue

            kind = data['content_type']
            registry = registries.get(kind)
            content_object = registry.get(data['item_reference']) if registry is not None else None
            if not content_object:
                continue

            is_global = bool(data.get('is_global', False))
            day = None
            placement = {}
            if has_day_plan:
                day = self.days.get((data['collection_export_id'], data.get('day_index')))
                logged_ref = data.get('logged_visit_ref')
                placement = {
                    'span_end_index': data.get('span_end_index') if day else None,
                    'is_optional': bool(data.get('is_optional', False)),
                    'start_time': data.get('start_time'),
                    'end_time': data.get('end_time'),
                    'timezone': data.get('timezone'),
                    'logged_visit': self.visits.get(tuple(logged_ref)) if logged_ref else None,
                }
            self.placements[position] = CollectionItineraryItem.objects.create(
                collection=collection,
                content_type=ContentType.objects.get_for_model(type(content_object)),
                object_id=content_object.id,
                day=day,
                date=data.get('date') if not is_global else None,
                is_global=is_global,
                order=data['order'],
                **placement,
            )
            self.summary['itinerary_items'] += 1
            logged = placement.get('logged_visit')
            if logged is not None and logged.id in self.untripped_visits:
                # Older files: a visit marked from a stop stays with that stop's trip.
                self.untripped_visits.discard(logged.id)  # the first stop wins, as migration 0100
                logged.collection = collection
                logged.save(update_fields=['collection'])

    def _build_day_plans(self):
        """Schema 2 and older stored no days: build the plan once per trip from the records' dates."""
        col_datas = {c.get('export_id'): c for c in self.data.get('collections', [])}
        for export_id, collection in self.collections.items():
            if collection.type != 'trip':
                continue
            collection.refresh_from_db()
            day_count = col_datas.get(export_id, {}).get('day_count')
            if not isinstance(day_count, int) or day_count < 1:
                day_count = None
            length = day_count or day_plan.inclusive_span(collection.start_date, collection.end_date) or 0
            if length > day_plan.MAX_DAYS:
                # Keep the rest of the backup: the trip gets its first days, and what is planned later goes to Ideas.
                day_plan.build_days(collection, day_plan.MAX_DAYS)
            elif day_count:
                day_plan.build_days(collection, day_count)
            else:
                day_plan.convert_collection(collection)
