"""Tests for the HA-free core: periods, zones, settlement, PSE parsing."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from custom_components.energy_bill.model import build_scheme, build_tariff, parse_rcem_values
from custom_components.energy_bill.periods import BillingPeriod, period_containing, periods_between, periods_with_readings
from custom_components.energy_bill.pse import RceTable, parse_rce
from custom_components.energy_bill.settlement import (
    SALE_RCEM,
    SCHEME_NET_BILLING,
    SCHEME_NET_METERING,
    SCHEME_NONE,
    Carry,
    Entry,
    Hour,
    Scheme,
    Simulator,
    Tariff,
)
from custom_components.energy_bill.zones import (
    describe_zone,
    format_months,
    is_free_day,
    parse_windows,
    schedule_from_zones,
)

TZ = ZoneInfo("Europe/Warsaw")


def local(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=TZ)


# --- periods -----------------------------------------------------------------


def test_period_16_to_16():
    p = period_containing(date(2026, 11, 30), billing_day=16)
    assert p == BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    assert period_containing(date(2026, 11, 15), 16).start == date(2026, 10, 16)
    assert period_containing(date(2026, 11, 16), 16).start == date(2026, 11, 16)
    assert p.label() == "16.11.2026–15.12.2026"


def test_period_over_new_year_and_short_months():
    assert period_containing(date(2027, 1, 5), 16) == BillingPeriod(date(2026, 12, 16), date(2027, 1, 16))
    # Day 31 is clamped to the month's length.
    assert period_containing(date(2026, 2, 28), 31) == BillingPeriod(date(2026, 2, 28), date(2026, 3, 31))


def test_two_month_periods_anchor():
    p = period_containing(date(2026, 11, 30), 16, months=2, anchor_month=11)
    assert p == BillingPeriod(date(2026, 11, 16), date(2027, 1, 16))
    p = period_containing(date(2026, 11, 30), 16, months=2, anchor_month=10)
    assert p == BillingPeriod(date(2026, 10, 16), date(2026, 12, 16))


def test_periods_between():
    ps = periods_between(date(2026, 9, 1), date(2026, 11, 30), 16)
    assert [p.start for p in ps] == [date(2026, 8, 16), date(2026, 9, 16), date(2026, 10, 16), date(2026, 11, 16)]


def test_reading_replaces_nearby_regular_boundary():
    ps = periods_with_readings(date(2026, 10, 20), date(2026, 11, 30), 16, readings=[date(2026, 11, 14)])
    assert ps == [BillingPeriod(date(2026, 10, 16), date(2026, 11, 14)), BillingPeriod(date(2026, 11, 14), date(2026, 12, 16))]
    assert ps[0].days == 29 and ps[1].days == 32


def test_reading_without_readings_is_regular():
    assert periods_with_readings(date(2026, 9, 1), date(2026, 11, 30), 16) == periods_between(date(2026, 9, 1), date(2026, 11, 30), 16)


def test_future_reading_ends_current_period():
    ps = periods_with_readings(date(2026, 11, 20), date(2026, 11, 30), 16, readings=[date(2026, 12, 12)])
    assert ps[-1] == BillingPeriod(date(2026, 11, 16), date(2026, 12, 12))


def test_several_readings_and_two_month_cycle():
    readings = [date(2026, 9, 15), date(2026, 11, 18)]
    ps = periods_with_readings(date(2026, 9, 20), date(2026, 12, 1), 16, months=2, anchor_month=9, readings=readings)
    assert ps == [BillingPeriod(date(2026, 9, 15), date(2026, 11, 18)), BillingPeriod(date(2026, 11, 18), date(2027, 1, 16))]


# --- zones -------------------------------------------------------------------


def test_holidays():
    assert is_free_day(date(2026, 11, 11))
    assert is_free_day(date(2026, 12, 24))
    assert is_free_day(date(2026, 11, 29))  # Sunday
    assert not is_free_day(date(2026, 11, 30))
    assert is_free_day(date(2026, 4, 6))  # Easter Monday 2026


def zone(zid, name, energy=0.5, dist=0.2, months=None, days="all", hours=""):
    return {"id": zid, "name": name, "energy_price": energy, "dist_price": dist,
            "months": months or list(range(1, 13)), "days": days, "hours": hours}


WINTER = [10, 11, 12, 1, 2, 3]
SUMMER = [4, 5, 6, 7, 8, 9]
G13_LIKE = [
    zone("a", "Pozostałe", 0.4, 0.04),
    zone("b", "Przedpołudnie", 0.6, 0.22, days="work", hours="7-13"),
    zone("c", "Popołudnie zima", 0.7, 0.39, months=WINTER, days="work", hours="16-21"),
    zone("d", "Popołudnie lato", 0.7, 0.39, months=SUMMER, days="work", hours="19-22"),
]


def test_user_zones_narrowest_wins():
    s = schedule_from_zones(G13_LIKE)
    assert s.rule_at(local(2026, 11, 30, 8)).zone == "Przedpołudnie"
    assert s.rule_at(local(2026, 11, 30, 14)).zone == "Pozostałe"
    assert s.rule_at(local(2026, 11, 30, 16)).zone == "Popołudnie zima"
    assert s.rule_at(local(2026, 11, 30, 21)).zone == "Pozostałe"
    assert s.rule_at(local(2026, 7, 1, 17)).zone == "Pozostałe"
    assert s.rule_at(local(2026, 7, 1, 21)).zone == "Popołudnie lato"
    # Weekends and holidays fall to the catch-all
    assert s.rule_at(local(2026, 11, 29, 8)).zone == "Pozostałe"
    assert s.rule_at(local(2026, 11, 11, 17)).zone == "Pozostałe"
    assert s.gaps() == []


def test_weekend_prices_and_wrapping_hours():
    zones = [
        zone("n", "Noc", hours="22-6"),
        zone("d", "Dzień robocze", days="work"),
        zone("w", "Dzień weekend", days="free"),
    ]
    s = schedule_from_zones(zones)
    assert s.rule_at(local(2026, 11, 30, 23)).zone == "Noc"
    assert s.rule_at(local(2026, 11, 30, 5)).zone == "Noc"
    assert s.rule_at(local(2026, 11, 30, 6)).zone == "Dzień robocze"
    assert s.rule_at(local(2026, 11, 29, 12)).zone == "Dzień weekend"
    assert s.rule_at(local(2026, 11, 29, 23)).zone == "Noc"
    assert s.gaps() == []


def test_gaps_are_reported():
    zones = [zone("a", "Dzień robocze zima", months=WINTER, days="work", hours="6-22")]
    gaps = schedule_from_zones(zones).gaps()
    assert "X–III, dni robocze: 0-6, 22-24" in gaps
    assert "cały rok, dni wolne: 0-24" in gaps
    assert "IV–IX, dni robocze: 0-24" in gaps


def test_parse_windows_and_labels():
    assert parse_windows("7-13, 16:30-21") == ((420, 780), (990, 1260))
    assert parse_windows("22-6") == ((1320, 360),)
    assert parse_windows("0-24") == ((0, 0),)
    assert parse_windows("") == ()
    for bad in ("7", "7-7", "25-3", "7:75-9", "a-b"):
        with pytest.raises(ValueError):
            parse_windows(bad)
    assert format_months(frozenset(WINTER)) == "X–III"
    assert format_months(frozenset(range(1, 13))) == "cały rok"
    assert describe_zone(G13_LIKE[2]) == "X–III · dni robocze · 16-21"


# --- settlement --------------------------------------------------------------


def flat_tariff(energy=0.5, dist=0.3, fixed=20.0, vat=0.23):
    return Tariff(
        schedule=schedule_from_zones([zone("z", "calodobowa")]),
        energy_price={"calodobowa": energy},
        dist_price={"z": dist},
        fixed_monthly=fixed,
        vat=vat,
    )


def hours_between(start: datetime, end: datetime, imp=0.0, exp=0.0):
    out = []
    t = start.astimezone(timezone.utc)
    while t < end:
        out.append(Hour(t, imp, exp))
        t += timedelta(hours=1)
    return out


def test_no_pv_bill():
    period = BillingPeriod(date(2026, 10, 16), date(2026, 11, 16))
    hours = hours_between(local(2026, 10, 16), local(2026, 11, 16), imp=1.0)
    sim = Simulator(flat_tariff(), Scheme(kind=SCHEME_NONE), TZ)
    bills, forecast = sim.run([period], hours, local(2026, 12, 1))
    bill = bills[0]
    n = len(hours)
    assert n == 31 * 24 + 1  # DST end adds an hour on 25.10
    assert bill.complete and forecast is None
    assert bill.energy == pytest.approx(n * 0.5 * 1.23)
    assert bill.distribution == pytest.approx(n * 0.3 * 1.23)
    assert bill.fixed == pytest.approx(20 * 1.23)
    assert bill.to_pay == pytest.approx(bill.energy + bill.distribution + bill.fixed)


def test_net_billing_deposit_carries_summer_surplus():
    periods = [BillingPeriod(date(2026, 6, 16), date(2026, 7, 16)), BillingPeriod(date(2026, 7, 16), date(2026, 8, 16))]
    hours = [
        Hour(local(2026, 6, 20, 12).astimezone(timezone.utc), imp=10, exp=100),
        Hour(local(2026, 7, 20, 12).astimezone(timezone.utc), imp=100, exp=0),
    ]
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NET_BILLING), TZ, rce=lambda s, e: 0.4)
    bills, _ = sim.run(periods, hours, local(2026, 9, 1))
    june, july = bills
    assert june.export_value == pytest.approx(100 * 0.4 * 1.23)
    assert june.deposit_used == pytest.approx(10 * 0.5 * 1.23)
    # Distribution is never covered by the deposit.
    assert june.to_pay == pytest.approx(10 * 0.3 * 1.23)
    assert june.balance > 0
    assert june.carry_balance == pytest.approx(49.2 - 6.15)
    # July uses what June left.
    assert july.deposit_used == pytest.approx(min(43.05, 100 * 0.5 * 1.23))
    assert july.to_pay == pytest.approx(100 * 0.8 * 1.23 - 43.05)
    assert july.carry_balance == pytest.approx(0)


def test_net_billing_negative_rce_and_unpriced():
    period = BillingPeriod(date(2026, 6, 16), date(2026, 7, 16))
    hours = [
        Hour(local(2026, 6, 20, 12).astimezone(timezone.utc), exp=10),
        Hour(local(2026, 6, 20, 13).astimezone(timezone.utc), exp=10),
    ]
    prices = {local(2026, 6, 20, 12).astimezone(timezone.utc): -0.1}
    sim = Simulator(flat_tariff(), Scheme(kind=SCHEME_NET_BILLING), TZ, rce=lambda s, e: prices.get(s))
    bill = sim.run([period], hours, local(2026, 8, 1))[0][0]
    assert bill.export_value == 0
    assert bill.exp_unpriced_kwh == 10


def test_net_billing_rcem():
    period = BillingPeriod(date(2026, 6, 16), date(2026, 7, 16))
    hours = [
        Hour(local(2026, 6, 20, 12).astimezone(timezone.utc), exp=10),
        Hour(local(2026, 7, 2, 12).astimezone(timezone.utc), exp=10),
    ]
    rcem = {"2026-06": 0.2, "2026-07": 0.3}
    sim = Simulator(flat_tariff(), Scheme(kind=SCHEME_NET_BILLING, sale_mode=SALE_RCEM), TZ, rcem=rcem.get)
    bill = sim.run([period], hours, local(2026, 8, 1))[0][0]
    assert bill.export_value == pytest.approx((10 * 0.2 + 10 * 0.3) * 1.23)


def test_sales_timing_vs_period_average():
    """Exports sold at the evening peak beat the period's mean price."""
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    utc = lambda *a: local(*a).astimezone(timezone.utc)  # noqa: E731
    hours = [Hour(utc(2026, 11, 20, h), imp=1.0) for h in range(0, 18)]
    hours += [Hour(utc(2026, 11, 20, 18), exp=2.0), Hour(utc(2026, 11, 20, 19), exp=1.0)]
    hours += [Hour(utc(2026, 11, 20, h), imp=1.0) for h in range(20, 24)]
    peak = {utc(2026, 11, 20, 18): 3.0, utc(2026, 11, 20, 19): 2.0}
    sim = Simulator(flat_tariff(), Scheme(kind=SCHEME_NET_BILLING), TZ, rce=lambda s, e: peak.get(s, 0.5))
    bill = sim.run([period], hours, local(2026, 12, 20))[0][0]
    value = (2 * 3.0 + 1 * 2.0) * 1.23
    assert bill.export_value == pytest.approx(value)
    assert bill.sale_kwh == pytest.approx(3.0)
    assert bill.sale_avg_price == pytest.approx(value / 3)
    avg = (22 * 0.5 + 3.0 + 2.0) / 24 * 1.23
    assert bill.rce_avg_price == pytest.approx(avg)
    assert bill.sale_bonus == pytest.approx(value - 3 * avg)
    assert [s["kwh"] for s in bill.best_sales] == [2.0, 1.0]
    assert bill.best_sales[0]["start"] == utc(2026, 11, 20, 18).isoformat()
    d = bill.as_dict()
    assert d["sale_avg_price"] == pytest.approx(value / 3, abs=1e-4) and len(d["best_sales"]) == 2
    # No sales statistics outside net-billing.
    other = Simulator(flat_tariff(), Scheme(kind=SCHEME_NET_METERING), TZ).run([period], hours, local(2026, 12, 20))[0][0]
    assert other.sale_avg_price is None and other.best_sales == []


