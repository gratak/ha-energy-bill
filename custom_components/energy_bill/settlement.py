"""Bill simulation: prices hourly energy and settles it like the operator does.

Pure Python (no Home Assistant imports). Input is a list of hourly records
(energy taken from and sent to the grid), output is one ``PeriodBill`` per
billing period, with the prosumer's deposit (net-billing) or energy bank
(net-metering) carried from period to period.

Money is PLN; ``*_net`` values exclude VAT, everything else is gross.
"""

from __future__ import annotations

import calendar
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Any

from .forecast import build_model, percentile
from .periods import BillingPeriod
from .zones import Schedule

SCHEME_NET_BILLING = "net_billing"
SCHEME_NET_METERING = "net_metering"
SCHEME_NONE = "none"

RANGE_SAMPLES = 200
SALES_TOP = 3  # best export hours listed per period

SALE_RCE = "rce"
SALE_RCEM = "rcem"

# (hour start, hour end) -> RCE in PLN/kWh for that hour, or None if unknown.
RceFn = Callable[[datetime, datetime], float | None]
# "YYYY-MM" -> RCEm in PLN/kWh, or None if unknown.
RcemFn = Callable[[str], float | None]


@dataclass(frozen=True)
class Hour:
    start: datetime  # aware, start of the hour
    imp: float = 0.0  # kWh taken from the grid
    exp: float = 0.0  # kWh sent to the grid
    estimated: bool = False  # filled in by the forecast, not measured
    pv: float | None = None  # kWh produced by PV, when a production meter is set


@dataclass(frozen=True)
class Tariff:
    schedule: Schedule
    energy_price: dict[str, float]  # net PLN/kWh by energy zone
    dist_price: dict[str, float]  # net PLN/kWh by schedule key
    dist_common: float = 0.0  # quality + OZE + cogeneration, net PLN/kWh
    excise: float = 0.0  # PLN/kWh, only if not included in the energy price
    fixed_monthly: float = 0.0  # net PLN/month: trade, network fixed, subscription, capacity, ...
    vat: float = 0.23


@dataclass(frozen=True)
class Scheme:
    kind: str = SCHEME_NET_BILLING
    # Net-billing
    sale_mode: str = SALE_RCE
    deposit_multiplier: float = 1.23
    clamp_negative: bool = True
    refund_pct: float = 0.3
    deposit_covers_distribution: bool = False
    # Net-metering
    metering_ratio: float = 0.8
    # Both: deposit / bank entries can be used for 12 months
    validity_months: int = 12
    # Net import and export within each clock hour, as the operator does for
    # prosumers ("energia po zbilansowaniu"). Off by default in the engine;
    # the integration turns it on unless the user disables it.
    hourly_netting: bool = False


@dataclass
class Entry:
    """One deposit (PLN) or bank (kWh) entry."""

    created: str  # period key
    expires: str  # ISO date; usable for bills of periods starting before it
    amount: float
    left: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Carry:
    """What a period hands over to the next one."""

    entries: list[Entry] = field(default_factory=list)

    @property
    def balance(self) -> float:
        return sum(e.left for e in self.entries)

    def copy(self) -> Carry:
        return Carry([replace(e) for e in self.entries])


