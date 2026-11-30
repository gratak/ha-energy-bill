"""Usage model for the bill forecast (no Home Assistant imports).

The forecast fills every hour of the current period that has no data (the
rest of the period, and gaps such as days before the tariff start date).

* Point forecast: each missing hour gets the mean of the same hour of the
  day over the last ``LOOKBACK_DAYS`` days, separately for working days and
  days off.
* Range: the missing days are filled many times with real days drawn at
  random from the same window (same kind of day), so the spread of real
  days, not a formula, sets the range.
* PV forecast (optional): where a production forecast exists, exports are
  the forecast times the share of production that went to the grid lately,
  and imports move with the difference between forecast and typical
  production, by a slope learned from the same days.

Estimated hours are priced like measured ones, so the calendar (zones,
weekends, holidays, seasons) applies hour by hour.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
import random

from .zones import is_free_day

LOOKBACK_DAYS = 14
MIN_PROFILE_HOURS = 24
FULL_DAY_HOURS = 22  # a day with at least this many measured hours can be drawn for the range
MIN_PV_KWH = 1.0  # less production than this in the window: no PV model
MIN_BETA_DAYS = 4


@dataclass
class _Slot:
    imp: float = 0.0
    exp: float = 0.0
    pv: float = 0.0
    n: int = 0
    n_pv: int = 0


@dataclass
class Day:
    """Measured hours of one local day in the lookback window."""

    free: bool
    imp: dict[int, float] = field(default_factory=dict)  # by local hour
    exp: dict[int, float] = field(default_factory=dict)
    pv: dict[int, float] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        return len(self.imp) >= FULL_DAY_HOURS


@dataclass
class Model:
    slots: dict[tuple[bool, int], _Slot] = field(default_factory=dict)
    days: dict[date, Day] = field(default_factory=dict)
    hours: int = 0
    export_price: float | None = None  # export-weighted mean sell price in the window
    # PV
    pv_hour_mean: dict[int, float] = field(default_factory=dict)
    export_share: float | None = None  # exported kWh per produced kWh
    import_slope: float = 0.0  # import kWh per extra produced kWh (<= 0)

    @property
    def profile_days(self) -> int:
        return round(self.hours / 24)

    @property
    def has_pv(self) -> bool:
        return self.export_share is not None

    def mean_at(self, local: datetime) -> tuple[float, float, float]:
        """(import, export, pv) expected in the hour starting at ``local``."""
        free = is_free_day(local.date())
        pv = self.pv_hour_mean.get(local.hour, 0.0)
        for key in ((free, local.hour), (not free, local.hour)):
            slot = self.slots.get(key)
            if slot and slot.n:
                return slot.imp / slot.n, slot.exp / slot.n, pv
        total = [s for s in self.slots.values() if s.n]
        n = sum(s.n for s in total)
        if not n:
            return 0.0, 0.0, pv
        return sum(s.imp for s in total) / n, sum(s.exp for s in total) / n, pv

    def can_sample(self) -> bool:
        return any(d.complete for d in self.days.values())

    def _pick(self, rng: random.Random, free: bool) -> Day:
        same = [d for _, d in sorted(self.days.items()) if d.complete and d.free == free]
        pool = same or [d for _, d in sorted(self.days.items()) if d.complete]
        return rng.choice(pool)

    def fill(
        self,
        slots: list[datetime],
        tz: tzinfo,
        pv_forecast: dict[datetime, float] | None = None,
        rng: random.Random | None = None,
    ) -> list[tuple[float, float]]:
        """(import, export) for each hour start in ``slots``.

        Without ``rng`` every hour gets the mean profile; with it, every
        local day is filled from one real day of the window drawn at random.
        """
        out: list[tuple[float, float]] = [(0.0, 0.0)] * len(slots)
        by_day: dict[date, list[int]] = defaultdict(list)
        locals_ = [t.astimezone(tz) for t in slots]
        for i, local in enumerate(locals_):
            by_day[local.date()].append(i)

        for day, idxs in by_day.items():
            drawn = self._pick(rng, is_free_day(day)) if rng is not None else None
            imps, exps, pvs = [], [], []
            for i in idxs:
                local = locals_[i]
                m_imp, m_exp, m_pv = self.mean_at(local)
                if drawn is not None:
                    h = local.hour
                    imps.append(drawn.imp.get(h, m_imp))
                    exps.append(drawn.exp.get(h, m_exp))
                    pvs.append(drawn.pv.get(h, m_pv))
                else:
                    imps.append(m_imp)
                    exps.append(m_exp)
                    pvs.append(m_pv)

            if pv_forecast and self.has_pv:
                fc_sum = 0.0
                base_sum = 0.0
                for j, i in enumerate(idxs):
                    fc = pv_forecast.get(slots[i])
                    if fc is None:
                        continue
                    exps[j] = self.export_share * fc
                    fc_sum += fc
                    base_sum += pvs[j]
                total_imp = sum(imps)
                if total_imp > 0 and fc_sum + base_sum > 0:
                    factor = max(0.0, 1 + self.import_slope * (fc_sum - base_sum) / total_imp)
                    imps = [v * factor for v in imps]

            for j, i in enumerate(idxs):
                out[i] = (max(0.0, imps[j]), max(0.0, exps[j]))
        return out


def build_model(
    hours: list,  # list[settlement.Hour]
    now: datetime,
    tz: tzinfo,
    price: Callable[[datetime], float | None] | None = None,
    lookback_days: int = LOOKBACK_DAYS,
) -> Model | None:
    """Model from the ``lookback_days`` before ``now``; None if too little data.

    The hour in progress is left out (it is still filling up). ``price``
    gives the sell price of an hour, for the mean export price.
    """
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = end - timedelta(days=lookback_days)
    model = Model()
    exp_kwh = exp_value = 0.0
    pv_total = pv_exp = 0.0
    pv_by_hour: dict[int, list[float]] = defaultdict(list)
    for hour in hours:
        if not start <= hour.start < end or getattr(hour, "estimated", False):
            continue
        local = hour.start.astimezone(tz)
        free = is_free_day(local.date())
        slot = model.slots.setdefault((free, local.hour), _Slot())
        slot.imp += hour.imp
        slot.exp += hour.exp
        slot.n += 1
        model.hours += 1
        day = model.days.setdefault(local.date(), Day(free=free))
        day.imp[local.hour] = hour.imp
        day.exp[local.hour] = hour.exp
        pv = getattr(hour, "pv", None)
        if pv is not None:
            day.pv[local.hour] = pv
            pv_by_hour[local.hour].append(pv)
            pv_total += pv
            pv_exp += hour.exp
        if price is not None and hour.exp > 0:
            p = price(hour.start)
            if p is not None:
                exp_kwh += hour.exp
                exp_value += hour.exp * p
    if model.hours < MIN_PROFILE_HOURS:
        return None
    if exp_kwh > 0:
        model.export_price = exp_value / exp_kwh
    if pv_total >= MIN_PV_KWH:
        model.pv_hour_mean = {h: sum(v) / len(v) for h, v in pv_by_hour.items()}
        model.export_share = min(1.5, max(0.0, pv_exp / pv_total))
        model.import_slope = _import_slope(model.days)
    return model


def _import_slope(days: dict[date, Day]) -> float:
    """Daily import change per extra kWh of production (pooled by kind of day).

    Clamped to [-1, 0]: more sun never raises the bill, and one kWh of
    production saves at most one kWh from the grid.
    """
    groups: dict[bool, list[tuple[float, float]]] = defaultdict(list)
    for day in days.values():
        if day.complete and len(day.pv) >= FULL_DAY_HOURS:
            groups[day.free].append((sum(day.pv.values()), sum(day.imp.values())))
    cov = var = 0.0
    n = 0
    for points in groups.values():
        if len(points) < 2:
            continue
        mp = sum(p for p, _ in points) / len(points)
        mi = sum(i for _, i in points) / len(points)
        cov += sum((p - mp) * (i - mi) for p, i in points)
        var += sum((p - mp) ** 2 for p, _ in points)
        n += len(points)
    if n < MIN_BETA_DAYS or var < 0.25:
        return 0.0
    return min(0.0, max(-1.0, cov / var))


def percentile(values: list[float], q: float) -> float:
    """Linear-interpolated percentile, q in 0..1."""
    ordered = sorted(values)
    if not ordered:
        raise ValueError("no values")
    pos = (len(ordered) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)
