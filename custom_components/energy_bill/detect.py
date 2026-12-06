"""Suggest grid meters: from the Energy Dashboard first, then by entity names."""

from __future__ import annotations

import logging
import math
import re

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)

ENERGY_UNITS = {"Wh", "kWh", "MWh"}
_UNIT_TO_KWH = {"Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}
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


OPERATOR_PREFIX = "tauron_amiplus:"


async def _operator_statistics(hass: HomeAssistant) -> tuple[str | None, str | None]:
    """The operator's own hourly data imported as statistics (Tauron AMIplus), if any."""
    try:
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import list_statistic_ids

        rows = await get_instance(hass).async_add_executor_job(list_statistic_ids, hass, None, "sum")
    except Exception as err:  # noqa: BLE001 - optional convenience only
        _LOGGER.debug("Statistics not available: %s", err)
        return None, None
    ids = sorted(r["statistic_id"] for r in rows if r["statistic_id"].startswith(OPERATOR_PREFIX))
    imp = next((i for i in ids if i.endswith("_netto")), None)
    exp = imp + "_oze" if imp and imp + "_oze" in ids else None
    return imp, exp


async def async_suggest(hass: HomeAssistant) -> dict[str, str]:
    """Return suggested import/export (and comparison) entity ids."""
    registry = er.async_get(hass)
    candidates: dict[str, float] = {}  # entity id -> current reading in kWh
    all_energy: list[str] = []
    for state in hass.states.async_all("sensor"):
        attrs = state.attributes
        if attrs.get("device_class") != "energy" or attrs.get("unit_of_measurement") not in ENERGY_UNITS:
            continue
        all_energy.append(state.entity_id)
        if attrs.get("state_class") not in ("total", "total_increasing"):
            continue
        try:
            value = float(state.state) * _UNIT_TO_KWH[attrs["unit_of_measurement"]]
        except ValueError:
            continue  # unavailable / unknown: a meter that is not reporting is no grid meter
        candidates[state.entity_id] = value

    def device(entity_id: str) -> str:
        entry = registry.async_get(entity_id)
        return (entry.device_id if entry and entry.device_id else entity_id.rsplit("_", 1)[0])

    def platform(entity_id: str) -> str | None:
        entry = registry.async_get(entity_id)
        return entry.platform if entry else None

    # A device with per-phase energy sensors for phases 2 and 3 is a 3-phase meter,
    # which for a house is far more likely the grid meter than a smart plug.
    three_phase = {
        device(e) for e in all_energy if re.search(r"phase_?[23]|faza_?[23]|_l[23]_", e.split(".", 1)[1])
    }

    def ranked(patterns: tuple[tuple[str, int], ...]) -> list[str]:
        scored = []
        for entity_id, value in candidates.items():
            score = _score(entity_id, patterns)
            if not score:
                continue
            if device(entity_id) in three_phase:
                score += 30
            # The grid meter has counted a lot of energy; plugs count a few kWh.
            score += min(20, 5 * math.log10(max(value, 0) + 1))
            scored.append((score, entity_id))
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
    # The best comparison is the operator's own meter data (it is what the bill uses).
    op_imp, op_exp = await _operator_statistics(hass)
    if op_imp:
        out["compare_import"] = op_imp
        if op_exp:
            out["compare_export"] = op_exp
        return out
    # Otherwise an independent measurement: prefer a meter from another
    # integration (e.g. the inverter) over another device of the same one.
    main_platform = platform(main_imp)
    others = [e for e in imports if device(e) != main_dev]
    cmp_imp = next((e for e in others if platform(e) != main_platform), others[0] if others else None)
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