@dataclass
class PeriodBill:
    period: BillingPeriod
    complete: bool
    hours_with_data: int = 0
    first_data: str | None = None
    last_data: str | None = None
    imp_kwh: float = 0.0
    exp_kwh: float = 0.0
    imp_by_zone: dict[str, float] = field(default_factory=dict)
    imp_by_key: dict[str, float] = field(default_factory=dict)
    # Costs before settlement (gross)
    energy: float = 0.0
    distribution: float = 0.0
    fixed: float = 0.0
    # Net-billing
    export_value: float = 0.0
    exp_unpriced_kwh: float = 0.0
    deposit_used: float = 0.0
    deposit_expired: float = 0.0
    refund: float = 0.0
    # Net-metering
    offset_kwh: float = 0.0
    offset_value: float = 0.0
    bank_added_kwh: float = 0.0
    bank_expired_kwh: float = 0.0
    # Result
    carry_balance: float = 0.0  # deposit PLN or bank kWh after this period
    to_pay: float = 0.0
    # Forecast only: how much of it is estimated, and how
    estimated_imp_kwh: float = 0.0
    estimated_exp_kwh: float = 0.0
    estimated_hours: int = 0
    forecast_method: str | None = None
    profile_days: int = 0
    to_pay_low: float | None = None  # 80 % range of the forecast
    to_pay_high: float | None = None
    pv_forecast_kwh: float = 0.0  # PV forecast used for the rest of the period
    pv_forecast_hours: int = 0
    # Net-billing sales (measured hours): how well exports were timed
    sale_kwh: float = 0.0  # exported kWh with a known price
    sale_avg_price: float | None = None  # deposit value per kWh sold
    rce_avg_price: float | None = None  # mean price of all hours of the period, same multiplier
    sale_bonus: float = 0.0  # value above selling the same kWh at the mean price
    best_sales: list[dict[str, Any]] = field(default_factory=list)

    @property
    def gross_before_settlement(self) -> float:
        return self.energy + self.distribution + self.fixed

    @property
    def balance(self) -> float:
        """What the PV gave back minus what grid energy cost (economic view)."""
        if self.offset_value or self.bank_added_kwh:
            return self.offset_value - self.energy - self.distribution
        return self.export_value - self.energy

    def as_dict(self) -> dict[str, Any]:
        r = lambda v: round(v, 2)  # noqa: E731
        k = lambda v: round(v, 3)  # noqa: E731
        return {
            "period": self.period.key,
            "start": self.period.start.isoformat(),
            "end": self.period.end.isoformat(),
            "label": self.period.label(),
            "complete": self.complete,
            "hours_with_data": self.hours_with_data,
            "imp_kwh": k(self.imp_kwh),
            "exp_kwh": k(self.exp_kwh),
            "imp_by_zone": {z: k(v) for z, v in self.imp_by_zone.items()},
            "energy": r(self.energy),
            "distribution": r(self.distribution),
            "fixed": r(self.fixed),
            "export_value": r(self.export_value),
            "exp_unpriced_kwh": k(self.exp_unpriced_kwh),
            "deposit_used": r(self.deposit_used),
            "deposit_expired": r(self.deposit_expired),
            "refund": r(self.refund),
            "offset_kwh": k(self.offset_kwh),
            "offset_value": r(self.offset_value),
            "bank_added_kwh": k(self.bank_added_kwh),
            "bank_expired_kwh": k(self.bank_expired_kwh),
            "carry_balance": r(self.carry_balance),
            "balance": r(self.balance),
            "to_pay": r(self.to_pay),
            "estimated_imp_kwh": k(self.estimated_imp_kwh),
            "estimated_exp_kwh": k(self.estimated_exp_kwh),
            "estimated_hours": self.estimated_hours,
            "forecast_method": self.forecast_method,
            "profile_days": self.profile_days,
            "to_pay_low": None if self.to_pay_low is None else r(self.to_pay_low),
            "to_pay_high": None if self.to_pay_high is None else r(self.to_pay_high),
            "pv_forecast_kwh": k(self.pv_forecast_kwh),
            "pv_forecast_hours": self.pv_forecast_hours,
            "sale_kwh": k(self.sale_kwh),
            "sale_avg_price": None if self.sale_avg_price is None else round(self.sale_avg_price, 4),
            "rce_avg_price": None if self.rce_avg_price is None else round(self.rce_avg_price, 4),
            "sale_bonus": r(self.sale_bonus),
            "best_sales": self.best_sales,
        }


def add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    year, month0 = divmod(index, 12)
    return date(year, month0 + 1, min(day.day, calendar.monthrange(year, month0 + 1)[1]))


