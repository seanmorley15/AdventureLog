"""What an encyclopedia adds to a place from the place sources."""

from typing import Optional

from adventures.providers.wikipedia import fetch_summary
from adventures.services.places.model import Place

# A description at least this long says enough by itself.
LONG_ENOUGH = 220


def add_background(place: Place, name: str, language: Optional[str]) -> None:
    """Add Wikipedia's summary to a place whose description is short or missing."""
    description = place.description or ''
    if len(description) >= LONG_ENOUGH:
        return
    summary = fetch_summary(name or place.name or '', language=language).data
    if summary:
        place.description = f'{description}\n\n### Background\n\n{summary}'.strip()
        place.description_source = '+'.join(filter(None, (place.description_source, 'wikipedia')))
