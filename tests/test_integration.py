"""End-to-end: config flow, recorder statistics, PSE, sensors and service."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import async_wait_recording_done

from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.energy_bill.const import DOMAIN
from custom_components.energy_bill.pse import PSE_RCE_URL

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
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "preset": "tauron_g13",
            "scheme": "net_billing",
            "billing_day": 16,
            "period_months": "1",
            "start_date": "2026-11-16",
            "phases": "3",
            "capacity_tier": ">2800",
        },
    )
    assert result["step_id"] == "prices"
    defaults = {str(k): k.default() for k in result["data_schema"].schema if callable(getattr(k, "default", None))}
    assert defaults["dist_popoludniowa"] == 0.3898
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **{k: v for k, v in defaults.items()},
            "energy_przedpoludniowa": 0.5,
            "energy_popoludniowa": 0.5,
            "energy_pozostala": 0.5,
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    data = entry.runtime_data.data
    current = data.current
    assert current.period.start == date(2026, 11, 16)
    assert current.imp_kwh == pytest.approx(14 * 24 + 12)
    # 9-14 local: 5 h × 2 kWh for 14 days, plus 9, 10, 11 on the 30th
    assert current.exp_kwh == pytest.approx(14 * 10 + 6)
    # Export valued at 0.40 zł/kWh × 1.23
    assert current.export_value == pytest.approx(current.exp_kwh * 0.4 * 1.23)
    assert data.forecast is not None and data.forecast.imp_kwh > current.imp_kwh

    forecast = _state(hass, entry, "forecast_to_pay")
    assert float(forecast.state) > float(_state(hass, entry, "to_pay_so_far").state) > 0
    assert forecast.attributes["period"] == "16.11.2026–15.12.2026"
    assert float(_state(hass, entry, "meter_difference").state) == pytest.approx(-0.1 * (14 * 24 + 12), abs=0.01)
    assert _state(hass, entry, "tariff_zone").state == "przedpoludniowa"  # Monday 12:00, G13 7-13
    imp = _state(hass, entry, "grid_import")
    assert imp.attributes["state_class"] == "total" and imp.attributes["last_reset"].startswith("2026-11-16")

    resp = await hass.services.async_call(DOMAIN, "get_bills", {}, blocking=True, return_response=True)
    bills = resp[entry.entry_id]["bills"]
    assert bills[-1]["period"] == "2026-11-16" and not bills[-1]["complete"]


async def test_options_flow_switch_preset(recorder_mock, enable_custom_integrations, hass: HomeAssistant, freezer, aioclient_mock) -> None:
    freezer.move_to(NOW)
    aioclient_mock.get(PSE_RCE_URL, json={"value": []})
    await _setup_data(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Dom",
        data={
            "import_entity": IMPORT,
            "export_entity": EXPORT,
            "preset": "tauron_g11",
            "scheme": "net_metering",
            "billing_day": 16,
            "period_months": "1",
            "phases": "3",
            "capacity_tier": ">2800",
            "energy_calodobowa": 0.5,
            "dist_calodobowa": 0.2464,
            "metering_ratio": "0.8",
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert float(_state(hass, entry, "energy_bank").state) == 0  # 116.8 kWh banked, all used
    assert float(_state(hass, entry, "offset_energy").state) == pytest.approx(146 * 0.8)
    assert _state(hass, entry, "deposit_balance") is None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "meters"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"import_entity": IMPORT, "export_entity": EXPORT}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"preset": "tauron_g12w", "scheme": "net_metering", "billing_day": 16, "period_months": "1", "phases": "3", "capacity_tier": ">2800"},
    )
    assert result["step_id"] == "prices"
    keys = {str(k) for k in result["data_schema"].schema}
    assert {"energy_dzienna", "energy_nocna", "dist_dzienna", "dist_nocna"} <= keys
    assert "energy_calodobowa" not in keys
    defaults = {str(k): k.default() for k in result["data_schema"].schema if callable(getattr(k, "default", None))}
    assert defaults["dist_dzienna"] == 0.3298
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**defaults, "energy_dzienna": 0.6, "energy_nocna": 0.3}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.data["preset"] == "tauron_g12w"
    assert "energy_calodobowa" not in entry.data and "dist_calodobowa" not in entry.data
