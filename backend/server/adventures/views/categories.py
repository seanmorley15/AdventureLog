from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import serializers, viewsets
from rest_framework.response import Response

from adventures.models import Category, Location
from adventures.serializers import CategorySerializer
from adventures.services.visited import where_ive_been_q
from core.exceptions import APIError
from core.serializers import validated


class CategoryListQuerySerializer(serializers.Serializer):
    include_traveled = serializers.BooleanField(
        default=False,
        help_text='Also list the categories of places you travelled to but do not own (read-only, `read_only: '
        'true`), for a filter: one per name you have no category of, `num_locations` counting those places.',
    )


@extend_schema_view(
    list=extend_schema(parameters=[CategoryListQuerySerializer]),
    destroy=extend_schema(
        description='Its locations move to the `general` category, which is created if needed. The `general` '
        'category itself cannot be deleted (`400 protected_category`).'
    ),
)
class CategoryViewSet(viewsets.ModelViewSet):
    """Your location categories, each with a `name` (a slug), a `display_name` and an emoji `icon`."""

    openapi_tags = ['Categories & tags']
    openapi_resource_plural = 'categories'
    queryset = Category.objects.all()
    serializer_class = CategorySerializer

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Category.objects.none()
        return Category.objects.filter(user=self.request.user)

    def list(self, request, *args, **kwargs):
        """
        List your categories

        Yours only, unless `include_traveled`: then also the categories of the places you have been to on
        other people's trips, which only the location filters use (they match by `name`). Changing or
        deleting one of those is a 404, as for any category that is not yours. Every `num_locations` then
        counts what the location list shows for that name, places you travelled to included.
        """
        own = list(self.filter_queryset(self.get_queryset()))
        data = self.get_serializer(own, many=True).data
        if validated(CategoryListQuerySerializer, request.query_params)['include_traveled']:
            user = request.user
            # The same places the location list filters by category: yours in your own category, and
            # the ones you have been to that someone else owns, by their category's name.
            places = Location.objects.filter(where_ive_been_q(user)).filter(
                Q(category__user=user) | (Q(category__isnull=False) & ~Q(user=user))
            )
            counts = dict(places.values_list('category__name').annotate(total=Count('pk')).order_by())
            data += self._traveled(places.exclude(user=user), {category.name for category in own})
            for row in data:
                row['num_locations'] = counts.get(row['name'], 0)
        return Response(data)

    def _traveled(self, places, names):
        """The categories of ``places`` (someone else's) with a name not in ``names``, one per name."""
        categories = (
            Category.objects.filter(pk__in=places.exclude(category__name__in=names).values('category_id'))
            .order_by('name', 'pk').distinct('name')
        )
        return self.get_serializer(categories, many=True).data

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.name == 'general':
            raise APIError('The general category cannot be deleted.', code='protected_category')

        # set any locations with this category to a default category called general before deleting the category, if general does not exist create it for the user
        general_category = Category.objects.filter(user=request.user, name='general').first()

        if not general_category:
            general_category = Category.objects.create(user=request.user, name='general', icon='🌍', display_name='General')
        
        Location.objects.filter(category=instance).update(category=general_category)

        return super().destroy(request, *args, **kwargs)
