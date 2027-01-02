"""
What a day edit moved: the bookings and visits whose dates changed, for the planner's "Moved" note.

A day edit runs inside ``collect_moves()``; the date writers (``rewrite_changed_spans``,
``shift_spans`` and ``follow_stop``) report each record they move to it with ``record_move``.
Outside a collector reporting does nothing. Dates are local dates in the record's own zone: a
lodging's check-in, a transport's departure, a visit's start.
"""
from __future__ import annotations

import datetime
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal

from .dates import local_date, visit_local_dates


@dataclass
class MovedRecord:
    kind: Literal['lodging', 'transportation', 'visit']
    id: str
    name: str
    before: datetime.date
    after: datetime.date

    def as_dict(self):
        return {
            'kind': self.kind, 'id': self.id, 'name': self.name,
            'before': self.before.isoformat(), 'after': self.after.isoformat(),
        }


_active: ContextVar[list[MovedRecord] | None] = ContextVar('day_plan_moves', default=None)


@contextmanager
def collect_moves():
    """Collect the records moved inside the block. A nested collector shares the outer one's list."""
    moves = _active.get()
    if moves is not None:
        yield moves
        return
    moves = []
    token = _active.set(moves)
    try:
        yield moves
    finally:
        _active.reset(token)


def start_date(kind, obj):
    """The local date a record starts on: check-in, departure, or a visit's start."""
    if obj is None:
        return None
    if kind == 'lodging':
        return local_date(obj.check_in, obj.timezone)
    if kind == 'transportation':
        return local_date(obj.date, obj.start_timezone)
    if kind == 'visit':
        return visit_local_dates(obj.start_date, obj.end_date, obj.timezone)[0]
    return None


def record_move(kind, obj, before):
    """
    Report that ``obj`` moved from the local date ``before``. A record moved twice in one edit is
    reported once, from its first date to its last; one that ends where it began is dropped.
    """
    moves = _active.get()
    after = start_date(kind, obj)
    if moves is None or before is None or after is None:
        return
    record_id = str(obj.pk)
    existing = next((m for m in moves if m.kind == kind and m.id == record_id), None)
    if existing is None:
        if before != after:
            name = obj.location.name if kind == 'visit' else obj.name
            moves.append(MovedRecord(kind, record_id, name or '', before, after))
        return
    existing.after = after
    if existing.before == after:
        moves.remove(existing)