def test_hourly_netting_matches_operator():
    """Import and export in the same hour cancel out (TAURON 29.11: 2.10 kWh raw export, 1.4 billed)."""
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    hours = [
        Hour(local(2026, 11, 29, 11).astimezone(timezone.utc), imp=0.3, exp=1.0),
        Hour(local(2026, 11, 29, 12).astimezone(timezone.utc), imp=0.5, exp=0.2),
        Hour(local(2026, 11, 29, 20).astimezone(timezone.utc), imp=2.0),
    ]
    for netting, imp, exp in ((False, 2.8, 1.2), (True, 2.3, 0.7)):
        scheme = Scheme(kind=SCHEME_NET_BILLING, hourly_netting=netting)
        bill = Simulator(flat_tariff(), scheme, TZ, rce=lambda s, e: 0.4).run([period], hours, local(2026, 12, 20))[0][0]
        assert (bill.imp_kwh, bill.exp_kwh) == (pytest.approx(imp), pytest.approx(exp))


def test_deposit_expires_after_12_months_with_refund():
    periods = periods_between(date(2026, 1, 16), date(2027, 1, 20), 16)
    hours = [Hour(local(2026, 1, 20, 12).astimezone(timezone.utc), exp=100)]
    scheme = Scheme(kind=SCHEME_NET_BILLING, deposit_multiplier=1.0, refund_pct=0.2)
    sim = Simulator(flat_tariff(fixed=0), scheme, TZ, rce=lambda s, e: 1.0)
    bills, _ = sim.run(periods, hours, local(2027, 1, 20))
    expired = [b for b in bills if b.deposit_expired]
    assert len(expired) == 1
    assert expired[0].period.start == date(2026, 12, 16)
    assert expired[0].deposit_expired == pytest.approx(100)
    assert expired[0].refund == pytest.approx(20)
    assert bills[-1].carry_balance == 0


