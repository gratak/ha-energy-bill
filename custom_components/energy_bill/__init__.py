"""Energy Bill: simulates the electricity bill for the operator's billing period."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.const import EVENT_COMPONENT_LOADED
from homeassistant.core import Event, HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CONF_SCHEME, DOMAIN, FRONTEND_URL
from .coordinator import EnergyBillCoordinator
from .model import zones
from .zones import ZONE_NAME

PLATFORMS = [Platform.SENSOR]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_GET_BILLS = "get_bills"
SERVICE_REFRESH = "refresh"
ATTR_ENTRY = "config_entry_id"

type EnergyBillConfigEntry = ConfigEntry[EnergyBillCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    await _register_card(hass)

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
                "scheme": coordinator.conf.get(CONF_SCHEME),
                "zones": [z[ZONE_NAME] for z in zones(coordinator.conf)],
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


async def _register_card(hass: HomeAssistant) -> None:
    """Serve the Lovelace card and load it on every dashboard."""
    if not hasattr(hass, "http") or hass.http is None:
        return
    card = Path(__file__).parent / "frontend" / "energy-bill-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(card), True)])
    # The version query busts the browser cache after an update.
    version = (await async_get_integration(hass, DOMAIN)).version
    url = f"{FRONTEND_URL}?v={version}"

    if "frontend" in hass.config.components:
        add_extra_js_url(hass, url)
        return

    @callback
    def _frontend_loaded(event: Event) -> None:
        if event.data.get("component") == "frontend":
            add_extra_js_url(hass, url)
            unsub()

    unsub = hass.bus.async_listen(EVENT_COMPONENT_LOADED, _frontend_loaded)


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