@dataclass
class _Usage:
    """Energy of a period grouped for pricing."""

    imp_by_key: dict[str, float] = field(default_factory=dict)
    imp_by_zone: dict[str, float] = field(default_factory=dict)
    zone_of_key: dict[str, str] = field(default_factory=dict)
    exp_kwh: float = 0.0
    export_value_raw: float = 0.0  # before deposit multiplier
    exp_unpriced_kwh: float = 0.0
    hours: int = 0
    first: datetime | None = None
    last: datetime | None = None
    est_imp: float = 0.0
    est_exp: float = 0.0
    est_hours: int = 0

    @property
    def imp_kwh(self) -> float:
        return sum(self.imp_by_key.values())

    def scaled(self, factor: float) -> _Usage:
        return _Usage(
            imp_by_key={k: v * factor for k, v in self.imp_by_key.items()},
            imp_by_zone={k: v * factor for k, v in self.imp_by_zone.items()},
            zone_of_key=dict(self.zone_of_key),
            exp_kwh=self.exp_kwh * factor,
            export_value_raw=self.export_value_raw * factor,
            exp_unpriced_kwh=self.exp_unpriced_kwh * factor,
            hours=self.hours,
            first=self.first,
            last=self.last,
            est_imp=self.est_imp * factor,
            est_exp=self.est_exp * factor,
            est_hours=self.est_hours,
        )


