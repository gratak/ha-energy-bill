"""Tariff zones: which price applies at a given local time.

A schedule is an ordered list of rules; the first rule that matches the
month, the kind of day (working / free) and the time of day wins. Each rule
names two things:

* ``key``: the distribution price key. G13s has different distribution
  rates for summer/winter and working/free days, so keys can be finer than
  zones.
* ``zone``: the energy (seller) zone, e.g. ``przedpoludniowa``.

Custom schedules use a small line format, one rule per line::

    przedpoludniowa: dni=robocze godz=7-13
    popoludniowa: msc=4-9 dni=robocze godz=19-22
    popoludniowa: msc=10-3 dni=robocze godz=16-21
    pozostala: *

``msc`` takes month ranges (``10-3`` wraps over the new year) or lists,
``dni`` takes ``robocze``, ``wolne`` or ``wszystkie`` and ``godz`` takes hour
windows such as ``13-15,22-6``. A rule may set ``energia=<zone>`` when its
key and energy zone differ. The last rule should be a catch-all (``*``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache
import re

DAYS_ALL = "all"
DAYS_WORK = "work"
DAYS_FREE = "free"

_DAYS_ALIASES = {
    "wszystkie": DAYS_ALL,
    "all": DAYS_ALL,
    "robocze": DAYS_WORK,
    "work": DAYS_WORK,
    "workday": DAYS_WORK,
    "wolne": DAYS_FREE,
    "free": DAYS_FREE,
    "weekend": DAYS_FREE,
}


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
    return day.weekday() >= 5 or day in polish_holidays(day.year)


@dataclass(frozen=True)
class Rule:
    key: str
    zone: str
    months: frozenset[int] | None = None
    days: str = DAYS_ALL
    windows: tuple[tuple[int, int], ...] = ()  # minutes from midnight, end exclusive

    def matches(self, local: datetime, free_day: bool) -> bool:
        if self.months is not None and local.month not in self.months:
            return False
        if self.days == DAYS_WORK and free_day:
            return False
        if self.days == DAYS_FREE and not free_day:
            return False
        if not self.windows:
            return True
        minute = local.hour * 60 + local.minute
        for start, end in self.windows:
            if start <= end:
                if start <= minute < end:
                    return True
            elif minute >= start or minute < end:
                return True
        return False


@dataclass(frozen=True)
class Schedule:
    rules: tuple[Rule, ...]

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


_HM = r"(\d{1,2})(?::(\d{2}))?"
_WINDOW_RE = re.compile(rf"^{_HM}-{_HM}$")


def parse_windows(spec: str) -> tuple[tuple[int, int], ...]:
    out = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        match = _WINDOW_RE.match(part)
        if not match:
            raise ValueError(f"Nieprawidłowe godziny: {part!r}")
        h1, m1, h2, m2 = match.groups()
        start = int(h1) * 60 + int(m1 or 0)
        end = int(h2) * 60 + int(m2 or 0)
        if start > 24 * 60 or end > 24 * 60:
            raise ValueError(f"Nieprawidłowe godziny: {part!r}")
        out.append((start, end % (24 * 60) if end == 24 * 60 else end))
    return tuple(out)


def parse_months(spec: str) -> frozenset[int]:
    months: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
            m = a
            while True:
                months.add(m)
                if m == b:
                    break
                m = m % 12 + 1
        elif part:
            months.add(int(part))
    if not months or any(not 1 <= m <= 12 for m in months):
        raise ValueError(f"Nieprawidłowe miesiące: {spec!r}")
    return frozenset(months)


_KEY_RE = re.compile(r"^[a-z0-9_]+$")


def parse_schedule(text: str) -> Schedule:
    """Parse the line format described in the module docstring."""
    rules: list[Rule] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise ValueError(f"Brak dwukropka: {line!r}")
        key, rest = (s.strip() for s in line.split(":", 1))
        if not _KEY_RE.match(key):
            raise ValueError(f"Nazwa strefy może mieć tylko małe litery, cyfry i _: {key!r}")
        zone, months, days, windows = key, None, DAYS_ALL, ()
        for token in rest.split():
            if token == "*":
                continue
            name, _, value = token.partition("=")
            if name in ("msc", "months"):
                months = parse_months(value)
            elif name in ("dni", "days"):
                if value not in _DAYS_ALIASES:
                    raise ValueError(f"Nieznany rodzaj dni: {value!r}")
                days = _DAYS_ALIASES[value]
            elif name in ("godz", "hours"):
                windows = parse_windows(value)
            elif name in ("energia", "zone"):
                if not _KEY_RE.match(value):
                    raise ValueError(f"Nieprawidłowa strefa energii: {value!r}")
                zone = value
            else:
                raise ValueError(f"Nieznany element: {token!r}")
        rules.append(Rule(key=key, zone=zone, months=months, days=days, windows=windows))
    if not rules:
        raise ValueError("Pusty harmonogram stref")
    last = rules[-1]
    if last.months is not None or last.days != DAYS_ALL or last.windows:
        raise ValueError("Ostatnia reguła musi obejmować cały czas (np. 'pozostala: *')")
    return Schedule(tuple(rules))


def format_schedule(schedule: Schedule) -> str:
    def fmt_min(m: int) -> str:
        h, mm = divmod(m, 60)
        return f"{h}" if mm == 0 else f"{h}:{mm:02d}"

    def fmt_months(months: frozenset[int]) -> str:
        return ",".join(str(m) for m in sorted(months))

    days_out = {DAYS_WORK: "robocze", DAYS_FREE: "wolne"}
    lines = []
    for rule in schedule.rules:
        parts = []
        if rule.months is not None:
            parts.append(f"msc={fmt_months(rule.months)}")
        if rule.days in days_out:
            parts.append(f"dni={days_out[rule.days]}")
        if rule.windows:
            parts.append("godz=" + ",".join(f"{fmt_min(a)}-{fmt_min(b) if b else 24}" for a, b in rule.windows))
        if rule.zone != rule.key:
            parts.append(f"energia={rule.zone}")
        lines.append(f"{rule.key}: {' '.join(parts) or '*'}")
    return "\n".join(lines)


# --- Presets ----------------------------------------------------------------

SUMMER = "4-9"
WINTER = "10-3"


def _gross_to_net(value: float, digits: int = 4) -> float:
    """Net rate from a gross one; per-kWh rates have 4 decimals, monthly fees 2."""
    return round(value / 1.23, digits)


@dataclass(frozen=True)
class Preset:
    """Distribution tariff of one operator and group.

    Rates are net (PLN), as on the operator's tariff; the seller's energy
    prices are not part of a preset because they depend on the contract.
    """

    id: str
    operator: str
    group: str
    schedule_text: str
    dist_rates: dict[str, float]  # net PLN/kWh by schedule key
    quality: float = 0.0
    oze: float = 0.0
    cogeneration: float = 0.0
    network_fixed: dict[int, float] = field(default_factory=dict)  # by phases, net PLN/month
    subscription: dict[int, float] = field(default_factory=dict)  # by billing cycle months
    capacity: tuple[float, ...] = ()  # by annual consumption tier, net PLN/month
    source: str = ""
    verified: bool = False

    @property
    def schedule(self) -> Schedule:
        return parse_schedule(self.schedule_text)


# TAURON Dystrybucja, taryfa na 2026 r. (stosowana od 1.02.2026). Stawki
# przepisane z "Informacja o stawkach brutto usług dystrybucji ... na rok
# 2026" i przeliczone na netto (/1,23); zgadzają się ze stawkami netto
# z taryfy do 0,0001 zł.
_TAURON_SOURCE = (
    "https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/"
    "stawki-brutto-w-grupach-g-na-rok-2026.ashx"
)
_TAURON_COMMON = {
    "quality": _gross_to_net(0.0408),
    "oze": _gross_to_net(0.0090),
    "cogeneration": _gross_to_net(0.0037),
    "network_fixed": {1: _gross_to_net(9.08, 2), 3: _gross_to_net(13.36, 2)},
    "subscription": {
        1: _gross_to_net(5.61, 2),
        2: _gross_to_net(2.80, 2),
        6: _gross_to_net(0.93, 2),
        12: _gross_to_net(0.47, 2),
    },
    "capacity": tuple(_gross_to_net(v, 2) for v in (5.28, 12.68, 21.13, 29.58)),
    "source": _TAURON_SOURCE,
}

CAPACITY_TIERS = ("<500", "500-1200", "1200-2800", ">2800")  # kWh / rok

PRESETS: dict[str, Preset] = {
    p.id: p
    for p in (
        Preset(
            id="tauron_g11",
            operator="TAURON Dystrybucja",
            group="G11",
            schedule_text="calodobowa: *",
            dist_rates={"calodobowa": _gross_to_net(0.3031)},
            **_TAURON_COMMON,
        ),
        Preset(
            id="tauron_g12",
            operator="TAURON Dystrybucja",
            group="G12",
            schedule_text="nocna: godz=13-15,22-6\ndzienna: *",
            dist_rates={"dzienna": _gross_to_net(0.3494), "nocna": _gross_to_net(0.0686)},
            **_TAURON_COMMON,
        ),
        Preset(
            id="tauron_g12w",
            operator="TAURON Dystrybucja",
            group="G12w",
            schedule_text="nocna: dni=wolne\nnocna: godz=13-15,22-6\ndzienna: *",
            dist_rates={"dzienna": _gross_to_net(0.4057), "nocna": _gross_to_net(0.0630)},
            **_TAURON_COMMON,
        ),
        Preset(
            id="tauron_g13",
            operator="TAURON Dystrybucja",
            group="G13",
            schedule_text=(
                "przedpoludniowa: dni=robocze godz=7-13\n"
                f"popoludniowa: msc={SUMMER} dni=robocze godz=19-22\n"
                f"popoludniowa: msc={WINTER} dni=robocze godz=16-21\n"
                "pozostala: *"
            ),
            dist_rates={
                "przedpoludniowa": _gross_to_net(0.2710),
                "popoludniowa": _gross_to_net(0.4795),
                "pozostala": _gross_to_net(0.0482),
            },
            **_TAURON_COMMON,
        ),
        Preset(
            id="tauron_g13s",
            operator="TAURON Dystrybucja",
            group="G13s",
            # Godziny stref wg zapowiedzi taryfy (GLOBEnergia, 06.2025):
            # dzienna pozaszczytowa lato 9-17 / zima 10-15, dzienna szczytowa
            # lato 7-9 i 17-21 / zima 7-10 i 15-21, nocna 21-7. Stawki
            # dystrybucji różnią się porą roku i rodzajem dnia.
            schedule_text=(
                "nocna: godz=21-7\n"
                f"pozaszczytowa_lato_robocze: msc={SUMMER} dni=robocze godz=9-17 energia=pozaszczytowa\n"
                f"pozaszczytowa_lato_wolne: msc={SUMMER} dni=wolne godz=9-17 energia=pozaszczytowa\n"
                f"pozaszczytowa_zima_robocze: msc={WINTER} dni=robocze godz=10-15 energia=pozaszczytowa\n"
                f"pozaszczytowa_zima_wolne: msc={WINTER} dni=wolne godz=10-15 energia=pozaszczytowa\n"
                f"szczytowa_lato_robocze: msc={SUMMER} dni=robocze energia=szczytowa\n"
                f"szczytowa_lato_wolne: msc={SUMMER} dni=wolne energia=szczytowa\n"
                f"szczytowa_zima_robocze: msc={WINTER} dni=robocze energia=szczytowa\n"
                "szczytowa_zima_wolne: energia=szczytowa"
            ),
            dist_rates={
                "nocna": _gross_to_net(0.1346),
                "pozaszczytowa_lato_robocze": _gross_to_net(0.1230),
                "pozaszczytowa_lato_wolne": _gross_to_net(0.0492),
                "pozaszczytowa_zima_robocze": _gross_to_net(0.2459),
                "pozaszczytowa_zima_wolne": _gross_to_net(0.1476),
                "szczytowa_lato_robocze": _gross_to_net(0.3496),
                "szczytowa_lato_wolne": _gross_to_net(0.1446),
                "szczytowa_zima_robocze": _gross_to_net(0.4098),
                "szczytowa_zima_wolne": _gross_to_net(0.2411),
            },
            **_TAURON_COMMON,
        ),
    )
}

CUSTOM_PRESET = "custom"