def test_net_metering_offsets_energy_and_distribution():
    periods = [BillingPeriod(date(2026, 6, 16), date(2026, 7, 16)), BillingPeriod(date(2026, 7, 16), date(2026, 8, 16))]
    hours = [
        Hour(local(2026, 6, 20, 12).astimezone(timezone.utc), imp=10, exp=100),
        Hour(local(2026, 7, 20, 12).astimezone(timezone.utc), imp=100),
    ]
    sim = Simulator(flat_tariff(fixed=10), Scheme(kind=SCHEME_NET_METERING, metering_ratio=0.8), TZ)
    june, july = sim.run(periods, hours, local(2026, 9, 1))[0]
    assert june.bank_added_kwh == pytest.approx(80)
    assert june.offset_kwh == pytest.approx(10)
    assert june.to_pay == pytest.approx(10 * 1.23)  # only fixed charges
    assert june.carry_balance == pytest.approx(70)
    assert july.offset_kwh == pytest.approx(70)
    assert july.to_pay == pytest.approx(30 * 0.8 * 1.23 + 10 * 1.23)


def test_current_period_forecast_scales_usage():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    now = local(2026, 12, 1)  # 15 of 30 days elapsed
    hours = hours_between(local(2026, 11, 16), now, imp=1.0)
    sim = Simulator(flat_tariff(fixed=30), Scheme(kind=SCHEME_NONE), TZ)
    bills, forecast = sim.run([period], hours, now)
    so_far = bills[0]
    assert not so_far.complete
    assert so_far.fixed == pytest.approx(15 * 1.23)
    assert forecast.imp_kwh == pytest.approx(30 * 24)
    assert forecast.fixed == pytest.approx(30 * 1.23)


