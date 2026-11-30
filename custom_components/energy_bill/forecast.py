"""Usage profile for the bill forecast (no Home Assistant imports).

The forecast fills every hour of the current period that has no data (the
rest of the period, and gaps such as days before the tariff start date)
with the typical value for that hour: the mean of the same hour of the day
over the last ``LOOKBACK_DAYS`` days, separately for working days and days
off. Estimated hours are then priced like real ones, so the calendar (zones,
weekends, holidays, seasons) is applied hour by hour.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo

from .zones import is_free_day

LOOKBACK_DAYS = 14
MIN_PROFILE_HOURS = 24


@dataclass
class _Slot:
    imp: float = 0.0
    exp: float = 0.0
    n: int = 0

    def add(self, imp: float, exp: float) -> None:
        self.imp += imp
        self.exp += exp
        self.n += 1


@dataclass
class Profile:
    """Mean kWh per hour of the day, for working days and days off."""

    slots: dict[tuple[bool, int], _Slot] = field(default_factory=dict)
    hours: int = 0  # hours of data behind the profile
    days: int = 0  # the same, in whole days
    export_price: float | None = None  # export-weighted mean PLN/kWh in the lookback

    def at(self, local: datetime) -> tuple[float, float]:
        """(import, export) kWh expected in the hour starting at ``local``."""
        free = is_free_day(local.date())
        for key in ((free, local.hour), (not free, local.hour)):
            slot = self.slots.get(key)
            if slot and slot.n:
                return slot.imp / slot.n, slot.exp / slot.n
        # No data for this hour of the day at all: use the overall mean.
        total = [s for s in self.slots.values() if s.n]
        n = sum(s.n for s in total)
        return (sum(s.imp for s in total) / n, sum(s.exp for s in total) / n) if n else (0.0, 0.0)


def build_profile(
    hours: list,  # list[settlement.Hour]
    now: datetime,
    tz: tzinfo,
    price: Callable[[datetime], float | None] | None = None,
    lookback_days: int = LOOKBACK_DAYS,
) -> Profile | None:
    """Profile from hours in the ``lookback_days`` before ``now``; None if too little data.

    The hour in progress is left out (it is still filling up). ``price``
    gives the sell price of an hour, for the mean export price.
    """
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=lookback_days)
    profile = Profile()
    exp_kwh = 0.0
    exp_value = 0.0
    for hour in hours:
        if not start <= hour.start < end or getattr(hour, "estimated", False):
            continue
        local = hour.start.astimezone(tz)
        profile.slots.setdefault((is_free_day(local.date()), local.hour), _Slot()).add(hour.imp, hour.exp)
        profile.hours += 1
        if price is not None and hour.exp > 0:
            p = price(hour.start)
            if p is not None:
                exp_kwh += hour.exp
                exp_value += hour.exp * p
    if profile.hours < MIN_PROFILE_HOURS:
        return None
    profile.days = round(profile.hours / 24)
    if exp_kwh > 0:
        profile.export_price = exp_value / exp_kwh
    return profile
