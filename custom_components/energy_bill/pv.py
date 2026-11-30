"""Solar production forecasts from other integrations.

Uses the same hook as the Energy Dashboard: integrations such as
Forecast.Solar, Solcast or Open-Meteo Solar Forecast provide an ``energy``
platform with ``async_get_solar_forecast`` returning ``{"wh_hours": {iso: Wh}}``.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)

SolarForecastFn = Callable[[HomeAssistant, str], Awaitable[dict[str, Any] | None]]


async def async_solar_forecast_platforms(hass: HomeAssistant) -> dict[str, SolarForecastFn]:
    """Integration domain -> its solar forecast function."""
    try:
        from homeassistant.components.energy.websocket_api import async_get_energy_platforms

        return dict(await async_get_energy_platforms(hass))
    except Exception as err:  # noqa: BLE001 - optional feature
        _LOGGER.debug("Solar forecast platforms unavailable: %s", err)
        return {}


async def async_forecast_entries(hass: HomeAssistant) -> list[tuple[str, str]]:
    """(entry_id, title) of loaded config entries that provide a solar forecast."""
    platforms = await async_solar_forecast_platforms(hass)
    return [
        (entry.entry_id, f"{entry.title} ({entry.domain})")
        for domain in platforms
        for entry in hass.config_entries.async_loaded_entries(domain)
    ]


def hourly_kwh(wh_hours: dict[str, float]) -> dict[datetime, float]:
    """Sum forecast periods (15/30/60 min) into kWh per UTC hour start."""
    out: dict[datetime, float] = defaultdict(float)
    for stamp, wh in wh_hours.items():
        parsed = dt_util.parse_datetime(str(stamp))
        if parsed is None or wh is None:
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
        hour = parsed.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        out[hour] += float(wh) / 1000
    return dict(out)


async def async_pv_forecast(hass: HomeAssistant, entry_ids: list[str]) -> dict[datetime, float]:
    """Combined hourly forecast (kWh) of the given config entries."""
    if not entry_ids:
        return {}
    platforms = await async_solar_forecast_platforms(hass)
    total: dict[datetime, float] = defaultdict(float)
    for entry_id in entry_ids:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain not in platforms:
            continue
        try:
            data = await platforms[entry.domain](hass, entry_id)
        except Exception as err:  # noqa: BLE001 - one broken source must not stop the bill
            _LOGGER.warning("Prognoza PV z %s niedostępna: %s", entry.title, err)
            continue
        for hour, kwh in hourly_kwh((data or {}).get("wh_hours") or {}).items():
            total[hour] += kwh
    return dict(total)