def _pattern_hours(start, end, work=1.0, free=2.0, exp=0.0):
    """Hourly data: ``work`` kWh/h on working days, ``free`` on days off."""
    out = []
    t = start.astimezone(timezone.utc)
    while t < end:
        free_day = is_free_day(t.astimezone(TZ).date())
        out.append(Hour(t, imp=free if free_day else work, exp=exp))
        t += timedelta(hours=1)
    return out


def _expected(start, end, work=1.0, free=2.0):
    return sum(h.imp for h in _pattern_hours(start, end, work, free))


def test_forecast_uses_working_and_free_day_profile():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    now = local(2026, 11, 30, 12)  # Monday noon
    hours = _pattern_hours(local(2026, 11, 2), now)
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ)
    bills, forecast = sim.run([period], hours, now)
    whole = _expected(local(2026, 11, 16), local(2026, 12, 16))
    assert forecast.forecast_method == "profile" and forecast.profile_days == 14
    assert forecast.imp_kwh == pytest.approx(whole)
    assert forecast.estimated_imp_kwh == pytest.approx(whole - bills[0].imp_kwh)
    # A linear scale-up of the first half would be off: it had a different share of weekends.
    linear = bills[0].imp_kwh * (30 * 24 + 0) / len([h for h in hours if h.start >= local(2026, 11, 16)])
    assert abs(linear - whole) > 5


