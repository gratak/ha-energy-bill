"""Energy Bill: simulates the electricity bill for the operator's billing period."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import EnergyBillCoordinator

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_GET_BILLS = "get_bills"
SERVICE_REFRESH = "refresh"
ATTR_ENTRY = "config_entry_id"

type EnergyBillConfigEntry = ConfigEntry[EnergyBillCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    def _entries(call: ServiceCall) -> list[ConfigEntry]:
        entry_id = call.data.get(ATTR_ENTRY)
        entries = [
            e for e in hass.config_entries.async_loaded_entries(DOMAIN) if entry_id in (None, e.entry_id)
        ]
        if not entries:
            raise ServiceValidationError(f"Nie znaleziono konfiguracji {DOMAIN}: {entry_id}")
        return entries

    async def get_bills(call: ServiceCall) -> ServiceResponse:
        out: dict[str, Any] = {}
        for entry in _entries(call):
            coordinator: EnergyBillCoordinator = entry.runtime_data
            data = coordinator.data
            if data is None:
                continue
            out[entry.entry_id] = {
                "title": entry.title,
                "bills": [b.as_dict() for b in data.bills],
                "forecast": data.forecast.as_dict() if data.forecast else None,
                "compare": {k: {kk: round(vv, 3) for kk, vv in v.items()} for k, v in data.compare.items()},
            }
        return out

    async def refresh(call: ServiceCall) -> None:
        for entry in _entries(call):
            await entry.runtime_data.async_request_refresh()

    schema = vol.Schema({vol.Optional(ATTR_ENTRY): cv.string})
    hass.services.async_register(DOMAIN, SERVICE_GET_BILLS, get_bills, schema, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, SERVICE_REFRESH, refresh, schema)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: EnergyBillConfigEntry) -> bool:
    coordinator = EnergyBillCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: EnergyBillConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
