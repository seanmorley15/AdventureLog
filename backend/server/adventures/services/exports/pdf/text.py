"""Turning a record's text, dates and money into PDF paragraphs."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from typing import List, Optional
from reportlab.platypus import Paragraph

from adventures.services.day_plan.dates import _tzinfo as zone_info, is_all_day, local_date

from .fonts import pdf_markup


# Letter frames are ~686pt; ItemBody leading is 13pt. Keep chunks well under that
# so a card cell (title + padding) can split across pages without LayoutError.
_MAX_PDF_PARAGRAPH_LINES = 35


_MAX_PDF_PARAGRAPH_CHARS = 2000


# Tour notes can be long; still cap so a single export cannot explode.
NOTE_PDF_MAX_LENGTH = 100_000


def plain_text(value: Optional[str], max_length: int = 2000) -> str:
    if not value:
        return ''
    text = str(value)
    text = re.sub(r'!\[.*?\]\(.*?\)', '', text)
    text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    text = re.sub(r'#{1,6}\s*', '', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^*]+)\*', r'\1', text)
    text = re.sub(r'`([^`]+)`', r'\1', text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    if max_length and len(text) > max_length:
        return text[: max_length - 3] + '...'
    return text


def _iter_text_chunks(text: str) -> List[str]:
    """Split plain text into page-friendly sections for PDF paragraphs."""
    chunks: List[str] = []
    for block in re.split(r'\n\s*\n', text):
        block = block.strip()
        if not block:
            continue
        current: List[str] = []
        current_chars = 0
        for line in block.split('\n'):
            extra = len(line) + (1 if current else 0)
            if current and (
                len(current) >= _MAX_PDF_PARAGRAPH_LINES
                or current_chars + extra > _MAX_PDF_PARAGRAPH_CHARS
            ):
                chunks.append('\n'.join(current))
                current = []
                current_chars = 0
            current.append(line)
            current_chars += extra
        if current:
            chunks.append('\n'.join(current))
    return chunks


def body_paragraphs(value: Optional[str], style, max_length: int = 2000) -> List:
    text = plain_text(value, max_length=max_length)
    if not text:
        return []
    return [Paragraph(pdf_markup(chunk), style) for chunk in _iter_text_chunks(text)]


def format_date(d: Optional[date]) -> str:
    if not d:
        return ''
    return d.strftime('%A, %B %d, %Y')


def clock_text(dt: datetime) -> str:
    return f'{dt.hour % 12 or 12}:{dt.minute:02d} {"AM" if dt.hour < 12 else "PM"}'


def booking_local(dt: datetime, tz_name: Optional[str] = None) -> Optional[datetime]:
    """
    A booking's stored datetime on its own clock in ``tz_name`` (UTC without a zone), or None when
    it is a date: UTC midnight with no zone, as the frontend's ``isAllDayEntry`` reads it.
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=dt_timezone.utc)
    if is_all_day(dt, tz_name):
        return None
    return dt.astimezone(zone_info(tz_name))


def format_datetime(dt: Optional[datetime], tz_name: Optional[str] = None) -> str:
    """"Jun 5, 2026" for a date, else "Jun 5, 2026 3:00 PM (Europe/Paris)" on the booking's own clock."""
    if not dt:
        return ''
    local = booking_local(dt, tz_name)
    if local is None:
        day = local_date(dt, tz_name)
        return f'{day:%b} {day.day}, {day.year}'
    suffix = f' ({tz_name})' if tz_name else ''
    return f'{local:%b} {local.day}, {local.year} {clock_text(local)}{suffix}'


def money_parts(value, currency=None):
    """(amount as a Decimal, currency code) of a price that may be a Money value or a plain number."""
    if value is None:
        return None, str(currency or 'USD')
    if hasattr(value, 'amount'):
        return Decimal(value.amount), str(getattr(value, 'currency', None) or currency or 'USD')
    return Decimal(str(value)), str(currency or 'USD')


def format_money(amount, currency: Optional[str] = None) -> str:
    """"1,234.50 EUR". Takes a Money value or a number with its currency."""
    try:
        number, code = money_parts(amount, currency)
    except Exception:
        return f'{amount} {currency or "USD"}'
    if number is None:
        return ''
    return f'{number:,.2f} {code}'


def format_distance(meters: Optional[float], imperial: bool = False) -> str:
    """
    "5.2 km" or "3.2 mi" (as the app's ``formatDistance``); a short one is in whole "400 m" or
    "300 ft". Empty without a distance.
    """
    if meters is None:
        return ''
    if imperial:
        return f'{round(meters / 0.3048)} ft' if meters < 160.9344 else f'{meters / 1609.344:,.1f} mi'
    return f'{round(meters)} m' if meters < 1000 else f'{meters / 1000:,.1f} km'


def format_elevation(meters: Optional[float], imperial: bool = False) -> str:
    """"340 m", or "1,115 ft" for people on imperial units; empty without a height."""
    if meters is None:
        return ''
    return f'{meters * 3.28084:,.0f} ft' if imperial else f'{meters:,.0f} m'


def format_duration(value: Optional[timedelta]) -> str:
    """"1h 05m", or "45m" under an hour; empty without a duration."""
    if value is None:
        return ''
    minutes = round(value.total_seconds() / 60)
    return f'{minutes // 60}h {minutes % 60:02d}m' if minutes >= 60 else f'{minutes}m'
