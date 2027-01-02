"""Merging your copies back into a trip you rejoined."""

from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from adventures.models import Collection
from adventures.serializers.rejoin import (
    MergeDuplicatesQuerySerializer,
    MergeDuplicatesResultSerializer,
    MergeDuplicatesSerializer,
    MyDuplicateSerializer,
)
from adventures.services import rejoin
from adventures.throttling import SharingPreviewThrottle
from core.parsing import as_uuid
from core.serializers import validated


class RejoinActionsMixin:
    @staticmethod
    def _joined_collection(request, pk):
        """The collection, for its owner and members (accounts only). 404 for anyone else, former members too."""
        collection_id = as_uuid(pk)
        user = request.user
        collection = None
        if collection_id and user.is_authenticated:
            collection = Collection.objects.filter(Q(user=user) | Q(shared_with=user), pk=collection_id).first()
        if collection is None:
            raise NotFound('Collection not found.')
        return collection

    @extend_schema(tags=['Sharing'], responses=MyDuplicateSerializer(many=True))
    @action(detail=True, methods=['get'], url_path='my-duplicates', throttle_classes=[SharingPreviewThrottle])
    def my_duplicates(self, request, pk=None):
        """
        List your copies of this collection's places

        The copies made for you when you lost access to a place in this collection (leaving or being
        removed, the place leaving it, a deletion) or when you took your visits, for a collection you
        are back in. `POST …/merge-duplicates/` folds them back. Owner and members.
        """
        collection = self._joined_collection(request, pk)
        return Response(MyDuplicateSerializer(rejoin.my_duplicates(collection, request.user), many=True).data)

    @extend_schema(
        tags=['Sharing'], request=MergeDuplicatesSerializer, parameters=[MergeDuplicatesQuerySerializer],
        responses=MergeDuplicatesResultSerializer,
    )
    @action(detail=True, methods=['post'], url_path='merge-duplicates', throttle_classes=[SharingPreviewThrottle])
    def merge_duplicates(self, request, pk=None):
        """
        Merge your copies back

        For each copy: you are added to the original's visits that are on the same dates as the copy's
        (visits you can see), the photos, files and activities you added to the copy's visits move onto
        them (one the original already has is not doubled), and the copy is deleted. A copy that would
        lose anything is skipped and left as it was, with a `reason`. Nobody is notified. `?dry_run=1`
        changes nothing. Owner and members.
        """
        collection = self._joined_collection(request, pk)
        dry_run = validated(MergeDuplicatesQuerySerializer, request.query_params)['dry_run']
        copy_ids = validated(MergeDuplicatesSerializer, request.data)['copy_ids']
        result = rejoin.merge(collection, request.user, copy_ids, dry_run=dry_run)
        return Response(MergeDuplicatesResultSerializer(result).data)
