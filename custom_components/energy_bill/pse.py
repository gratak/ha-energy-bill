"""RCE (rynkowa cena energii) from PSE, cached per day.

PSE publishes RCE in 15-minute periods since October 2025 (hourly before).
Periods are laid out evenly between local midnights so DST days (92 or 100
quarter-hours) come out right without parsing ambiguous wall-clock times.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

PSE_RCE_URL = "https://api.raporty.pse.pl/api/rce-pln"
PSE_SELECT = "dtime,period,rce_pln,business_date"
PAGE_SIZE = 2000
MAX_PAGES = 20

Period = tuple[int, int, float]  # start epoch, end epoch, PLN/MWh


def _dtime_sort_key(dtime: str) -> str:
    return dtime.replace(" 24:00:00", " 23:59:60")


def parse_rce(records: list[dict[str, Any]], tz: tzinfo) -> dict[str, list[Period]]:
    """Group PSE records by business day and turn them into periods."""
    by_day: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        if record.get("business_date") and record.get("rce_pln") is not None:
            by_day[record["business_date"]].append(record)

    out: dict[str, list[Period]] = {}
    for day_str, day_records in by_day.items():
        day = date.fromisoformat(day_str)
        day_records.sort(key=lambda r: _dtime_sort_key(str(r.get("dtime", ""))))
        start = datetime.combine(day, time(0), tz).astimezone(timezone.utc)
        end = datetime.combine(day + timedelta(days=1), time(0), tz).astimezone(timezone.utc)
        step = (end - start) / len(day_records)
        periods = []
        for i, record in enumerate(day_records):
            p_start = start + step * i
            periods.append((int(p_start.timestamp()), int((p_start + step).timestamp()), float(record["rce_pln"])))
        out[day_str] = periods
    return out


def expected_periods(day: date, tz: tzinfo, minutes: int) -> int:
    start = datetime.combine(day, time(0), tz)
    end = datetime.combine(day + timedelta(days=1), time(0), tz)
    return int((end - start).total_seconds() // (minutes * 60))


class RceTable:
    """Time lookup over cached days of RCE."""

    def __init__(self, days: dict[str, list[list[float]] | list[Period]] | None = None) -> None:
        self.days: dict[str, list[Period]] = {}
        for key, periods in (days or {}).items():
            self.days[key] = [(int(p[0]), int(p[1]), float(p[2])) for p in periods]
        self._rebuild()

    def _rebuild(self) -> None:
        self._periods = sorted(p for periods in self.days.values() for p in periods)
        self._starts = [p[0] for p in self._periods]

    def merge(self, days: dict[str, list[Period]]) -> None:
        self.days.update(days)
        self._rebuild()

    def as_dict(self) -> dict[str, list[list[float]]]:
        return {k: [list(p) for p in v] for k, v in self.days.items()}

    def has_day(self, day: date) -> bool:
        return day.isoformat() in self.days

    def mean(self, start: datetime, end: datetime) -> float | None:
        """Time-weighted mean RCE over [start, end) in PLN/kWh, if fully covered."""
        s, e = start.timestamp(), end.timestamp()
        idx = max(0, bisect_right(self._starts, s) - 1)
        covered = 0.0
        acc = 0.0
        while idx < len(self._periods):
            p_start, p_end, price = self._periods[idx]
            if p_start >= e:
                break
            overlap = min(p_end, e) - max(p_start, s)
            if overlap > 0:
                covered += overlap
                acc += overlap * price
            idx += 1
        if covered < (e - s) - 1:
            return None
        return acc / covered / 1000

    def month_mean(self, month: str, tz: tzinfo) -> float | None:
        """Mean of daily means for a month ("YYYY-MM") in PLN/kWh (RCEm estimate)."""
        means = []
        for key, periods in self.days.items():
            if key.startswith(month) and periods:
                means.append(sum(p[2] for p in periods) / len(periods))
        if not means:
            return None
        return sum(means) / len(means) / 1000

    def prune(self, keep_from: date) -> None:
        cutoff = keep_from.isoformat()
        for key in [k for k in self.days if k < cutoff]:
            del self.days[key]
        self._rebuild()


async def fetch_rce(session: Any, first: date, last: date) -> list[dict[str, Any]]:
    """Fetch raw RCE records for business days ``first``..``last``."""
    import aiohttp

    params: dict[str, Any] | None = {
        "$select": PSE_SELECT,
        "$filter": f"business_date ge '{first.isoformat()}' and business_date le '{last.isoformat()}'",
        "$first": PAGE_SIZE,
    }
    url: str | None = PSE_RCE_URL
    records: list[dict[str, Any]] = []
    for _ in range(MAX_PAGES):
        if url is None:
            break
        async with session.get(
            url,
            params=params,
            headers={"Accept": "application/json"},
            timeout=aiohttp.ClientTimeout(total=60),
        ) as resp:
            resp.raise_for_status()
            payload = await resp.json()
        records.extend(payload.get("value", []))
        url = payload.get("nextLink")
        params = None
    return records