class Simulator:
    def __init__(
        self,
        tariff: Tariff,
        scheme: Scheme,
        tz: tzinfo,
        rce: RceFn | None = None,
        rcem: RcemFn | None = None,
        period_months: int = 1,
        pv_forecast: dict[datetime, float] | None = None,
        samples: int = RANGE_SAMPLES,
        billed_from: datetime | None = None,
    ) -> None:
        self.tariff = tariff
        # Start of the tariff/contract: a period it cuts short pays fixed
        # charges only for its share of the period, as on the invoice.
        self.billed_from = billed_from
        self.scheme = scheme
        self.tz = tz
        self.rce = rce or (lambda _s, _e: None)
        self.rcem = rcem or (lambda _m: None)
        self.period_months = period_months
        # kWh per hour, keyed by the UTC start of the hour
        self.pv_forecast = pv_forecast or {}
        self.samples = samples

    # -- pricing helpers -------------------------------------------------

    def _usage(self, hours: list[Hour], fallback_price: float | None = None) -> _Usage:
        """Group energy by zone and value exports.

        ``fallback_price`` prices estimated exports in hours whose RCE is not
        published yet.
        """
        usage = _Usage()
        for hour in hours:
            local = hour.start.astimezone(self.tz)
            if hour.estimated:
                usage.est_hours += 1
                usage.est_imp += hour.imp
                usage.est_exp += hour.exp
            elif hour.imp or hour.exp:
                usage.hours += 1
                usage.first = usage.first or hour.start
                usage.last = hour.start
            if hour.imp > 0:
                rule = self.tariff.schedule.rule_at(local)
                usage.imp_by_key[rule.key] = usage.imp_by_key.get(rule.key, 0.0) + hour.imp
                usage.imp_by_zone[rule.zone] = usage.imp_by_zone.get(rule.zone, 0.0) + hour.imp
                usage.zone_of_key[rule.key] = rule.zone
            if hour.exp > 0:
                usage.exp_kwh += hour.exp
                if self.scheme.kind == SCHEME_NET_BILLING:
                    price = self._sell_price(hour.start, local)
                    if price is None and hour.estimated:
                        price = fallback_price
                    if price is None:
                        usage.exp_unpriced_kwh += hour.exp
                    else:
                        usage.export_value_raw += hour.exp * price
        return usage

    def _sell_price(self, start: datetime, local: datetime) -> float | None:
        if self.scheme.sale_mode == SALE_RCEM:
            price = self.rcem(f"{local.year:04d}-{local.month:02d}")
        else:
            price = self.rce(start, start + timedelta(hours=1))
        if price is None:
            return None
        return max(0.0, price) if self.scheme.clamp_negative else price

    def _sales(self, bill: PeriodBill, hours: list[Hour]) -> None:
        """Average sale price vs the period's mean price, and the best hours.

        Uses measured hours only (already netted when hourly netting is on);
        prices include the deposit multiplier like the deposit itself.
        """
        if self.scheme.kind != SCHEME_NET_BILLING:
            return
        m = self.scheme.deposit_multiplier
        sold = value = 0.0
        prices: list[float] = []
        sales: list[tuple[float, datetime, float, float]] = []
        for hour in hours:
            if hour.estimated:
                continue
            price = self._sell_price(hour.start, hour.start.astimezone(self.tz))
            if price is None:
                continue
            prices.append(price * m)
            if hour.exp > 0:
                sold += hour.exp
                value += hour.exp * price * m
                sales.append((hour.exp * price * m, hour.start, hour.exp, price * m))
        if not prices:
            return
        bill.rce_avg_price = sum(prices) / len(prices)
        if sold <= 0:
            return
        bill.sale_kwh = sold
        bill.sale_avg_price = value / sold
        bill.sale_bonus = value - sold * bill.rce_avg_price
        bill.best_sales = [
            {"start": start.isoformat(), "kwh": round(kwh, 3), "price": round(price, 4), "value": round(v, 2)}
            for v, start, kwh, price in sorted(sales, key=lambda x: -x[0])[:SALES_TOP]
        ]

    def _costs(self, imp_by_key: dict[str, float], zone_of_key: dict[str, str]) -> tuple[float, float]:
        """(energy gross, variable distribution gross) for the given kWh per key."""
        t = self.tariff
        energy_net = 0.0
        dist_net = 0.0
        for key, kwh in imp_by_key.items():
            zone = zone_of_key.get(key, key)
            energy_net += kwh * (t.energy_price.get(zone, 0.0) + t.excise)
            dist_net += kwh * (t.dist_price.get(key, 0.0) + t.dist_common)
        return energy_net * (1 + t.vat), dist_net * (1 + t.vat)

    # -- settlement ------------------------------------------------------

    def settle(
        self,
        period: BillingPeriod,
        hours: list[Hour],
        carry: Carry,
        complete: bool,
        fixed_fraction: float = 1.0,
        usage: _Usage | None = None,
    ) -> tuple[PeriodBill, Carry]:
        """Bill one period; ``carry`` is not modified, a new one is returned."""
        usage = usage or self._usage(hours)
        carry = carry.copy()
        t, s = self.tariff, self.scheme
        bill = PeriodBill(period=period, complete=complete)
        bill.hours_with_data = usage.hours
        bill.first_data = usage.first.isoformat() if usage.first else None
        bill.last_data = usage.last.isoformat() if usage.last else None
        bill.imp_kwh = usage.imp_kwh
        bill.exp_kwh = usage.exp_kwh
        bill.imp_by_zone = dict(usage.imp_by_zone)
        bill.imp_by_key = dict(usage.imp_by_key)
        bill.fixed = t.fixed_monthly * self.period_months * fixed_fraction * (1 + t.vat)
        bill.energy, bill.distribution = self._costs(usage.imp_by_key, usage.zone_of_key)

        expires = add_months(period.start, s.validity_months).isoformat()
        # Entries are usable while the period starts before their expiry.
        carry.entries = [e for e in carry.entries if e.left > 1e-9]
        usable = [e for e in carry.entries if e.expires > period.start.isoformat()]

        if s.kind == SCHEME_NET_BILLING:
            bill.export_value = usage.export_value_raw * s.deposit_multiplier
            bill.exp_unpriced_kwh = usage.exp_unpriced_kwh
            if bill.export_value > 0:
                entry = Entry(period.key, expires, bill.export_value, bill.export_value)
                carry.entries.append(entry)
                usable.append(entry)
            payable = bill.energy + (bill.distribution if s.deposit_covers_distribution else 0.0)
            bill.deposit_used = _consume(usable, payable)
            bill.to_pay = bill.gross_before_settlement - bill.deposit_used
        elif s.kind == SCHEME_NET_METERING:
            bill.bank_added_kwh = usage.exp_kwh * s.metering_ratio
            if bill.bank_added_kwh > 0:
                entry = Entry(period.key, expires, bill.bank_added_kwh, bill.bank_added_kwh)
                carry.entries.append(entry)
                usable.append(entry)
            bill.offset_kwh = _consume(usable, usage.imp_kwh)
            # Offset kWh are free of energy and variable distribution charges,
            # spread across zones in proportion to what was taken.
            share = 1 - bill.offset_kwh / usage.imp_kwh if usage.imp_kwh else 1.0
            left_by_key = {k: v * share for k, v in usage.imp_by_key.items()}
            energy, dist = self._costs(left_by_key, usage.zone_of_key)
            bill.offset_value = bill.energy + bill.distribution - energy - dist
            bill.to_pay = energy + dist + bill.fixed
        else:
            bill.to_pay = bill.gross_before_settlement

        if complete:
            # Entries whose 12 months run out before the next period starts.
            for entry in carry.entries:
                if entry.left > 1e-9 and entry.expires <= period.end.isoformat():
                    if s.kind == SCHEME_NET_BILLING:
                        bill.deposit_expired += entry.left
                        bill.refund += min(entry.left, entry.amount * s.refund_pct)
                    else:
                        bill.bank_expired_kwh += entry.left
                    entry.left = 0.0
            carry.entries = [e for e in carry.entries if e.left > 1e-9]
        bill.carry_balance = carry.balance
        return bill, carry

    def _forecast(
        self,
        period: BillingPeriod,
        start: datetime,
        end: datetime,
        period_hours: list[Hour],
        all_hours: list[Hour],
        now: datetime,
        carry: Carry,
        fixed_fraction: float = 1.0,
    ) -> PeriodBill | None:
        """Bill for the whole current period: measured hours plus estimates.

        Every hour of the period without data (the rest of the period and any
        gap) is estimated by the usage model (see ``forecast.py``); the range
        comes from filling the same hours with real days drawn at random.
        Without enough history for a model, measured usage is scaled by the
        share of hours that have data, and there is no range.
        """
        model = build_model(all_hours, now, self.tz, price=lambda s: self._sell_price(s, s.astimezone(self.tz)))
        measured = {h.start for h in period_hours}
        all_slots = _hour_starts(start, end)
        measured_usage = self._usage(period_hours)

        if model is None:
            covered = len(measured)
            if covered < 24:
                return None
            factor = len(all_slots) / covered
            usage = measured_usage.scaled(factor)
            usage.est_imp = measured_usage.imp_kwh * (factor - 1)
            usage.est_exp = measured_usage.exp_kwh * (factor - 1)
            usage.est_hours = len(all_slots) - covered
            bill, _ = self.settle(period, [], carry, complete=False, fixed_fraction=fixed_fraction, usage=usage)
            bill.forecast_method = "linear"
            self._mark(bill, usage)
            return bill

        slots = [t for t in all_slots if t not in measured]
        ctx = self._slot_context(slots)
        pv_fc = {t: v for t, v in self.pv_forecast.items() if t in ctx} if model.has_pv else {}

        values = model.fill(slots, self.tz, pv_fc)
        usage = self._with_estimates(measured_usage, ctx, slots, values, model.export_price)
        bill, _ = self.settle(period, [], carry, complete=False, fixed_fraction=fixed_fraction, usage=usage)
        bill.forecast_method = "profile"
        bill.profile_days = model.profile_days
        bill.pv_forecast_kwh = sum(pv_fc.values())
        bill.pv_forecast_hours = len(pv_fc)
        self._mark(bill, usage)

        if slots and self.samples and model.can_sample():
            rng = random.Random(f"{period.key}/{len(measured)}")
            totals = []
            for _ in range(self.samples):
                drawn = model.fill(slots, self.tz, pv_fc, rng)
                sample = self._with_estimates(measured_usage, ctx, slots, drawn, model.export_price)
                totals.append(self.settle(period, [], carry, complete=False, fixed_fraction=fixed_fraction, usage=sample)[0].to_pay)
            bill.to_pay_low = min(percentile(totals, 0.1), bill.to_pay)
            bill.to_pay_high = max(percentile(totals, 0.9), bill.to_pay)
        return bill

    @staticmethod
    def _mark(bill: PeriodBill, usage: _Usage) -> None:
        bill.estimated_imp_kwh = usage.est_imp
        bill.estimated_exp_kwh = usage.est_exp
        bill.estimated_hours = usage.est_hours

    def _slot_context(self, slots: list[datetime]) -> dict[datetime, tuple[str, str, float | None]]:
        """(price key, zone, sell price or None) for each hour, computed once."""
        out = {}
        for t in slots:
            local = t.astimezone(self.tz)
            rule = self.tariff.schedule.rule_at(local)
            price = self._sell_price(t, local) if self.scheme.kind == SCHEME_NET_BILLING else None
            out[t] = (rule.key, rule.zone, price)
        return out

    def _with_estimates(
        self,
        measured: _Usage,
        ctx: dict[datetime, tuple[str, str, float | None]],
        slots: list[datetime],
        values: list[tuple[float, float]],
        fallback_price: float | None,
    ) -> _Usage:
        """Measured usage plus estimated hours (a new object)."""
        usage = measured.scaled(1.0)
        for t, (imp, exp) in zip(slots, values):
            key, zone, price = ctx[t]
            usage.est_hours += 1
            if imp > 0:
                usage.est_imp += imp
                usage.imp_by_key[key] = usage.imp_by_key.get(key, 0.0) + imp
                usage.imp_by_zone[zone] = usage.imp_by_zone.get(zone, 0.0) + imp
                usage.zone_of_key[key] = zone
            if exp > 0:
                usage.est_exp += exp
                usage.exp_kwh += exp
                if self.scheme.kind == SCHEME_NET_BILLING:
                    p = price if price is not None else fallback_price
                    if p is None:
                        usage.exp_unpriced_kwh += exp
                    else:
                        usage.export_value_raw += exp * p
        return usage

    def run(
        self,
        periods: list[BillingPeriod],
        hours: list[Hour],
        now: datetime,
        initial: Carry | None = None,
        history: list[Hour] | None = None,
    ) -> tuple[list[PeriodBill], PeriodBill | None]:
        """Bill every period in order. Returns (bills, forecast for the current period).

        The last period is treated as current if ``now`` falls inside it: its
        bill covers data so far (fixed charges prorated) and the forecast
        covers the whole period (see ``_forecast``). ``history`` is older data
        (e.g. before the tariff start date) used only to learn the forecast
        profile, never billed.
        """
        if self.scheme.hourly_netting and self.scheme.kind != SCHEME_NONE:
            hours = net_hours(hours)
            history = net_hours(history or [])
        carry = initial.copy() if initial else Carry()
        by_period: dict[str, list[Hour]] = {p.key: [] for p in periods}
        bounds = [
            (p.key, datetime.combine(p.start, datetime.min.time(), self.tz), datetime.combine(p.end, datetime.min.time(), self.tz))
            for p in periods
        ]
        for hour in hours:
            for key, start, end in bounds:
                if start <= hour.start < end:
                    by_period[key].append(hour)
                    break

        bills: list[PeriodBill] = []
        forecast: PeriodBill | None = None
        now_local = now.astimezone(self.tz)
        for period, (_key, start, end) in zip(periods, bounds):
            if start > now_local:
                break
            current = now_local < end
            period_hours = by_period[period.key]
            total = (end - start).total_seconds()
            billed = max(start, self.billed_from) if self.billed_from else start
            share = min(1.0, max(0.0, (end - billed).total_seconds() / total))
            if not current:
                bill, carry = self.settle(period, period_hours, carry, complete=True, fixed_fraction=share)
                self._sales(bill, period_hours)
                bills.append(bill)
                continue
            elapsed = (now_local - billed).total_seconds()
            fraction = min(share, max(0.0, elapsed / total))
            usage = self._usage(period_hours)
            bill, _ = self.settle(period, period_hours, carry, complete=False, fixed_fraction=fraction, usage=usage)
            self._sales(bill, period_hours)
            bills.append(bill)
            forecast = self._forecast(period, max(start, billed), end, period_hours, (history or []) + hours, now, carry, share)
        return bills, forecast


def net_hours(hours: list[Hour]) -> list[Hour]:
    """Hourly balancing: within each clock hour only the net flow counts."""
    out = []
    for h in hours:
        net = h.imp - h.exp
        out.append(replace(h, imp=max(net, 0.0), exp=max(-net, 0.0)))
    return out


def _hour_starts(start: datetime, end: datetime) -> list[datetime]:
    """UTC starts of every hour in [start, end) (DST-safe)."""
    t = start.astimezone(timezone.utc)
    stop = end.astimezone(timezone.utc)
    out = []
    while t < stop:
        out.append(t)
        t += timedelta(hours=1)
    return out


def _consume(entries: list[Entry], amount: float) -> float:
    """Take up to ``amount`` from entries, oldest first; return what was taken."""
    taken = 0.0
    for entry in sorted(entries, key=lambda e: e.created):
        if taken >= amount - 1e-12:
            break
        use = min(entry.left, amount - taken)
        entry.left -= use
        taken += use
    return taken