def test_forecast_fills_gap_before_start_date():
    period = BillingPeriod(date(2026, 11, 14), date(2026, 12, 14))  # reading on the 14th
    now = local(2026, 11, 30, 12)
    hours = _pattern_hours(local(2026, 11, 16), now)  # data only from the 16th
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ)
    _bills, forecast = sim.run([period], hours, now)
    assert forecast.imp_kwh == pytest.approx(_expected(local(2026, 11, 14), local(2026, 12, 14)))


def test_start_date_prorates_fixed_charges_of_first_period():
    """Contract from 10.11: November pays 21/30 of a month of fixed charges, as on the invoice (0,7 mc)."""
    nov, dec = BillingPeriod(date(2026, 11, 1), date(2026, 12, 1)), BillingPeriod(date(2026, 12, 1), date(2027, 1, 1))
    now = local(2026, 12, 11, 12)
    hours = hours_between(local(2026, 11, 10), now, imp=1.0)
    sim = Simulator(flat_tariff(fixed=21.17), Scheme(kind=SCHEME_NONE), TZ, billed_from=local(2026, 11, 10))
    bills, forecast = sim.run([nov, dec], hours, now)
    assert bills[0].fixed == pytest.approx(21.17 * 21 / 30 * 1.23)
    assert bills[0].imp_kwh == pytest.approx(21 * 24)
    # The next period is not cut: full month, prorated only by elapsed time so far.
    assert forecast.fixed == pytest.approx(21.17 * 1.23)
    assert bills[1].fixed == pytest.approx(21.17 * 1.23 * (10.5 / 31))
    # A start date inside the current period: the forecast covers only the days from it.
    sim = Simulator(flat_tariff(fixed=21.17), Scheme(kind=SCHEME_NONE), TZ, billed_from=local(2026, 12, 10))
    late = [h for h in hours if h.start >= local(2026, 12, 10)]
    bills, forecast = sim.run([dec], late, now, history=[h for h in hours if h.start < local(2026, 12, 10)])
    assert forecast.fixed == pytest.approx(21.17 * 1.23 * 22 / 31)
    assert forecast.imp_kwh == pytest.approx(22 * 24)
    assert bills[0].fixed == pytest.approx(21.17 * 1.23 * 1.5 / 31)


def test_forecast_linear_fallback_uses_covered_hours():
    period = BillingPeriod(date(2026, 11, 1), date(2026, 12, 1))
    now = local(2026, 11, 25, 12)
    hours = hours_between(local(2026, 11, 1), local(2026, 11, 6), imp=1.0)  # 5 days, then nothing
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ)
    _bills, forecast = sim.run([period], hours, now)
    assert forecast.forecast_method == "linear"
    assert forecast.imp_kwh == pytest.approx(30 * 24)  # 5 days measured, scaled to all 720 hours
    assert forecast.estimated_imp_kwh == pytest.approx(forecast.imp_kwh - 5 * 24)


