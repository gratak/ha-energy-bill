"""End-to-end: config flow, recorder statistics, PSE, sensors and service."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
import voluptuous as vol
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.energy_bill.const import DOMAIN
from custom_components.energy_bill.pse import PSE_PV_URL, PSE_RCE_URL

IMPORT = "sensor.zamel_mew_01_electricity_meter_total_forward_active_energy_balanced"
EXPORT = "sensor.zamel_mew_01_electricity_meter_total_reverse_active_energy_balanced"
CMP_IMPORT = "sensor.deye_inverter_totalenergybuy"
CMP_EXPORT = "sensor.deye_inverter_totalenergysell"
NOW = "2026-11-30 12:00:00+01:00"


def _state(hass: HomeAssistant, entry, key: str):
    from homeassistant.helpers import entity_registry as er

    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
    return hass.states.get(entity_id) if entity_id else None


def _pse_records(first: date, last: date) -> list[dict]:
    out = []
    day = first
    while day <= last:
        for q in range(96):
            minutes = (q + 1) * 15
            out.append(
                {
                    "business_date": day.isoformat(),
                    "dtime": f"{day.isoformat()} {minutes // 60:02d}:{minutes % 60:02d}:00",
                    "rce_pln": 400.0,
                }
            )
        day += timedelta(days=1)
    return out


def _import_stats(hass: HomeAssistant, entity_id: str, start: datetime, hours: int, per_hour) -> None:
    rows = []
    total = 0.0
    for i in range(hours):
        t = start + timedelta(hours=i)
        total += per_hour(t)
        rows.append({"start": t, "state": total, "sum": total})
    async_import_statistics(
        hass,
        {
            "mean_type": StatisticMeanType.NONE,
            "has_sum": True,
            "name": None,
            "source": "recorder",
            "statistic_id": entity_id,
            "unit_class": "energy",
            "unit_of_measurement": "kWh",
        },
        rows,
    )


async def _setup_data(hass: HomeAssistant) -> None:
    await hass.config.async_set_time_zone("Europe/Warsaw")
    for eid in (IMPORT, EXPORT, CMP_IMPORT, CMP_EXPORT):
        hass.states.async_set(
            eid,
            "100",
            {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"},
        )
    # One hour before the period so the first hour of the period has a change.
    start = datetime(2026, 11, 15, 23, tzinfo=timezone.utc) - timedelta(hours=1)
    hours = 1 + 14 * 24 + 12  # 15.11 23:00 .. 30.11 11:00 local, hour starts
    midday = lambda t: 2.0 if 9 <= t.astimezone(dt_util.get_default_time_zone()).hour < 14 else 0.0  # noqa: E731
    _import_stats(hass, IMPORT, start, hours, lambda t: 1.0)
    _import_stats(hass, EXPORT, start, hours, midday)
    _import_stats(hass, CMP_IMPORT, start, hours, lambda t: 1.1)
    _import_stats(hass, CMP_EXPORT, start, hours, midday)
    await async_wait_recording_done(hass)


async def test_flow_and_bill(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    freezer.move_to(NOW)
    aioclient_mock.get(PSE_RCE_URL, json={"value": _pse_records(date(2026, 11, 16), date(2026, 11, 30))})
    await _setup_data(hass)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "meters"
    # Detection: balanced meter as main, inverter as comparison.
    schema = {str(k): k for k in result["data_schema"].schema}
    assert schema["import_entity"].description["suggested_value"] == IMPORT
    assert schema["compare_import_entity"].description["suggested_value"] == CMP_IMPORT

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Dom",
            "import_entity": IMPORT,
            "export_entity": EXPORT,
            "compare_import_entity": CMP_IMPORT,
            "compare_export_entity": CMP_EXPORT,
        },
    )
    assert result["step_id"] == "contract"
    # Nothing tariff-related is prefilled.
    schema = {str(k): k for k in result["data_schema"].schema}
    assert schema["fixed_monthly"].default is vol.UNDEFINED and not schema["fixed_monthly"].description
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "scheme": "net_billing",
            "billing_day": 16,
            "period_months": "1",
            "start_date": "2026-11-16",
            "prices_gross": False,
            "vat": 0.23,
            "fixed_monthly": 40,
        },
    )
    assert result["step_id"] == "settlement"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"sale_mode": "rce", "deposit_multiplier": 1.23, "clamp_negative": True, "refund_pct": 0.3}
    )
    assert result["step_id"] == "forecast"
    # No solar forecast integration installed: only the production meter field.
    assert [str(k) for k in result["data_schema"].schema] == ["pv_energy_entity"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "zones"
    assert result["menu_options"] == ["zone_add", "zones_done"]

    # Done without zones: back to the menu with a warning.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "zones_done"})
    assert result["step_id"] == "zones" and "co najmniej jeden" in result["description_placeholders"]["warning"]

    async def add_zone(flow_result, data):
        r = await hass.config_entries.flow.async_configure(flow_result["flow_id"], {"next_step_id": "zone_add"})
        assert r["step_id"] == "zone"
        return await hass.config_entries.flow.async_configure(r["flow_id"], data)

    result = await add_zone(
        result,
        {"name": "Przedpołudnie", "energy_price": 0.5, "dist_price": 0.22, "months": [str(m) for m in range(1, 13)], "days": "work", "hours": "7-13"},
    )
    assert result["step_id"] == "zones"
    # Gaps are explained, nothing is saved yet.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "zones_done"})
    assert "dni wolne: 0-24" in result["description_placeholders"]["warning"]

    # Bad hours and a duplicate name are rejected.
    r = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "zone_add"})
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"name": "przedpołudnie", "energy_price": 1, "dist_price": 1, "months": ["1"], "days": "all", "hours": "7-"}
    )
    assert r["errors"] == {"name": "name_taken", "hours": "invalid_hours"}
    r = await hass.config_entries.flow.async_configure(
        r["flow_id"], {"name": "Pozostałe", "energy_price": 0.5, "dist_price": 0.04, "months": [str(m) for m in range(1, 13)], "days": "all"}
    )
    assert r["step_id"] == "zones" and "Pozostałe" in r["description_placeholders"]["zones"]
    result = await hass.config_entries.flow.async_configure(r["flow_id"], {"next_step_id": "zones_done"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    data = entry.runtime_data.data
    current = data.current
    assert current.period.start == date(2026, 11, 16)
    # Hourly netting (default): in the 73 export hours (9-14 local) 1 kWh in and
    # 2 kWh out leave 1 kWh of export and no import.
    export_hours = 14 * 5 + 3
    assert current.imp_kwh == pytest.approx(14 * 24 + 12 - export_hours)
    assert current.exp_kwh == pytest.approx(export_hours)
    # Export valued at 0.40 zł/kWh × 1.23
    assert current.export_value == pytest.approx(current.exp_kwh * 0.4 * 1.23)
    # A flat RCE: the average sale price equals the period's mean, no timing gain.
    sale = _state(hass, entry, "sale_avg_price")
    assert float(sale.state) == pytest.approx(0.4 * 1.23)
    assert sale.attributes["period_avg_price"] == pytest.approx(0.4 * 1.23) and sale.attributes["timing_gain"] == 0
    assert len(sale.attributes["best_hours"]) == 3
    assert data.forecast is not None and data.forecast.imp_kwh > current.imp_kwh

    forecast = _state(hass, entry, "forecast_to_pay")
    assert float(forecast.state) > float(_state(hass, entry, "to_pay_so_far").state) > 0
    assert forecast.attributes["period"] == "16.11.2026–15.12.2026"
    # The comparison meter is netted too: 1.1 kWh in the import hours, 0.9 kWh export otherwise.
    assert float(_state(hass, entry, "meter_difference").state) == pytest.approx(-0.1 * (14 * 24 + 12 - export_hours), abs=0.01)
    assert _state(hass, entry, "tariff_zone").state == "Przedpołudnie"  # Monday 12:00, zone 7-13
    imp = _state(hass, entry, "grid_import")
    assert imp.attributes["state_class"] == "total" and imp.attributes["last_reset"].startswith("2026-11-16")

    # A meter reading on 14.11 moves the period start; the card adds it like this.
    await hass.services.async_call(DOMAIN, "add_reading", {"date": "2026-11-14"}, blocking=True)
    current = entry.runtime_data.data.current
    assert current.period.start == date(2026, 11, 14)
    assert current.imp_kwh == pytest.approx(14 * 24 + 12 - export_hours)  # data starts at the 16.11 start date anyway
    assert _state(hass, entry, "forecast_to_pay").attributes["period"] == "14.11.2026–15.12.2026"
    resp = await hass.services.async_call(DOMAIN, "get_bills", {}, blocking=True, return_response=True)
    assert resp[entry.entry_id]["readings"] == ["2026-11-14"]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "remove_reading", {"date": "2026-11-15"}, blocking=True)
    await hass.services.async_call(DOMAIN, "remove_reading", {"date": "2026-11-14"}, blocking=True)
    assert entry.runtime_data.data.current.period.start == date(2026, 11, 16)
    assert entry.runtime_data.readings == []

    resp = await hass.services.async_call(DOMAIN, "get_bills", {}, blocking=True, return_response=True)
    bills = resp[entry.entry_id]["bills"]
    assert bills[-1]["period"] == "2026-11-16" and not bills[-1]["complete"]
    assert resp[entry.entry_id]["zones"] == ["Przedpołudnie", "Pozostałe"]
    assert forecast.attributes["entry_id"] == entry.entry_id


ZONES = [
    {"id": "z1", "name": "Całodobowa", "energy_price": 0.5, "dist_price": 0.25, "months": list(range(1, 13)), "days": "all", "hours": ""}
]


async def test_options_flow_edit_zones(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    freezer.move_to(NOW)
    aioclient_mock.get(PSE_RCE_URL, json={"value": []})
    await _setup_data(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Dom",
        data={
            "import_entity": IMPORT,
            "export_entity": EXPORT,
            "scheme": "net_metering",
            "billing_day": 16,
            "period_months": "1",
            "fixed_monthly": 30,
            "zones": ZONES,
            "metering_ratio": "0.8",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(_state(hass, entry, "energy_bank").state) == 0  # 116.8 kWh banked, all used
    assert float(_state(hass, entry, "offset_energy").state) == pytest.approx(73 * 0.8)  # netted export
    assert _state(hass, entry, "deposit_balance") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["meters", "contract", "settlement", "zones", "forecast", "save"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zones"})
    assert result["menu_options"] == ["zone_add", "zone_edit", "zone_delete", "zones_done"]

    # Split the all-day zone into night and day.
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zone_edit"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"zone": "z1"})
    assert result["step_id"] == "zone"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Dzień", "energy_price": 0.6, "dist_price": 0.3, "months": [str(m) for m in range(1, 13)], "days": "all"}
    )
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zone_add"})
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"name": "Noc", "energy_price": 0.3, "dist_price": 0.07, "months": [str(m) for m in range(1, 13)], "days": "all", "hours": "22-6"}
    )
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zones_done"})
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    names = [z["name"] for z in entry.data["zones"]]
    assert names == ["Dzień", "Noc"] and entry.data["zones"][0]["id"] == "z1"
    zone_state = _state(hass, entry, "tariff_zone")
    assert zone_state.state == "Dzień"

    # Deleting every zone cannot be saved.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zones"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zone_delete"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"zone": [z["id"] for z in entry.data["zones"]]})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "zones_done"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "save"})
    assert result["type"] is FlowResultType.MENU and "co najmniej jeden" in result["description_placeholders"]["warning"]
    assert len(entry.data["zones"]) == 2


async def test_sell_price_now_from_rce_entity(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    """The current hour has no statistics yet: the RCE entity's present value prices it."""
    freezer.move_to(NOW)
    await _setup_data(hass)
    rce = "sensor.ems_cena_rce"
    hass.states.async_set(rce, "1.5", {"unit_of_measurement": "PLN/kWh", "state_class": "measurement"})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Dom",
        data={
            "import_entity": IMPORT,
            "export_entity": EXPORT,
            "scheme": "net_billing",
            "billing_day": 16,
            "period_months": "1",
            "fixed_monthly": 30,
            "zones": ZONES,
            "sale_mode": "rce",
            "rce_entity": rce,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(_state(hass, entry, "sell_price").state) == pytest.approx(1.5 * 1.23)


def _pse_pv(first: date, last: date) -> list[dict]:
    """National PV: 3 GW at 10-14, none otherwise."""
    return [
        {"business_date": r["business_date"], "dtime": r["dtime"], "pv": 3000.0 if "10:15" <= r["dtime"][11:16] <= "14:00" else 0.0}
        for r in _pse_records(first, last)
    ]


async def test_rcem_estimate_and_official_values(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    """RCEm mode: PV-weighted estimate from PSE until the official value is entered."""
    freezer.move_to(NOW)
    records = _pse_records(date(2026, 11, 1), date(2026, 11, 30))
    for r in records:
        r["rce_pln"] = 300.0 if "10:15" <= r["dtime"][11:16] <= "14:00" else 900.0
    aioclient_mock.get(PSE_RCE_URL, json={"value": records})
    aioclient_mock.get(PSE_PV_URL, json={"value": _pse_pv(date(2026, 11, 1), date(2026, 11, 30))})
    await _setup_data(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Dom",
        data={
            "import_entity": IMPORT,
            "export_entity": EXPORT,
            "scheme": "net_billing",
            "billing_day": 16,
            "period_months": "1",
            "fixed_monthly": 30,
            "zones": ZONES,
            "sale_mode": "rcem",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # Midday weight only: 300 zł/MWh, not the plain mean of 700.
    assert float(_state(hass, entry, "sell_price").state) == pytest.approx(0.3 * 1.23)
    assert any(PSE_PV_URL in str(call[1]) for call in aioclient_mock.mock_calls)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "settlement"})
    assert result["step_id"] == "settlement"
    settlement = {"hourly_netting": True, "sale_mode": "rcem", "deposit_multiplier": 1.23, "clamp_negative": True, "refund_pct": 0.2}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**settlement, "rcem_values": "listopad 500"})
    assert result["errors"] == {"rcem_values": "invalid_rcem"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {**settlement, "rcem_values": "2026-11: 500,00"})
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "save"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert float(_state(hass, entry, "sell_price").state) == pytest.approx(0.5 * 1.23)


