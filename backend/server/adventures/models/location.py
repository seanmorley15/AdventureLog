import logging
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.gis.db import models as gis_models
from django.contrib.postgres.fields import ArrayField
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from djmoney.models.fields import MoneyField

from .managers import LocationManager
from adventures.utils.get_is_visited import is_location_visited
from core.geo import has_coordinates
from core.timezones import TIMEZONES
from worldtravel.models import City, Country, Region

from .base import User, default_user


logger = logging.getLogger(__name__)


def _queue_geocode(location_id):
    """
    Queue a job that fills in the place's country, region and city.

    The job is queued in the saving transaction, so it exists exactly when the place does and the
    worker finds the row. Places queued twice before the job runs share one job, which reads the
    coordinates when it runs. A queue that cannot be written to never fails the save.
    """
    from adventures.tasks import geocode_location
    from procrastinate.exceptions import AlreadyEnqueued

    try:
        with transaction.atomic():
            geocode_location.configure(queueing_lock=f'geocode:{location_id}').defer(location_id=location_id)
    except AlreadyEnqueued:
        pass
    except Exception:
        logger.exception('Could not queue geocoding for location %s', location_id)


def _coordinate_key(point):
    """A comparable value for a location's point, or None when it has no usable coordinates."""
    if not has_coordinates(point):
        return None
    return (round(point.x, 6), round(point.y, 6))

def visit_counted_key(visit):
    """The fields that decide whether and where a visit counts; None when one was not loaded."""
    fields = ('start_date', 'end_date', 'timezone', 'location_id')
    if any(name not in visit.__dict__ for name in fields):
        return None
    return tuple(visit.__dict__[name] for name in fields)


def location_place_key(location):
    """A location's region and city; None when one was not loaded."""
    if 'region_id' not in location.__dict__ or 'city_id' not in location.__dict__:
        return None
    return (location.region_id, location.city_id)