def test_forecast_prices_future_exports_at_realized_mean():
    period = BillingPeriod(date(2026, 6, 16), date(2026, 7, 16))
    now = local(2026, 6, 30, 0)
    hours = [Hour(t.start, imp=0.0, exp=2.0 if 10 <= t.start.astimezone(TZ).hour < 14 else 0.0)
             for t in hours_between(local(2026, 6, 10), now)]
    known_until = now.astimezone(timezone.utc)

    def rce(start, _end):
        if start >= known_until:
            return None  # not published yet
        return 0.2 if start.astimezone(TZ).hour < 12 else 0.4

    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NET_BILLING, deposit_multiplier=1.0), TZ, rce=rce)
    _bills, forecast = sim.run([period], hours, now)
    assert forecast.exp_unpriced_kwh == 0
    # 30 days × 4 h × 2 kWh, everything at a mean of 0.30 zł/kWh
    assert forecast.exp_kwh == pytest.approx(240)
    assert forecast.export_value == pytest.approx(240 * 0.3)


def _pv_day_hours(day_start, pv_total, imp_base, slope, share):
    """One day: PV over 10-14 h; export = share × PV; import lowered by slope × PV."""
    hours = []
    imp_day = imp_base + slope * pv_total
    for h in range(24):
        t = (day_start + timedelta(hours=h)).astimezone(timezone.utc)
        pv = pv_total / 4 if 10 <= h < 14 else 0.0
        hours.append(Hour(t, imp=imp_day / 24, exp=share * pv, pv=pv))
    return hours


def _pv_history(first, days, pv_values, imp_base=24.0, slope=-0.4, share=0.5):
    out = []
    for i in range(days):
        out += _pv_day_hours(first + timedelta(days=i), pv_values[i % len(pv_values)], imp_base, slope, share)
    return out


def test_model_learns_export_share_and_import_slope():
    from custom_components.energy_bill.forecast import build_model

    # Weekdays only would bias; use a mix of PV levels across the 14 days.
    hours = _pv_history(local(2026, 6, 1), 14, [2, 8, 14, 20, 5, 11, 17])
    model = build_model(hours, local(2026, 6, 15), TZ)
    assert model.export_share == pytest.approx(0.5)
    assert model.import_slope == pytest.approx(-0.4, abs=0.02)


def test_pv_forecast_drives_exports_and_imports():
    period = BillingPeriod(date(2026, 6, 16), date(2026, 7, 16))
    now = local(2026, 6, 16)
    hours = _pv_history(local(2026, 6, 2), 14, [10])  # every day 10 kWh PV, 20 kWh import, 5 kWh export
    # Sunny forecast for the 16th: 30 kWh instead of the usual 10.
    fc = {(local(2026, 6, 16, h)).astimezone(timezone.utc): 7.5 for h in range(10, 14)}
    tariff = flat_tariff(fixed=0, vat=0)
    base = Simulator(tariff, Scheme(kind=SCHEME_NONE), TZ).run([period], hours, now)[1]
    sunny = Simulator(tariff, Scheme(kind=SCHEME_NONE), TZ, pv_forecast=fc).run([period], hours, now)[1]
    assert sunny.pv_forecast_kwh == pytest.approx(30) and sunny.pv_forecast_hours == 4
    assert sunny.exp_kwh - base.exp_kwh == pytest.approx(0.5 * (30 - 10))
    # Slope could not be learned (PV never varied), so imports stay put.
    assert sunny.imp_kwh == pytest.approx(base.imp_kwh)


def test_pv_forecast_lowers_imports_with_learned_slope():
    period = BillingPeriod(date(2026, 6, 16), date(2026, 7, 16))
    now = local(2026, 6, 16)
    hours = _pv_history(local(2026, 6, 2), 14, [2, 8, 14, 20, 5, 11, 17])
    mean_pv = sum([2, 8, 14, 20, 5, 11, 17] * 2) / 14
    fc = {(local(2026, 6, 16, h)).astimezone(timezone.utc): 30 / 4 for h in range(10, 14)}
    tariff = flat_tariff(fixed=0, vat=0)
    base = Simulator(tariff, Scheme(kind=SCHEME_NONE), TZ, samples=0).run([period], hours, now)[1]
    sunny = Simulator(tariff, Scheme(kind=SCHEME_NONE), TZ, pv_forecast=fc, samples=0).run([period], hours, now)[1]
    assert sunny.imp_kwh - base.imp_kwh == pytest.approx(-0.4 * (30 - mean_pv), rel=0.05)


