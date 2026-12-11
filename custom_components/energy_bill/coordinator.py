"""Reads meter statistics and RCE, runs the bill simulation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone, tzinfo
import logging
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BILLING_DAY,
    CONF_COMPARE_EXPORT,
    CONF_COMPARE_IMPORT,
    CONF_EXPORT_ENTITY,
    CONF_IMPORT_ENTITY,
    CONF_INITIAL_BALANCE,
    CONF_PV_ENTITY,
    CONF_PV_FORECAST,
    CONF_RCE_ENTITY,
    CONF_START_DATE,
    DOMAIN,
    HISTORY_MONTHS,
    STORAGE_VERSION,
    UPDATE_MINUTES,
)
from .model import build_scheme, build_tariff, period_months, rcem_values
from .forecast import LOOKBACK_DAYS
from .periods import BillingPeriod, period_containing, periods_with_readings
from .pv import async_pv_forecast
from .pse import RceTable, expected_periods, fetch_pv, fetch_rce, parse_rce
from .settlement import (
    SALE_RCEM,
    SCHEME_NET_BILLING,
    SCHEME_NONE,
    Carry,
    Entry,
    Hour,
    PeriodBill,
    Simulator,
    add_months,
    net_hours,
)
from .zones import Rule

_LOGGER = logging.getLogger(__name__)

RCE_CHUNK_DAYS = 31


@dataclass
class BillData:
    bills: list[PeriodBill]
    forecast: PeriodBill | None
    compare: dict[str, dict[str, float]] = field(default_factory=dict)
    zone_now: Rule | None = None
    buy_price_now: float | None = None
    sell_price_now: float | None = None
    rce_missing_days: int = 0

    @property
    def current(self) -> PeriodBill | None:
        if self.bills and not self.bills[-1].complete:
            return self.bills[-1]
        return None

    @property
    def previous(self) -> PeriodBill | None:
        done = [b for b in self.bills if b.complete]
        return done[-1] if done else None


def _row_start(row: dict[str, Any]) -> float:
    start = row["start"]
    return start.timestamp() if isinstance(start, datetime) else float(start)


class EnergyBillCoordinator(DataUpdateCoordinator[BillData]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(minutes=UPDATE_MINUTES),
            config_entry=entry,
        )
        self.entry = entry
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.rce")
        self._rce = RceTable()
        self._rce_loaded = False
        self._rce_failed_at: datetime | None = None
        self._readings_store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.readings.{entry.entry_id}")
        self.readings: list[date] = []

    # -- meter reading dates ----------------------------------------------

    async def async_load_readings(self) -> None:
        stored = await self._readings_store.async_load() or {}
        self.readings = sorted({date.fromisoformat(d) for d in stored.get("dates", [])})

    async def _save_readings(self) -> None:
        await self._readings_store.async_save({"dates": [d.isoformat() for d in self.readings]})
        await self.async_refresh()

    async def async_add_reading(self, day: date) -> None:
        """A meter reading on ``day`` starts a new billing period that day."""
        if day not in self.readings:
            self.readings = sorted([*self.readings, day])
            await self._save_readings()

    async def async_remove_reading(self, day: date) -> bool:
        if day not in self.readings:
            return False
        self.readings = [d for d in self.readings if d != day]
        await self._save_readings()
        return True

    @property
    def conf(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    # -- periods ---------------------------------------------------------

    def periods(self, today: date) -> list[BillingPeriod]:
        conf = self.conf
        billing_day = int(conf.get(CONF_BILLING_DAY) or 1)
        months = period_months(conf)
        start = self.start_date()
        anchor = (start or today).month
        current = period_containing(today, billing_day, months, anchor)
        first = start or add_months(current.start, -HISTORY_MONTHS)
        return periods_with_readings(first, today, billing_day, months, anchor, self.readings)

    def start_date(self) -> date | None:
        raw = self.conf.get(CONF_START_DATE)
        if not raw:
            return None
        try:
            return date.fromisoformat(str(raw)[:10])
        except ValueError:
            return None

    # -- data sources ----------------------------------------------------

    async def _statistics(
        self, start: datetime, ids: set[str], period: str, types: set[str], units: dict | None, end: datetime | None = None
    ):
        return await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, ids, period, units, types
        )

    async def _hourly_energy(
        self, ids: dict[str, str | None], start: datetime, end: datetime | None = None
    ) -> list[Hour]:
        """Hourly energy per role ("imp", "exp", "pv") from recorder statistics."""
        roles = {eid: role for role, eid in ids.items() if eid}
        if not roles:
            return []
        units = {"energy": UnitOfEnergy.KILO_WATT_HOUR}
        hourly = await self._statistics(start, set(roles), "hour", {"change"}, units, end)
        buckets: dict[int, dict[str, float]] = {}
        last_hour = int(start.timestamp()) - 3600

        def add(eid: str, rows: list[dict[str, Any]], align: bool) -> int:
            latest = 0
            for row in rows:
                change = row.get("change")
                if change is None:
                    continue
                ts = int(_row_start(row))
                hour = ts - ts % 3600 if align else ts
                if end is not None and hour >= end.timestamp():
                    continue
                slot = buckets.setdefault(hour, {})
                slot[roles[eid]] = slot.get(roles[eid], 0.0) + float(change)
                latest = max(latest, ts)
            return latest

        for eid, rows in hourly.items():
            last_hour = max(last_hour, add(eid, rows, False))

        # The hour in progress (and an hour not compiled yet) from 5-minute stats.
        recent_start = datetime.fromtimestamp(last_hour + 3600, tz=timezone.utc)
        if end is None and recent_start < dt_util.utcnow():
            recent = await self._statistics(recent_start, set(roles), "5minute", {"change"}, units)
            for eid, rows in recent.items():
                add(eid, rows, True)

        has_pv = "pv" in ids and ids["pv"]
        return [
            Hour(
                datetime.fromtimestamp(ts, tz=timezone.utc),
                imp=v.get("imp", 0.0),
                exp=v.get("exp", 0.0),
                pv=v.get("pv", 0.0) if has_pv else None,
            )
            for ts, v in sorted(buckets.items())
        ]

    async def _ensure_rce(self, first: date, last: date, with_pv: bool = False) -> int:
        """Make sure RCE is cached for first..last; return days still missing.

        ``with_pv`` also requires the national PV generation that weights the
        RCEm estimate (fetched from PSE alongside RCE).
        """
        tz = dt_util.get_default_time_zone()
        if not self._rce_loaded:
            stored = await self._store.async_load() or {}
            self._rce = RceTable(stored.get("days"))
            self._rce_loaded = True

        def complete(day: date) -> bool:
            periods = self._rce.days.get(day.isoformat())
            if not periods:
                return False
            if with_pv and not self._rce.has_pv(day):
                return False
            return len(periods) in (expected_periods(day, tz, 15), expected_periods(day, tz, 60))

        missing = [first + timedelta(days=i) for i in range((last - first).days + 1)]
        missing = [d for d in missing if not complete(d)]
        if not missing:
            return 0
        if self._rce_failed_at and dt_util.utcnow() - self._rce_failed_at < timedelta(minutes=30):
            return len(missing)

        session = async_get_clientsession(self.hass)
        changed = False
        chunk_start = missing[0]
        try:
            while chunk_start <= missing[-1]:
                chunk_end = min(missing[-1], chunk_start + timedelta(days=RCE_CHUNK_DAYS - 1))
                records = await fetch_rce(session, chunk_start, chunk_end)
                pv_records = await fetch_pv(session, chunk_start, chunk_end) if with_pv else None
                days = parse_rce(records, tz, pv_records)
                if days:
                    self._rce.merge(days)
                    changed = True
                later = [d for d in missing if d > chunk_end]
                if not later:
                    break
                chunk_start = later[0]
            self._rce_failed_at = None
        except Exception as err:  # noqa: BLE001 - network errors of any kind
            self._rce_failed_at = dt_util.utcnow()
            _LOGGER.warning("Nie udało się pobrać RCE z PSE: %s", err)

        if changed:
            self._rce.prune(first - timedelta(days=7))
            await self._store.async_save({"days": self._rce.as_dict()})
        return sum(1 for d in missing if not complete(d))

    async def _rce_from_entity(self, entity_id: str, start: datetime, now: datetime) -> dict[int, float]:
        rows = (await self._statistics(start, {entity_id}, "hour", {"mean"}, None)).get(entity_id, [])
        state = self.hass.states.get(entity_id)
        unit = (state.attributes.get("unit_of_measurement") or "") if state else ""
        scale = 1 / 1000 if "MWh" in unit else 1.0
        prices = {int(_row_start(r)): float(r["mean"]) * scale for r in rows if r.get("mean") is not None}
        # Hourly statistics exist only for finished hours: price the current hour
        # with the entity's present value.
        hour = int(now.replace(minute=0, second=0, microsecond=0).timestamp())
        if hour not in prices and state is not None:
            try:
                prices[hour] = float(state.state) * scale
            except ValueError:
                pass
        return prices

    # -- update ----------------------------------------------------------

    async def _async_update_data(self) -> BillData:
        conf = self.conf
        tz = dt_util.get_default_time_zone()
        now = dt_util.now()
        today = now.date()
        periods = self.periods(today)
        start_day = periods[0].start
        if (sd := self.start_date()) and sd > start_day:
            start_day = sd
        start = datetime.combine(start_day, datetime.min.time(), tz).astimezone(timezone.utc)

        # Data before the start date (new tariff / contract) is never billed;
        # the last LOOKBACK_DAYS are still read to learn the usage profile.
        meters = {"imp": conf[CONF_IMPORT_ENTITY], "exp": conf.get(CONF_EXPORT_ENTITY), "pv": conf.get(CONF_PV_ENTITY)}
        hours = await self._hourly_energy(meters, start)
        lookback_start = (now - timedelta(days=LOOKBACK_DAYS + 1)).astimezone(timezone.utc)
        history = await self._hourly_energy(meters, lookback_start, start) if lookback_start < start else []
        pv_forecast = await async_pv_forecast(self.hass, list(conf.get(CONF_PV_FORECAST) or []))

        tariff = build_tariff(conf)
        scheme = build_scheme(conf)
        missing = 0
        rce_fn = None
        entity_prices: dict[int, float] = {}
        rcem_official = rcem_values(conf)
        if scheme.kind == SCHEME_NET_BILLING:
            if scheme.sale_mode == SALE_RCEM:
                # Whole calendar months: RCEm covers the month, not the billing period.
                missing = await self._ensure_rce(start_day.replace(day=1), today, with_pv=True)
            if conf.get(CONF_RCE_ENTITY):
                entity_prices = await self._rce_from_entity(conf[CONF_RCE_ENTITY], start, now)

                def rce_fn(s: datetime, _e: datetime) -> float | None:
                    return entity_prices.get(int(s.timestamp()))

            else:
                if scheme.sale_mode != SALE_RCEM:
                    missing = await self._ensure_rce(start_day, today)
                rce_fn = self._rce.mean

        def rcem_fn(month: str) -> float | None:
            """Official RCEm entered by the user, else the PV-weighted estimate."""
            return rcem_official.get(month, self._rce.month_mean(month, tz))

        sim = Simulator(
            tariff,
            scheme,
            tz,
            rce=rce_fn,
            rcem=rcem_fn,
            period_months=period_months(conf),
            pv_forecast={t: v for t, v in pv_forecast.items() if t >= now} if conf.get(CONF_PV_ENTITY) else None,
            billed_from=datetime.combine(sd, datetime.min.time(), tz) if (sd := self.start_date()) else None,
        )
        initial = Carry()
        if balance := float(conf.get(CONF_INITIAL_BALANCE) or 0):
            first_key = periods[0].key
            initial.entries.append(
                Entry(first_key, add_months(periods[0].start, scheme.validity_months).isoformat(), balance, balance)
            )
        # Pricing and the forecast range (a few hundred simulations) run off the event loop.
        bills, forecast = await self.hass.async_add_executor_job(sim.run, periods, hours, now, initial, history)

        compare: dict[str, dict[str, Any]] = {}
        if conf.get(CONF_COMPARE_IMPORT):
            cmp_hours = await self._hourly_energy(
                {"imp": conf[CONF_COMPARE_IMPORT], "exp": conf.get(CONF_COMPARE_EXPORT)}, start
            )
            compare = compare_periods(
                periods, hours, cmp_hours, tz, netting=scheme.hourly_netting and scheme.kind != SCHEME_NONE
            )

        rule = tariff.schedule.rule_at(now)
        buy = (
            tariff.energy_price.get(rule.zone, 0.0)
            + tariff.excise
            + tariff.dist_price.get(rule.key, 0.0)
            + tariff.dist_common
        ) * (1 + tariff.vat)
        sell = None
        if scheme.kind == SCHEME_NET_BILLING:
            hour = now.replace(minute=0, second=0, microsecond=0)
            if scheme.sale_mode == SALE_RCEM:
                sell = rcem_fn(f"{now.year:04d}-{now.month:02d}")
            elif rce_fn is not None:
                sell = rce_fn(hour, hour + timedelta(hours=1))
            if sell is not None:
                sell = (max(0.0, sell) if scheme.clamp_negative else sell) * scheme.deposit_multiplier

        return BillData(
            bills=bills,
            forecast=forecast,
            compare=compare,
            zone_now=rule,
            buy_price_now=buy,
            sell_price_now=sell,
            rce_missing_days=missing,
        )


def compare_periods(
    periods: list[BillingPeriod],
    main: list[Hour],
    other: list[Hour],
    tz: tzinfo,
    netting: bool,
) -> dict[str, dict[str, Any]]:
    """Main vs comparison meter per period, over the hours both have.

    A comparison source can lag behind (the operator's eLicznik publishes a day
    later), so the main meter is summed only up to the comparison's last hour
    with energy; otherwise the difference would grow by every hour not yet
    published.
    """
    if netting:  # compare like with like, as the operator bills
        main, other = net_hours(main), net_hours(other)
    active = [h.start for h in other if h.imp or h.exp]
    if not active:
        return {}
    until = max(active) + timedelta(hours=1)
    out: dict[str, dict[str, Any]] = {}
    for period in periods:
        p_start = datetime.combine(period.start, datetime.min.time(), tz)
        p_end = min(datetime.combine(period.end, datetime.min.time(), tz), until)
        sel = [h for h in other if p_start <= h.start < p_end]
        if not sel:
            continue
        mine = [h for h in main if p_start <= h.start < p_end and not h.estimated]
        out[period.key] = {
            "imp_kwh": sum(h.imp for h in sel),
            "exp_kwh": sum(h.exp for h in sel),
            "main_imp_kwh": sum(h.imp for h in mine),
            "main_exp_kwh": sum(h.exp for h in mine),
            "until": p_end.astimezone(tz).isoformat(),
        }
    return out
