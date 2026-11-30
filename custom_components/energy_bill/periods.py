"""Billing periods that do not follow calendar months.

Operators read the meter on a fixed day of the month (e.g. the 16th)
and bill one, two, six or twelve months at a time. A period is the half-open
range ``[start, end)`` of local dates. Kept free of Home Assistant imports.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True, order=True)
class BillingPeriod:
    start: date
    end: date  # exclusive

    @property
    def days(self) -> int:
        return (self.end - self.start).days

    @property
    def key(self) -> str:
        return self.start.isoformat()

    def contains(self, day: date) -> bool:
        return self.start <= day < self.end

    def label(self) -> str:
        last = date.fromordinal(self.end.toordinal() - 1)
        return f"{self.start.strftime('%d.%m.%Y')}–{last.strftime('%d.%m.%Y')}"


def _month_index(year: int, month: int) -> int:
    return year * 12 + (month - 1)


def _from_index(index: int, billing_day: int) -> date:
    year, month0 = divmod(index, 12)
    month = month0 + 1
    day = min(billing_day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def period_containing(day: date, billing_day: int = 1, months: int = 1, anchor_month: int = 1) -> BillingPeriod:
    """Billing period that contains ``day``.

    ``billing_day`` is the day of the month a period starts on (clamped to the
    month's length). For periods longer than one month, ``anchor_month`` is a
    calendar month in which a period starts, which fixes the cycle.
    """
    if not 1 <= billing_day <= 31:
        raise ValueError("billing_day must be 1..31")
    if months < 1:
        raise ValueError("months must be >= 1")
    index = _month_index(day.year, day.month)
    if day < _from_index(index, billing_day):
        index -= 1
    index -= (index - (anchor_month - 1)) % months
    return BillingPeriod(_from_index(index, billing_day), _from_index(index + months, billing_day))


def periods_between(first: date, last: date, billing_day: int = 1, months: int = 1, anchor_month: int = 1) -> list[BillingPeriod]:
    """All periods overlapping the dates ``first``..``last`` (inclusive), oldest first."""
    out: list[BillingPeriod] = []
    period = period_containing(first, billing_day, months, anchor_month)
    while period.start <= last:
        out.append(period)
        period = period_containing(period.end, billing_day, months, anchor_month)
    return out


READING_TOLERANCE_DAYS = 15


def periods_with_readings(
    first: date,
    last: date,
    billing_day: int = 1,
    months: int = 1,
    anchor_month: int = 1,
    readings: list[date] | None = None,
    tolerance_days: int = READING_TOLERANCE_DAYS,
) -> list[BillingPeriod]:
    """Regular periods, with actual meter reading dates as boundaries.

    A reading date starts a new period. A regular boundary closer than
    ``tolerance_days`` to a reading is dropped, so a reading on the 14th
    replaces the planned 16th instead of leaving a two-day stub. Returns the
    periods overlapping ``first``..``last``, oldest first.
    """
    readings = sorted(set(readings or []))
    # Regular boundaries a little past both ends, so readings near them count.
    pad = timedelta(days=tolerance_days + 31 * months)
    regular = periods_between(first - pad, last + pad, billing_day, months, anchor_month)
    bounds = {p.start for p in regular} | {regular[-1].end}
    for reading in readings:
        bounds = {b for b in bounds if abs((b - reading).days) >= tolerance_days}
    bounds |= set(readings)
    ordered = sorted(bounds)
    out = []
    for start, end in zip(ordered, ordered[1:]):
        if end > first and start <= last:
            out.append(BillingPeriod(start, end))
    return out