def test_range_brackets_point_forecast_and_is_stable():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    now = local(2026, 11, 30, 12)
    # Days alternate between light and heavy use, so the range must be wide.
    hours = []
    t = local(2026, 11, 2)
    while t < now:
        heavy = t.astimezone(TZ).day % 2 == 0
        hours.append(Hour(t.astimezone(timezone.utc), imp=2.0 if heavy else 0.5))
        t += timedelta(hours=1)
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ)
    _bills, fc = sim.run([period], hours, now)
    assert fc.to_pay_low < fc.to_pay < fc.to_pay_high
    assert fc.to_pay_high - fc.to_pay_low > 5
    again = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ).run([period], hours, now)[1]
    assert (again.to_pay_low, again.to_pay_high) == (fc.to_pay_low, fc.to_pay_high)


def test_range_is_tight_when_days_are_identical():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    now = local(2026, 11, 30, 12)
    hours = hours_between(local(2026, 11, 2), now, imp=1.0)
    fc = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ).run([period], hours, now)[1]
    assert fc.to_pay_high - fc.to_pay_low == pytest.approx(0, abs=0.01)


def test_history_teaches_profile_but_is_not_billed():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    now = local(2026, 11, 16, 1)  # one hour into the period
    history = hours_between(local(2026, 11, 2), local(2026, 11, 16), imp=1.0)
    bills, fc = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NONE), TZ).run([period], [], now, None, history)
    assert bills[0].imp_kwh == 0
    assert fc is not None and fc.imp_kwh == pytest.approx(30 * 24)


def test_initial_balance_used_first():
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    hours = [Hour(local(2026, 11, 20, 12).astimezone(timezone.utc), imp=10)]
    sim = Simulator(flat_tariff(fixed=0), Scheme(kind=SCHEME_NET_BILLING), TZ, rce=lambda s, e: 0.4)
    carry = Carry([Entry("2026-11-16", "2027-11-16", 100.0, 100.0)])
    bill = sim.run([period], hours, local(2026, 12, 20), carry)[0][0]
    assert bill.deposit_used == pytest.approx(10 * 0.5 * 1.23)
    assert bill.carry_balance == pytest.approx(100 - 6.15)


def test_build_from_config():
    conf = {
        "zones": G13_LIKE,
        "fixed_monthly": 40,
        "extra_variable": 0.0435,
        "scheme": "net_billing",
        "sale_mode": "rce",
    }
    tariff = build_tariff(conf)
    assert tariff.energy_price["Popołudnie zima"] == 0.7
    assert tariff.dist_price["c"] == 0.39
    assert tariff.dist_common == pytest.approx(0.0435)
    assert tariff.fixed_monthly == 40 and tariff.vat == 0.23
    assert build_tariff({**conf, "prices_gross": True}).vat == 0
    scheme = build_scheme(conf)
    assert scheme.refund_pct == 0.3 and scheme.deposit_multiplier == 1.23


def test_zone_prices_in_bill():
    tariff = build_tariff({"zones": G13_LIKE, "fixed_monthly": 0, "prices_gross": True})
    period = BillingPeriod(date(2026, 11, 16), date(2026, 12, 16))
    hours = [
        Hour(local(2026, 11, 30, 8).astimezone(timezone.utc), imp=1),  # Przedpołudnie
        Hour(local(2026, 11, 30, 17).astimezone(timezone.utc), imp=1),  # Popołudnie zima
        Hour(local(2026, 11, 29, 17).astimezone(timezone.utc), imp=1),  # Sunday: Pozostałe
    ]
    bill = Simulator(tariff, Scheme(kind=SCHEME_NONE), TZ).run([period], hours, local(2026, 12, 20))[0][0]
    assert bill.energy == pytest.approx(0.6 + 0.7 + 0.4)
    assert bill.distribution == pytest.approx(0.22 + 0.39 + 0.04)
    assert bill.imp_by_zone == {"Przedpołudnie": 1, "Popołudnie zima": 1, "Pozostałe": 1}


# --- PSE ---------------------------------------------------------------------