PV = "sensor.deye_solar_generation_today"


async def test_pv_forecast_from_solar_integration(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    """A solar forecast integration feeds the bill forecast via the energy platform hook."""
    from unittest.mock import patch

    freezer.move_to(NOW)
    aioclient_mock.get(PSE_RCE_URL, json={"value": _pse_records(date(2026, 11, 1), date(2026, 11, 30))})
    await _setup_data(hass)
    hass.states.async_set(PV, "3", {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"})
    start = datetime(2026, 11, 15, 22, tzinfo=timezone.utc)
    midday = lambda t: 2.0 if 9 <= t.astimezone(dt_util.get_default_time_zone()).hour < 14 else 0.0  # noqa: E731
    _import_stats(hass, PV, start, 1 + 14 * 24 + 12, lambda t: midday(t) * 2)  # export is half of production
    await async_wait_recording_done(hass)

    solar = MockConfigEntry(domain="forecast_solar", title="Dach", entry_id="solar1")
    solar.add_to_hass(hass)
    tz = dt_util.get_default_time_zone()
    tomorrow = {
        datetime(2026, 12, 1, h, tzinfo=tz).isoformat(): 5000.0 for h in range(9, 14)  # 25 kWh vs the usual 20
    }

    async def fake_forecast(hass, entry_id):
        return {"wh_hours": tomorrow} if entry_id == "solar1" else None

    with (
        patch("custom_components.energy_bill.pv.async_solar_forecast_platforms", return_value={"forecast_solar": fake_forecast}),
        patch.object(hass.config_entries, "async_loaded_entries", side_effect=lambda d: [solar] if d == "forecast_solar" else []),
    ):
        flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"name": "Dom", "import_entity": IMPORT, "export_entity": EXPORT})
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"],
            {"scheme": "net_billing", "billing_day": 16, "period_months": "1", "start_date": "2026-11-16",
             "prices_gross": True, "vat": 0.23, "fixed_monthly": 0},
        )
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"],
            {"sale_mode": "rce", "deposit_multiplier": 1.0, "clamp_negative": True, "refund_pct": 0.3, "hourly_netting": False},
        )
        assert flow["step_id"] == "forecast"
        assert "Dach (forecast_solar)" in flow["description_placeholders"]["sources"]
        bad = await hass.config_entries.flow.async_configure(flow["flow_id"], {"pv_forecast_entries": ["solar1"]})
        assert bad["errors"] == {"pv_energy_entity": "pv_entity_required"}
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"pv_energy_entity": PV, "pv_forecast_entries": ["solar1"]}
        )
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"next_step_id": "zone_add"})
        flow = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"name": "Całodobowa", "energy_price": 1.0, "dist_price": 0.0, "months": [str(m) for m in range(1, 13)], "days": "all"}
        )
        flow = await hass.config_entries.flow.async_configure(flow["flow_id"], {"next_step_id": "zones_done"})
        assert flow["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()

        entry = hass.config_entries.async_entries(DOMAIN)[0]
        fc = entry.runtime_data.data.forecast
        assert fc.pv_forecast_kwh == pytest.approx(25) and fc.pv_forecast_hours == 5
        # Export share 0.5 learned from history: tomorrow 12.5 kWh instead of the usual 10.
        # Rest of today 12-14 h: 2 × 2 kWh; 15 days × 10 kWh; plus 2.5 kWh more on 1.12.
        assert fc.estimated_exp_kwh == pytest.approx(4 + 150 + 2.5)
        attrs = _state(hass, entry, "forecast_to_pay").attributes
        assert attrs["pv_forecast_kwh"] == 25
        assert attrs["range_low"] <= float(_state(hass, entry, "forecast_to_pay").state) <= attrs["range_high"]


def test_hourly_kwh_sums_half_hours():
    from custom_components.energy_bill.pv import hourly_kwh

    out = hourly_kwh({"2026-12-01T10:00:00+01:00": 600, "2026-12-01T10:30:00+01:00": 400, "2026-12-01T11:00:00+01:00": 250})
    assert out == {datetime(2026, 12, 1, 9, tzinfo=timezone.utc): 1.0, datetime(2026, 12, 1, 10, tzinfo=timezone.utc): 0.25}


async def test_detection_prefers_grid_meter_over_plugs(enable_custom_integrations, hass: HomeAssistant) -> None:
    """Smart plugs from the same integration also expose *_balanced meters; pick the 3-phase grid meter."""
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    from custom_components.energy_bill.detect import async_suggest

    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    supla = MockConfigEntry(domain="supla")
    supla.add_to_hass(hass)
    deye = MockConfigEntry(domain="deye")
    deye.add_to_hass(hass)

    def meter(entry, platform, name, sensors):
        dev = devices.async_get_or_create(config_entry_id=entry.entry_id, identifiers={(platform, name)}, name=name)
        for object_id, value in sensors.items():
            entities.async_get_or_create(
                "sensor", platform, f"{name}_{object_id}", suggested_object_id=object_id, device_id=dev.id, config_entry=entry
            )
            state_class = "total" if platform == "deye" else "total_increasing"
            hass.states.async_set(
                f"sensor.{object_id}",
                value,
                {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": state_class},
            )

    meter(supla, "supla", "plug", {
        "gosund_meter_total_forward_active_energy_balanced": "11.3",
        "gosund_meter_total_reverse_active_energy_balanced": "0.0",
        "gosund_meter_total_forward_active_energy_phase_1": "11.3",
    })
    meter(supla, "supla", "plug2", {
        "gosund_meter_total_forward_active_energy_balanced_2": "unavailable",
        "gosund_meter_total_reverse_active_energy_balanced_2": "unavailable",
    })
    meter(supla, "supla", "mew", {
        "zamel_mew_01_meter_total_forward_active_energy_balanced": "21451.08",
        "zamel_mew_01_meter_total_reverse_active_energy_balanced": "68.39",
        "zamel_mew_01_meter_total_forward_active_energy_phase_1": "3441.3",
        "zamel_mew_01_meter_total_forward_active_energy_phase_2": "11084.9",
        "zamel_mew_01_meter_total_forward_active_energy_phase_3": "6925.6",
    })
    meter(deye, "deye", "inverter", {
        "deye_inverter_totalenergybuy": "650.6",
        "deye_inverter_totalenergysell": "72.7",
        "deye_inverter_dailyenergypurchased": "5.3",
    })

    suggested = await async_suggest(hass)
    assert suggested == {
        "import": "sensor.zamel_mew_01_meter_total_forward_active_energy_balanced",
        "export": "sensor.zamel_mew_01_meter_total_reverse_active_energy_balanced",
        "compare_import": "sensor.deye_inverter_totalenergybuy",
        "compare_export": "sensor.deye_inverter_totalenergysell",
    }


async def test_detection_prefers_operator_statistics(recorder_mock, enable_custom_integrations, hass: HomeAssistant) -> None:
    """Data of the operator's meter (Tauron AMIplus statistics) is the best comparison."""
    from homeassistant.components.recorder.statistics import async_add_external_statistics

    from custom_components.energy_bill.detect import async_suggest

    attrs = {"device_class": "energy", "unit_of_measurement": "kWh", "state_class": "total_increasing"}
    hass.states.async_set(IMPORT, "21000", attrs)
    hass.states.async_set(EXPORT, "70", attrs)
    hass.states.async_set(CMP_IMPORT, "650", attrs)
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for kind in ("netto", "netto_oze"):
        async_add_external_statistics(
            hass,
            {
                "has_mean": False,
                "has_sum": True,
                "mean_type": StatisticMeanType.NONE,
                "name": f"TAURON {kind}",
                "source": "tauron_amiplus",
                "statistic_id": f"tauron_amiplus:123_{kind}",
                "unit_class": "energy",
                "unit_of_measurement": "kWh",
            },
            [{"start": start, "state": 1.0, "sum": 1.0}],
        )
    await async_wait_recording_done(hass)
    out = await async_suggest(hass)
    assert out["import"] == IMPORT
    assert out["compare_import"] == "tauron_amiplus:123_netto"
    assert out["compare_export"] == "tauron_amiplus:123_netto_oze"
