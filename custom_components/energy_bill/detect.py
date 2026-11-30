"""Suggest grid meters: from the Energy Dashboard first, then by entity names."""

from __future__ import annotations

import logging
import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)

ENERGY_UNITS = {"Wh", "kWh", "MWh"}
_EXCLUDE = re.compile(
    r"daily|today|dzis|dzień|dzien|yesterday|wczoraj|month|miesi|last|week|7_days|year|"
    r"phase|faza_?\d|cost|koszt|station|solar|pv|battery|bateri|charge|discharge|consumption|zuzycie|production"
)
_IMPORT = (
    (r"forward_active_energy_balanced|import_balanced", 100),
    (r"totalenergybuy|total_energy_buy|grid_import_total|total_import", 80),
    (r"forward_active_energy$", 60),
    (r"grid_import|energy_import|import|purchase|buy|pobor|pobran|from_grid", 40),
)
_EXPORT = (
    (r"reverse_active_energy_balanced|export_balanced", 100),
    (r"totalenergysell|total_energy_sell|grid_export_total|total_export", 80),
    (r"reverse_active_energy$", 60),
    (r"grid_export|energy_export|export|feed_?in|sell|oddan|to_grid|returned", 40),
)


def _score(entity_id: str, patterns: tuple[tuple[str, int], ...]) -> int:
    name = entity_id.split(".", 1)[1]
    if _EXCLUDE.search(name):
        return 0
    for pattern, score in patterns:
        if re.search(pattern, name):
            return score
    return 0


async def _from_energy_prefs(hass: HomeAssistant) -> tuple[str | None, str | None]:
    try:
        from homeassistant.components.energy.data import async_get_manager

        manager = await async_get_manager(hass)
        prefs = manager.data or {}
        for source in prefs.get("energy_sources", []):
            if source.get("type") != "grid":
                continue
            imp = next((f["stat_energy_from"] for f in source.get("flow_from", []) if f.get("stat_energy_from")), None)
            exp = next((f["stat_energy_to"] for f in source.get("flow_to", []) if f.get("stat_energy_to")), None)
            if imp:
                return imp, exp
    except Exception as err:  # noqa: BLE001 - optional convenience only
        _LOGGER.debug("Energy Dashboard prefs not available: %s", err)
    return None, None


async def async_suggest(hass: HomeAssistant) -> dict[str, str]:
    """Return suggested import/export (and comparison) entity ids."""
    registry = er.async_get(hass)
    candidates = []
    for state in hass.states.async_all("sensor"):
        attrs = state.attributes
        if attrs.get("device_class") != "energy" or attrs.get("unit_of_measurement") not in ENERGY_UNITS:
            continue
        if attrs.get("state_class") not in ("total", "total_increasing"):
            continue
        candidates.append(state.entity_id)

    def device(entity_id: str) -> str:
        entry = registry.async_get(entity_id)
        return (entry.device_id if entry and entry.device_id else entity_id.rsplit("_", 1)[0])

    def ranked(patterns: tuple[tuple[str, int], ...]) -> list[str]:
        scored = [(s, e) for e in candidates if (s := _score(e, patterns))]
        return [e for _s, e in sorted(scored, key=lambda x: (-x[0], x[1]))]

    imports, exports = ranked(_IMPORT), ranked(_EXPORT)
    out: dict[str, str] = {}
    pref_imp, pref_exp = await _from_energy_prefs(hass)
    main_imp = pref_imp or (imports[0] if imports else None)
    if not main_imp:
        return out
    out["import"] = main_imp
    main_dev = device(main_imp)
    main_exp = pref_exp or next((e for e in exports if device(e) == main_dev), exports[0] if exports else None)
    if main_exp:
        out["export"] = main_exp
    cmp_imp = next((e for e in imports if device(e) != main_dev), None)
    if cmp_imp:
        out["compare_import"] = cmp_imp
        cmp_exp = next((e for e in exports if device(e) == device(cmp_imp)), None)
        if cmp_exp:
            out["compare_export"] = cmp_exp
    return out


async def async_suggest_solar(hass: HomeAssistant) -> dict[str, object]:
    """PV production meter and forecast entries from the Energy Dashboard, if set."""
    try:
        from homeassistant.components.energy.data import async_get_manager

        manager = await async_get_manager(hass)
        for source in (manager.data or {}).get("energy_sources", []):
            if source.get("type") == "solar" and source.get("stat_energy_from"):
                return {
                    "pv": source["stat_energy_from"],
                    "forecast": list(source.get("config_entry_solar_forecast") or []),
                }
    except Exception as err:  # noqa: BLE001 - optional convenience only
        _LOGGER.debug("Energy Dashboard prefs not available: %s", err)
    return {}