class Visit(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    location = models.ForeignKey('Location', on_delete=models.CASCADE, related_name='visits')
    start_date = models.DateTimeField(null=True, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    timezone = models.CharField(max_length=50, choices=[(tz, tz) for tz in TIMEZONES], null=True, blank=True)
    notes = models.TextField(blank=True, null=True)
    # One rating for the visit, shared by its travelers. A location shows the average of these.
    rating = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(5)])
    # What the visit cost, in its own currency; the location's price is what was expected.
    cost = MoneyField(max_digits=12, decimal_places=2, null=True, blank=True)
    travelers = models.ManyToManyField(User, related_name='visits_traveled', blank=True)
    # The trip it was marked visited from. Its members see it whatever happens to the plan later.
    # None for a visit added outside any trip (and for older visits never logged from a plan).
    collection = models.ForeignKey(
        'Collection', on_delete=models.SET_NULL, null=True, blank=True, related_name='visits'
    )
    # Who marked it. They may change its travelers like the location owner, and undo it for everyone
    # for a short while (``travelers.remove_or_delete``). Unset for visits from before it was recorded
    # and for ones a guest link added.
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+', editable=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Generic relations for images and attachments
    images = GenericRelation('ContentImage', related_query_name='visit')
    attachments = GenericRelation('ContentAttachment', related_query_name='visit')

    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # What decides whether it counts, as loaded, so a save that changes it can re-sync the
        # visited regions of its travelers (``signals.resync_when_a_visit_moves``).
        instance._counted_key = visit_counted_key(instance)
        return instance

    def clean(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValidationError('The start date must be before or equal to the end date.')

    def __str__(self):
        return f"{self.location.name} - {self.start_date} to {self.end_date}"

class Location(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, default=default_user)
    # Who added the place. A collaborator's addition to a trip belongs to the trip owner, so
    # this is what lets them take it out again. Unset for places from before it was recorded.
    created_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+', editable=False
    )
    category = models.ForeignKey('Category', on_delete=models.SET_NULL, blank=True, null=True)
    name = models.CharField(max_length=200)
    location = models.CharField(max_length=200, blank=True, null=True)
    tags = ArrayField(models.CharField(max_length=100), blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    rating = models.FloatField(blank=True, null=True)
    price = MoneyField(max_digits=12, decimal_places=2, default_currency='USD', null=True, blank=True)
    link = models.URLField(blank=True, null=True, max_length=2083)
    is_public = models.BooleanField(default=False)
    coordinates = gis_models.PointField(srid=4326, null=True, blank=True)
    city = models.ForeignKey(City, on_delete=models.SET_NULL, blank=True, null=True)
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, blank=True, null=True)
    country = models.ForeignKey(Country, on_delete=models.SET_NULL, blank=True, null=True)
    collections = models.ManyToManyField('Collection', blank=True, related_name='locations')
    # The place this is someone's own copy of, made when they lost access to it or took their
    # visits (``travelers.take_my_visits``). Lets them merge it back when they rejoin its trip.
    copied_from = models.ForeignKey(
        'self', on_delete=models.SET_NULL, null=True, blank=True, related_name='traveler_copies', editable=False
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Generic relations for images and attachments
    images = GenericRelation('ContentImage', related_query_name='location')
    attachments = GenericRelation('ContentAttachment', related_query_name='location')

    objects = LocationManager()

    def is_visited_status(self, user=None):
        return is_location_visited(self, user)

    def clean(self, skip_shared_validation=False):
        """
        Validate model constraints.
        skip_shared_validation: Skip validation when called by shared users
        """
        # Skip validation if this is a shared user update
        if skip_shared_validation:
            return
            
        # Check collections after the instance is saved (in save method or separate validation)
        if self.pk:  # Only check if the instance has been saved
            for collection in self.collections.all():
                # Only enforce same-user constraint for non-shared collections
                if self.user != collection.user:
                    # Check if this is a shared collection scenario
                    # Allow if the location owner has access to the collection through sharing
                    if not collection.shared_with.filter(uuid=self.user.uuid).exists():
                        raise ValidationError(f'Locations must be associated with collections owned by the same user or shared collections. Collection owner: {collection.user.username} Location owner: {self.user.username}')
        
        if self.category:
            if self.user != self.category.user:
                raise ValidationError(f'Locations must be associated with categories owned by the same user. Category owner: {self.category.user.username} Location owner: {self.user.username}')
            
    @classmethod
    def from_db(cls, db, field_names, values):
        instance = super().from_db(db, field_names, values)
        # Remember the coordinates a stored place was geocoded for, so saving it again
        # without moving it does not geocode it again. A place with no country yet has
        # not been resolved, so it is left to be tried on its next save.
        if 'coordinates' in field_names and ('country_id' not in field_names or instance.country_id):
            instance._geocoded_key = _coordinate_key(instance.coordinates)
        # The region and city as loaded, so moving the place re-syncs its travelers' visited
        # regions (``signals.resync_when_a_location_moves``).
        instance._place_key = location_place_key(instance)
        return instance

    def save(self, force_insert=False, force_update=False, using=None, update_fields=None, _skip_geocode=False, _skip_shared_validation=False):
        if force_insert and force_update:
            raise ValueError("Cannot force both insert and updating in model saving.")

        if not self.category:
            category, _ = Category.objects.get_or_create(
                user=self.user,
                name='general',
                defaults={'display_name': 'General', 'icon': '🌍'}
            )
            self.category = category

        result = super().save(
            force_insert=force_insert, force_update=force_update, using=using, update_fields=update_fields
        )

        # Validate collections after saving (since M2M relationships require saved instance)
        if self.pk:
            try:
                self.clean(skip_shared_validation=_skip_shared_validation)
            except ValidationError as e:
                # If validation fails, you might want to handle this differently
                # For now, we'll re-raise the error
                raise e

        # Skip when called from the geocode job itself, and during tests.
        if _skip_geocode or getattr(settings, 'DISABLE_BACKGROUND_GEOCODE', False):
            return result

        # A save that leaves the coordinates alone has nothing new to geocode.
        if update_fields is not None and 'coordinates' not in update_fields:
            return result

        key = _coordinate_key(self.coordinates)
        if key is not None and key != getattr(self, '_geocoded_key', None):
            self._geocoded_key = key
            _queue_geocode(str(self.id))

        return result

    def __str__(self):
        return self.name

class Category(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True, primary_key=True)
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, default=default_user)
    name = models.CharField(max_length=200)
    display_name = models.CharField(max_length=200)
    icon = models.CharField(max_length=200, default='🌍')

    class Meta:
        verbose_name_plural = 'Categories'
        unique_together = ['name', 'user']

    def clean(self) -> None:
        self.name = self.name.lower().strip()

        return super().clean()
    
    
    def __str__(self):
        return self.name + ' - ' + self.display_name + ' - ' + self.icon
