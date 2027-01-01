"""Item kinds and ordering constants shared across the day plan."""

from __future__ import annotations

import datetime




TEMP_ORDER_OFFSET = 1_000_000

# Ten years. Every day of a trip is a row; a trip that is already longer keeps its days.
MAX_DAYS = 3650

# Hotel hours (Q30): the local clock a lodging's missing check-in or check-out is filled at, in
# the stay's zone. A stay without a zone is filled as an all-day date instead.
LODGING_CHECK_IN_TIME = datetime.time(15, 0)
LODGING_CHECK_OUT_TIME = datetime.time(11, 0)

SPAN_TYPES = ('lodging', 'transportation')

GLOBAL_TYPES = ('note', 'checklist')

PLACEABLE_TYPES = ('location', 'lodging', 'transportation', 'note', 'checklist')

TYPE_PRIORITY = {'lodging': 0, 'location': 1, 'transportation': 2, 'note': 3, 'checklist': 4}
