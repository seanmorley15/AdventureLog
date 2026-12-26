"""Choosing the book: a trip gets a Trip Book, a folder gets a Field Guide."""

from __future__ import annotations

import re
from typing import Optional

from adventures.models import Collection

from .data import apply_story_groups, get_collection_for_pdf, keep_trip_visits
from .folder import build_field_guide
from .options import PdfOptions
from .trip import build_trip_book


def build_collection_pdf(collection: Collection, story: bool = False, options: Optional[PdfOptions] = None, viewer=None) -> bytes:
    """
    Return PDF bytes for the given collection.

    Members get the full plan, including prices and confirmation numbers.
    ``story=True`` is the public reader's copy and follows the story groups.
    ``viewer`` is the person exporting: places they travelled to are marked visited.
    Without a viewer or a story it is a guest link's copy: only the collection's own visits.
    """
    options = options or PdfOptions.from_params(None, user=viewer, collection=collection)
    if story:
        apply_story_groups(collection, viewer)
    elif viewer is None:
        keep_trip_visits(collection)
    if collection.type == Collection.Type.TRIP:
        return build_trip_book(collection, options, story, viewer)
    return build_field_guide(collection, options, story, viewer)


def collection_pdf_for(user, collection_id, *, params, story, guest) -> tuple[bytes, str]:
    """
    The PDF ``user`` (or someone signed out) downloads, and its file name: the one rule for the direct
    download and the background job. A guest link shows the trip's visits, also to someone signed in,
    who may have none of their own there, and leaves out reservation numbers as the page does.
    """
    collection = get_collection_for_pdf(collection_id)
    if guest:
        for lodging in collection.lodging_set.all():
            lodging.reservation_number = None
    options = PdfOptions.from_params(params, user=user, collection=collection)
    viewer = user if user.is_authenticated and not guest else None
    pdf = build_collection_pdf(collection, story=story, options=options, viewer=viewer)
    return pdf, pdf_filename_for_collection(collection)


def pdf_filename_for_collection(collection: Collection) -> str:
    raw = (collection.name or 'collection').strip()
    safe = re.sub(r'[^\w\s-]', '', raw, flags=re.UNICODE)
    safe = re.sub(r'[-\s]+', '_', safe).strip('_') or 'collection'
    suffix = 'trip_book' if collection.type == Collection.Type.TRIP else 'field_guide'
    return f'{safe}_{suffix}.pdf'
