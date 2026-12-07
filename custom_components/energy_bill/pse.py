"""RCE (rynkowa cena energii) from PSE, cached per day.

PSE publishes RCE in 15-minute periods since October 2025 (hourly before).
Periods are laid out evenly between local midnights so DST days (92 or 100
quarter-hours) come out right without parsing ambiguous wall-clock times.

The official monthly price RCEm is the RCE averaged with the volumes that
prosumers fed into the grid as weights, and PSE publishes it only in a
statement around the 11th of the next month (not in the reports API). It is
estimated here with the national PV generation of the same 15-minute periods
(report his-wlk-cal, field pv) as the weight, squared: prosumer export is the
part of PV output not used at home, so it peaks at midday more sharply than
generation. Against the published RCEm for June-October 2026 the estimate is
within about 3 % (a plain average of RCE was up to 68 % too high).
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any

PSE_RCE_URL = "https://api.raporty.pse.pl/api/rce-pln"
PSE_SELECT = "dtime,period,rce_pln,business_date"
PSE_PV_URL = "https://api.raporty.pse.pl/api/his-wlk-cal"
PSE_PV_SELECT = "dtime,pv,business_date"
RCEM_PV_EXPONENT = 2
PAGE_SIZE = 2000
MAX_PAGES = 20

# start epoch, end epoch, PLN/MWh, national PV generation in MW (None if unknown)
Period = tuple[int, int, float, float | None]


def _dtime_sort_key(dtime: str) -> str:
    return dtime.replace(" 24:00:00", " 23:59:60")


def parse_rce(
    records: list[dict[str, Any]], tz: tzinfo, pv_records: list[dict[str, Any]] | None = None
) -> dict[str, list[Period]]:
    """Group PSE records by business day and turn them into periods.

    ``pv_records`` (report his-wlk-cal) add the national PV generation of the
    same periods, matched by business day and ``dtime``.
    """
    pv: dict[tuple[str, str], float] = {}
    for record in pv_records or []:
        if record.get("business_date") and record.get("dtime") and record.get("pv") is not None:
            pv[(record["business_date"], str(record["dtime"]))] = float(record["pv"])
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
            weight = pv.get((day_str, str(record.get("dtime", ""))))
            periods.append((int(p_start.timestamp()), int((p_start + step).timestamp()), float(record["rce_pln"]), weight))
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
            self.days[key] = [
                (int(p[0]), int(p[1]), float(p[2]), float(p[3]) if len(p) > 3 and p[3] is not None else None)
                for p in periods
            ]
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

    def has_pv(self, day: date) -> bool:
        periods = self.days.get(day.isoformat())
        return bool(periods) and all(p[3] is not None for p in periods)

    def mean(self, start: datetime, end: datetime) -> float | None:
        """Time-weighted mean RCE over [start, end) in PLN/kWh, if fully covered."""
        s, e = start.timestamp(), end.timestamp()
        idx = max(0, bisect_right(self._starts, s) - 1)
        covered = 0.0
        acc = 0.0
        while idx < len(self._periods):
            p_start, p_end, price = self._periods[idx][:3]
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
        """RCEm estimate for a month ("YYYY-MM") in PLN/kWh, from the days cached so far.

        RCE weighted by national PV generation squared (see the module
        docstring); a plain mean of daily means only when no day of the month
        has PV data.
        """
        days = [periods for key, periods in self.days.items() if key.startswith(month) and periods]
        if not days:
            return None
        weighted = [p for periods in days for p in periods if p[3] is not None]
        total = sum(max(p[3], 0.0) ** RCEM_PV_EXPONENT for p in weighted)
        if total > 0:
            return sum(p[2] * max(p[3], 0.0) ** RCEM_PV_EXPONENT for p in weighted) / total / 1000
        means = [sum(p[2] for p in periods) / len(periods) for periods in days]
        return sum(means) / len(means) / 1000

    def prune(self, keep_from: date) -> None:
        cutoff = keep_from.isoformat()
        for key in [k for k in self.days if k < cutoff]:
            del self.days[key]
        self._rebuild()


async def fetch_rce(session: Any, first: date, last: date) -> list[dict[str, Any]]:
    """Fetch raw RCE records for business days ``first``..``last``."""
    return await _fetch(session, PSE_RCE_URL, PSE_SELECT, first, last)


async def fetch_pv(session: Any, first: date, last: date) -> list[dict[str, Any]]:
    """Fetch national PV generation (his-wlk-cal) for business days ``first``..``last``."""
    return await _fetch(session, PSE_PV_URL, PSE_PV_SELECT, first, last)


async def _fetch(session: Any, base_url: str, select: str, first: date, last: date) -> list[dict[str, Any]]:
    import aiohttp

    params: dict[str, Any] | None = {
        "$select": select,
        "$filter": f"business_date ge '{first.isoformat()}' and business_date le '{last.isoformat()}'",
        "$first": PAGE_SIZE,
    }
    url: str | None = base_url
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