def test_parse_rce_15min_and_mean():
    day = "2026-11-30"
    records = [
        {"business_date": day, "dtime": f"{day} {h:02d}:{m:02d}:00" if (h, m) != (24, 0) else f"{day} 24:00:00", "rce_pln": 400.0 + i}
        for i, (h, m) in enumerate(((q * 15 + 15) // 60, (q * 15 + 15) % 60) for q in range(96))
    ]
    table = RceTable(parse_rce(records, TZ))
    assert len(table.days[day]) == 96
    hour = local(2026, 11, 30, 0).astimezone(timezone.utc)
    assert table.mean(hour, hour + timedelta(hours=1)) == pytest.approx((400 + 401 + 402 + 403) / 4 / 1000)
    assert table.mean(hour - timedelta(hours=1), hour) is None
    assert table.month_mean("2026-11", TZ) == pytest.approx((400 + 495) / 2 / 1000)


def test_parse_rce_dst_day():
    day = "2026-10-25"  # 25 hours
    records = [{"business_date": day, "dtime": f"{day} x{i:03d}", "rce_pln": 100.0} for i in range(100)]
    periods = parse_rce(records, TZ)[day]
    assert periods[-1][1] - periods[0][0] == 25 * 3600


def test_rcem_estimate_weights_rce_by_pv_squared():
    """RCEm follows prosumer feed-in, which follows national PV: weight by PV²."""
    day = "2026-10-15"
    records, pv = [], []
    for q in range(96):
        minutes = (q + 1) * 15
        dtime = f"{day} {minutes // 60:02d}:{minutes % 60:02d}:00"
        midday = 40 <= q < 56  # 10:00-14:00
        records.append({"business_date": day, "dtime": dtime, "rce_pln": 200.0 if midday else 800.0})
        pv.append({"business_date": day, "dtime": dtime, "pv": 3000.0 if midday else (1000.0 if 28 <= q < 68 else 0.0)})
    table = RceTable(parse_rce(records, TZ, pv))
    assert table.has_pv(date(2026, 10, 15))
    assert table.days[day][0][3] == 0.0
    # 16 periods 200 zł × 9e6, 24 periods 800 zł × 1e6; night has no weight.
    expected = (16 * 200 * 9e6 + 24 * 800 * 1e6) / (16 * 9e6 + 24 * 1e6) / 1000
    assert table.month_mean("2026-10", TZ) == pytest.approx(expected)
    # Hourly prices ignore the weights.
    hour = local(2026, 10, 15, 0).astimezone(timezone.utc)
    assert table.mean(hour, hour + timedelta(hours=1)) == pytest.approx(0.8)
    # Without PV data: the plain mean, and the day does not count as complete.
    plain = RceTable(parse_rce(records, TZ))
    assert not plain.has_pv(date(2026, 10, 15))
    assert plain.month_mean("2026-10", TZ) == pytest.approx((16 * 200 + 80 * 800) / 96 / 1000)
    # The cache survives a round trip through storage.
    assert RceTable(table.as_dict()).month_mean("2026-10", TZ) == pytest.approx(expected)


def test_parse_rcem_values():
    assert parse_rcem_values("2026-10: 439,78\n09.2026 = 345.68; 2026-08 0.29453\n\n") == pytest.approx(
        {"2026-10": 0.43978, "2026-09": 0.34568, "2026-08": 0.29453}
    )
    assert parse_rcem_values("") == {} and parse_rcem_values(None) == {}
    for bad in ("2026-13: 400", "październik: 400", "2026-10"):
        with pytest.raises(ValueError):
            parse_rcem_values(bad)


def test_compare_lagging_source_uses_common_hours():
    """The operator's data arrives a day late: compare only the hours it has."""
    from custom_components.energy_bill.coordinator import compare_periods

    period = BillingPeriod(date(2026, 12, 9), date(2027, 1, 9))
    utc = lambda *a: local(*a).astimezone(timezone.utc)  # noqa: E731
    main = [Hour(utc(2026, 12, 10, h), imp=1.0) for h in range(24)] + [Hour(utc(2026, 12, 11, h), imp=1.0) for h in range(12)]
    # The comparison has 10.12 only, slightly less, plus empty rows after it.
    other = [Hour(utc(2026, 12, 10, h), imp=0.95) for h in range(24)] + [Hour(utc(2026, 12, 11, 0), imp=0.0)]
    out = compare_periods([period], main, other, TZ, netting=True)[period.key]
    assert out["imp_kwh"] == pytest.approx(24 * 0.95)
    assert out["main_imp_kwh"] == pytest.approx(24)  # 11.12 not counted
    assert out["until"] == local(2026, 12, 11).isoformat()
    # Netting applies to both sides alike.
    mixed = [Hour(utc(2026, 12, 10, 12), imp=1.0, exp=3.0)]
    out = compare_periods([period], mixed, mixed, TZ, netting=True)[period.key]
    assert out["main_imp_kwh"] == 0 and out["main_exp_kwh"] == pytest.approx(2.0) == out["exp_kwh"]
    assert compare_periods([period], main, [], TZ, netting=True) == {}
