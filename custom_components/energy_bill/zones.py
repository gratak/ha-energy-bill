"""Price zones defined by the user: which zone applies at a given local time.

Each zone the user enters has a name, prices and three filters: months (the
season), the kind of day (working / free) and hour windows. When zones
overlap, the narrower one wins, so a catch-all "other hours" zone can sit
next to specific peaks without any ordering by hand.

No tariff data ships with the integration: hours and prices are the user's.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
import re
from typing import Any

DAYS_ALL = "all"
DAYS_WORK = "work"
DAYS_FREE = "free"
DAY_KINDS = (DAYS_ALL, DAYS_WORK, DAYS_FREE)

MONTHS_PL = (
    "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec",
    "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień",
)
MONTHS_ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
DAYS_PL = {DAYS_ALL: "wszystkie dni", DAYS_WORK: "dni robocze", DAYS_FREE: "dni wolne"}

SLOT_MINUTES = 15
DAY_MINUTES = 24 * 60


def easter_sunday(year: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month, day = divmod(h + l - 7 * m + 114, 31)
    return date(year, month, day + 1)


@lru_cache(maxsize=32)
def polish_holidays(year: int) -> frozenset[date]:
    """Statutory days off in Poland (Wigilia since 2025)."""
    easter = easter_sunday(year)
    days = {
        date(year, 1, 1),
        date(year, 1, 6),
        easter,
        easter + timedelta(days=1),
        date(year, 5, 1),
        date(year, 5, 3),
        easter + timedelta(days=49),  # Zielone Świątki
        easter + timedelta(days=60),  # Boże Ciało
        date(year, 8, 15),
        date(year, 11, 1),
        date(year, 11, 11),
        date(year, 12, 25),
        date(year, 12, 26),
    }
    if year >= 2025:
        days.add(date(year, 12, 24))
    return frozenset(days)


def is_free_day(day: date) -> bool:
    """Saturday, Sunday or a statutory holiday."""
    return day.weekday() >= 5 or day in polish_holidays(day.year)


_HM = r"(\d{1,2})(?:[:.](\d{2}))?"
_WINDOW_RE = re.compile(rf"^{_HM}\s*-\s*{_HM}$")


def parse_windows(spec: str | None) -> tuple[tuple[int, int], ...]:
    """Parse "7-13, 16:30-21" into minute ranges; empty means the whole day.

    A window may wrap past midnight ("22-6"); "24" is accepted as an end.
    """
    out: list[tuple[int, int]] = []
    for part in (spec or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        match = _WINDOW_RE.match(part)
        if not match:
            raise ValueError(part)
        h1, m1, h2, m2 = match.groups()
        start = int(h1) * 60 + int(m1 or 0)
        end = int(h2) * 60 + int(m2 or 0)
        if start >= DAY_MINUTES or end > DAY_MINUTES or start == end or int(m1 or 0) > 59 or int(m2 or 0) > 59:
            raise ValueError(part)
        out.append((start, end % DAY_MINUTES))
    return tuple(out)


def format_windows(windows: tuple[tuple[int, int], ...]) -> str:
    def fmt(minute: int) -> str:
        h, m = divmod(minute, 60)
        return f"{h}" if m == 0 else f"{h}:{m:02d}"

    return ", ".join(f"{fmt(a)}-{fmt(b) if b else 24}" for a, b in windows)


def format_months(months: frozenset[int] | None) -> str:
    """Compact month list in Roman numerals, ranges wrapping over the new year."""
    if not months or len(months) == 12:
        return "cały rok"
    runs: list[list[int]] = []
    for m in range(1, 13):
        if m in months:
            if runs and runs[-1][-1] == m - 1:
                runs[-1].append(m)
            else:
                runs.append([m])
    if len(runs) > 1 and runs[0][0] == 1 and runs[-1][-1] == 12:
        runs[0] = runs.pop() + runs[0]
    return ", ".join(
        MONTHS_ROMAN[r[0] - 1] if len(r) == 1 else f"{MONTHS_ROMAN[r[0] - 1]}–{MONTHS_ROMAN[r[-1] - 1]}" for r in runs
    )


@dataclass(frozen=True)
class Rule:
    key: str  # stable zone id
    zone: str  # zone name shown to the user
    months: frozenset[int] | None = None
    days: str = DAYS_ALL
    windows: tuple[tuple[int, int], ...] = ()

    def matches_minute(self, month: int, free_day: bool, minute: int) -> bool:
        if self.months is not None and month not in self.months:
            return False
        if self.days == DAYS_WORK and free_day:
            return False
        if self.days == DAYS_FREE and not free_day:
            return False
        if not self.windows:
            return True
        for start, end in self.windows:
            if start < end:
                if start <= minute < end:
                    return True
            elif minute >= start or minute < end:
                return True
        return False

    def matches(self, local: datetime, free_day: bool) -> bool:
        return self.matches_minute(local.month, free_day, local.hour * 60 + local.minute)

    @property
    def size(self) -> int:
        """How much of the year the rule covers (months × day kinds × minutes)."""
        months = len(self.months) if self.months else 12
        days = 2 if self.days == DAYS_ALL else 1
        minutes = DAY_MINUTES
        if self.windows:
            minutes = sum((end - start) % DAY_MINUTES or DAY_MINUTES for start, end in self.windows)
        return months * days * minutes


@dataclass(frozen=True)
class Schedule:
    rules: tuple[Rule, ...]  # narrowest first

    def rule_at(self, local: datetime) -> Rule:
        free = is_free_day(local.date())
        for rule in self.rules:
            if rule.matches(local, free):
                return rule
        return self.rules[-1]

    @property
    def keys(self) -> list[str]:
        return list(dict.fromkeys(r.key for r in self.rules))

    @property
    def zones(self) -> list[str]:
        return list(dict.fromkeys(r.zone for r in self.rules))

    def gaps(self, limit: int = 6) -> list[str]:
        """Human-readable times no zone covers, e.g. "I–III, dni wolne: 0-7"."""
        found: dict[tuple[bool, str], list[int]] = {}
        for month in range(1, 13):
            for free in (False, True):
                missing = [
                    minute
                    for minute in range(0, DAY_MINUTES, SLOT_MINUTES)
                    if not any(r.matches_minute(month, free, minute) for r in self.rules)
                ]
                if missing:
                    found.setdefault((free, _ranges(missing)), []).append(month)
        out = []
        for (free, hours), months in found.items():
            kind = DAYS_PL[DAYS_FREE if free else DAYS_WORK]
            out.append(f"{format_months(frozenset(months))}, {kind}: {hours}")
        return out[:limit]


def _ranges(minutes: list[int]) -> str:
    runs: list[list[int]] = []
    for m in minutes:
        if runs and runs[-1][1] == m:
            runs[-1][1] = m + SLOT_MINUTES
        else:
            runs.append([m, m + SLOT_MINUTES])
    return format_windows(tuple((a, b % DAY_MINUTES) for a, b in runs))


# --- zones as stored in the config entry -------------------------------------

ZONE_ID = "id"
ZONE_NAME = "name"
ZONE_ENERGY = "energy_price"
ZONE_DIST = "dist_price"
ZONE_MONTHS = "months"
ZONE_DAYS = "days"
ZONE_HOURS = "hours"


def rule_from_zone(zone: dict[str, Any]) -> Rule:
    months = {int(m) for m in zone.get(ZONE_MONTHS) or []}
    days = zone.get(ZONE_DAYS) or DAYS_ALL
    return Rule(
        key=str(zone[ZONE_ID]),
        zone=str(zone[ZONE_NAME]),
        months=frozenset(months) if months and len(months) < 12 else None,
        days=days if days in DAY_KINDS else DAYS_ALL,
        windows=parse_windows(zone.get(ZONE_HOURS)),
    )


def schedule_from_zones(zones: list[dict[str, Any]]) -> Schedule:
    """Build a schedule; the narrowest rule is tried first (stable for ties)."""
    if not zones:
        raise ValueError("no zones")
    rules = [rule_from_zone(z) for z in zones]
    return Schedule(tuple(sorted(rules, key=lambda r: r.size)))


def describe_zone(zone: dict[str, Any]) -> str:
    """One line for lists in the config UI."""
    rule = rule_from_zone(zone)
    hours = format_windows(rule.windows) if rule.windows else "cała doba"
    return f"{format_months(rule.months)} · {DAYS_PL[rule.days]} · {hours}"
