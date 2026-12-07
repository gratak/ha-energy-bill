"""Config and options flow for Energy Bill.

Nothing about tariffs is prefilled: the user enters price zones (name,
prices, months, kind of day, hours), fixed monthly charges and the
settlement scheme. Legal constants (VAT 23 %, deposit ×1.23, 0.8/0.7 ratio)
are the only defaults.
"""

from __future__ import annotations

import secrets
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    DateSelector,
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    StatisticSelector,
    StatisticSelectorConfig,
    TextSelector,
    TextSelectorConfig,
)

from .const import (
    CONF_BILLING_DAY,
    CONF_CLAMP_NEGATIVE,
    CONF_COMPARE_EXPORT,
    CONF_COMPARE_IMPORT,
    CONF_DEPOSIT_MULTIPLIER,
    CONF_EXPORT_ENTITY,
    CONF_EXTRA_VARIABLE,
    CONF_FIXED_MONTHLY,
    CONF_HOURLY_NETTING,
    CONF_IMPORT_ENTITY,
    CONF_INITIAL_BALANCE,
    CONF_METERING_RATIO,
    CONF_PERIOD_MONTHS,
    CONF_PRICES_GROSS,
    CONF_PV_ENTITY,
    CONF_PV_FORECAST,
    CONF_RCE_ENTITY,
    CONF_RCEM_VALUES,
    CONF_REFUND_PCT,
    CONF_SALE_MODE,
    CONF_SCHEME,
    CONF_START_DATE,
    CONF_VAT,
    CONF_ZONES,
    DEFAULT_BILLING_DAY,
    DEFAULT_DEPOSIT_MULTIPLIER,
    DEFAULT_VAT,
    DOMAIN,
    PERIOD_MONTH_OPTIONS,
)
from .detect import async_suggest, async_suggest_solar
from .model import metering_ratio, parse_rcem_values, period_months
from .pv import async_forecast_entries
from .settlement import SALE_RCE, SALE_RCEM, SCHEME_NET_BILLING, SCHEME_NET_METERING, SCHEME_NONE
from .zones import (
    DAY_KINDS,
    DAYS_ALL,
    ZONE_DAYS,
    ZONE_DIST,
    ZONE_ENERGY,
    ZONE_HOURS,
    ZONE_ID,
    ZONE_MONTHS,
    ZONE_NAME,
    describe_zone,
    parse_windows,
    schedule_from_zones,
)

CONF_NAME = "name"
CONF_ZONE = "zone"
DEFAULT_NAME = "Rachunek za prąd"
ALL_MONTHS = [str(m) for m in range(1, 13)]

_ENERGY_SELECTOR = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="energy"))
# The comparison meter may be any statistic, e.g. the operator's data imported
# by another integration (Tauron AMIplus: "tauron_amiplus:<meter>_netto").
_STATISTIC_SELECTOR = StatisticSelector(StatisticSelectorConfig())


def _number(unit: str | None = None, maximum: float = 100000, step: float | str = "any") -> NumberSelector:
    config = NumberSelectorConfig(min=0, max=maximum, step=step, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _select(options: list[str] | list[SelectOptionDict], key: str | None = None, multiple: bool = False) -> SelectSelector:
    config = SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN, multiple=multiple)
    if key:
        config["translation_key"] = key
    return SelectSelector(config)


def _suggested(key: str, data: dict[str, Any], required: bool = False) -> vol.Marker:
    """Field showing the current value (if any) without forcing a default."""
    value = data.get(key)
    description = {"suggested_value": value} if value not in (None, "") else None
    return vol.Required(key, description=description) if required else vol.Optional(key, description=description)


def _zones_text(zones: list[dict[str, Any]]) -> str:
    if not zones:
        return "_Brak przedziałów. Dodaj pierwszy._"
    lines = []
    for zone in zones:
        lines.append(
            f"- **{zone[ZONE_NAME]}**: energia {float(zone[ZONE_ENERGY]):.4f} + dystrybucja "
            f"{float(zone[ZONE_DIST]):.4f} zł/kWh · {describe_zone(zone)}"
        )
    return "\n".join(lines)


class _Steps:
    """Steps shared by the config flow and the options flow."""

    _data: dict[str, Any]
    _warning: str
    _editing: str | None

    def _after(self, step: str) -> Any:  # pragma: no cover - overridden
        raise NotImplementedError

    def _zones(self) -> list[dict[str, Any]]:
        return list(self._data.get(CONF_ZONES) or [])

    def _zones_problem(self) -> str:
        zones = self._zones()
        if not zones:
            return "Dodaj co najmniej jeden przedział."
        gaps = schedule_from_zones(zones).gaps()
        if gaps:
            return "Te godziny nie należą do żadnego przedziału:\n" + "\n".join(f"- {g}" for g in gaps)
        return ""

    # -- meters ----------------------------------------------------------

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_IMPORT_ENTITY) == user_input.get(CONF_EXPORT_ENTITY):
                errors[CONF_EXPORT_ENTITY] = "same_entity"
            else:
                for key in (CONF_EXPORT_ENTITY, CONF_COMPARE_IMPORT, CONF_COMPARE_EXPORT):
                    self._data.pop(key, None)
                self._data.update(user_input)
                return await self._after("meters")

        data = self._data
        if not data.get(CONF_IMPORT_ENTITY):
            suggested = await async_suggest(self.hass)  # type: ignore[attr-defined]
            data = {
                **data,
                CONF_IMPORT_ENTITY: suggested.get("import"),
                CONF_EXPORT_ENTITY: suggested.get("export"),
                CONF_COMPARE_IMPORT: suggested.get("compare_import"),
                CONF_COMPARE_EXPORT: suggested.get("compare_export"),
            }
        schema: dict[Any, Any] = {}
        if isinstance(self, ConfigFlow):
            schema[vol.Required(CONF_NAME, default=data.get(CONF_NAME, DEFAULT_NAME))] = str
        schema[_suggested(CONF_IMPORT_ENTITY, data, required=True)] = _ENERGY_SELECTOR
        schema[_suggested(CONF_EXPORT_ENTITY, data)] = _ENERGY_SELECTOR
        for key in (CONF_COMPARE_IMPORT, CONF_COMPARE_EXPORT):
            schema[_suggested(key, data)] = _STATISTIC_SELECTOR
        return self.async_show_form(step_id="meters", data_schema=vol.Schema(schema), errors=errors)  # type: ignore[attr-defined]

    # -- contract and fixed charges -------------------------------------

    async def async_step_contract(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            for key in (CONF_START_DATE, CONF_INITIAL_BALANCE, CONF_EXTRA_VARIABLE):
                self._data.pop(key, None)
            self._data.update(user_input)
            return await self._after("contract")

        d = self._data
        schema = {
            vol.Required(CONF_SCHEME, default=d.get(CONF_SCHEME, SCHEME_NET_BILLING)): _select(
                [SCHEME_NET_BILLING, SCHEME_NET_METERING, SCHEME_NONE], "scheme"
            ),
            vol.Required(CONF_BILLING_DAY, default=int(d.get(CONF_BILLING_DAY, DEFAULT_BILLING_DAY))): _number(
                maximum=31, step=1
            ),
            vol.Required(CONF_PERIOD_MONTHS, default=str(period_months(d))): _select(PERIOD_MONTH_OPTIONS, "period_months"),
            _suggested(CONF_START_DATE, d): DateSelector(),
            vol.Required(CONF_PRICES_GROSS, default=bool(d.get(CONF_PRICES_GROSS, False))): BooleanSelector(),
            vol.Required(CONF_VAT, default=float(d.get(CONF_VAT, DEFAULT_VAT))): _number(maximum=1, step=0.01),
            _suggested(CONF_FIXED_MONTHLY, d, required=True): _number("zł/mies."),
            _suggested(CONF_EXTRA_VARIABLE, d): _number("zł/kWh"),
            _suggested(CONF_INITIAL_BALANCE, d): _number("zł / kWh"),
        }
        return self.async_show_form(step_id="contract", data_schema=vol.Schema(schema))  # type: ignore[attr-defined]

    # -- settlement of exported energy ---------------------------------

    async def async_step_settlement(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                parse_rcem_values(user_input.get(CONF_RCEM_VALUES))
            except ValueError:
                errors[CONF_RCEM_VALUES] = "invalid_rcem"
            else:
                for key in (CONF_RCE_ENTITY, CONF_RCEM_VALUES):
                    self._data.pop(key, None)
                self._data.update(user_input)
                return await self._after("settlement")

        d = {**self._data, **(user_input or {})}
        schema: dict[Any, Any] = {
            vol.Required(CONF_HOURLY_NETTING, default=bool(d.get(CONF_HOURLY_NETTING, True))): BooleanSelector()
        }
        if d.get(CONF_SCHEME) == SCHEME_NET_METERING:
            # Stored as a percentage ("80"); translation keys cannot contain dots.
            ratio = str(round(metering_ratio(d.get(CONF_METERING_RATIO)) * 100))
            schema[vol.Required(CONF_METERING_RATIO, default=ratio)] = _select(["80", "70"], "metering_ratio")
        else:
            sale = d.get(CONF_SALE_MODE, SALE_RCE)
            schema.update(
                {
                    vol.Required(CONF_SALE_MODE, default=sale): _select([SALE_RCE, SALE_RCEM], "sale_mode"),
                    vol.Required(
                        CONF_DEPOSIT_MULTIPLIER, default=float(d.get(CONF_DEPOSIT_MULTIPLIER, DEFAULT_DEPOSIT_MULTIPLIER))
                    ): _number("×", maximum=10),
                    vol.Required(CONF_CLAMP_NEGATIVE, default=bool(d.get(CONF_CLAMP_NEGATIVE, True))): BooleanSelector(),
                    vol.Required(
                        CONF_REFUND_PCT, default=float(d.get(CONF_REFUND_PCT, 0.3 if sale == SALE_RCE else 0.2))
                    ): _number("×", maximum=1, step=0.05),
                    _suggested(CONF_RCE_ENTITY, d): EntitySelector(EntitySelectorConfig(domain="sensor")),
                    _suggested(CONF_RCEM_VALUES, d): TextSelector(TextSelectorConfig(multiline=True)),
                }
            )
        return self.async_show_form(step_id="settlement", data_schema=vol.Schema(schema), errors=errors)  # type: ignore[attr-defined]

    # -- forecast: PV production and its forecast -----------------------

    async def async_step_forecast(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entries = await async_forecast_entries(self.hass)  # type: ignore[attr-defined]
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_PV_FORECAST) and not user_input.get(CONF_PV_ENTITY):
                errors[CONF_PV_ENTITY] = "pv_entity_required"
            else:
                for key in (CONF_PV_ENTITY, CONF_PV_FORECAST):
                    self._data.pop(key, None)
                self._data.update({k: v for k, v in user_input.items() if v})
                return await self._after("forecast")

        d = dict(user_input or self._data)
        # Suggest from the Energy Dashboard only when setting up, never in the
        # options (a meter removed on purpose would come back).
        if isinstance(self, ConfigFlow) and user_input is None and CONF_PV_ENTITY not in self._data:
            suggested = await async_suggest_solar(self.hass)  # type: ignore[attr-defined]
            d.setdefault(CONF_PV_ENTITY, suggested.get("pv"))
            d.setdefault(CONF_PV_FORECAST, suggested.get("forecast"))
        known = {e for e, _ in entries}
        schema: dict[Any, Any] = {_suggested(CONF_PV_ENTITY, d): _ENERGY_SELECTOR}
        if entries:
            current = [e for e in (d.get(CONF_PV_FORECAST) or []) if e in known]
            schema[vol.Optional(CONF_PV_FORECAST, default=current)] = _select(
                [SelectOptionDict(value=e, label=title) for e, title in entries], multiple=True
            )
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="forecast",
            data_schema=vol.Schema(schema),
            errors=errors,
            description_placeholders={
                "sources": ", ".join(t for _, t in entries) if entries else "brak (zainstaluj np. Forecast.Solar)"
            },
        )

    # -- price zones -----------------------------------------------------

    async def async_step_zones(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        options = ["zone_add"]
        if self._zones():
            options += ["zone_edit", "zone_delete"]
        options.append("zones_done")
        warning, self._warning = self._warning, ""
        return self.async_show_menu(  # type: ignore[attr-defined]
            step_id="zones",
            menu_options=options,
            description_placeholders={"zones": _zones_text(self._zones()), "warning": warning},
        )

    async def async_step_zone_add(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._editing = None
        return await self.async_step_zone(None)

    async def async_step_zone_edit(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        zones = self._zones()
        if user_input is not None:
            self._editing = user_input[CONF_ZONE]
            return await self.async_step_zone(None)
        options = [SelectOptionDict(value=z[ZONE_ID], label=z[ZONE_NAME]) for z in zones]
        schema = {vol.Required(CONF_ZONE, default=zones[0][ZONE_ID]): _select(options)}
        return self.async_show_form(step_id="zone_edit", data_schema=vol.Schema(schema))  # type: ignore[attr-defined]

    async def async_step_zone_delete(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        zones = self._zones()
        if user_input is not None:
            drop = set(user_input.get(CONF_ZONE) or [])
            self._data[CONF_ZONES] = [z for z in zones if z[ZONE_ID] not in drop]
            return await self.async_step_zones()
        options = [SelectOptionDict(value=z[ZONE_ID], label=z[ZONE_NAME]) for z in zones]
        schema = {vol.Optional(CONF_ZONE, default=[]): _select(options, multiple=True)}
        return self.async_show_form(step_id="zone_delete", data_schema=vol.Schema(schema))  # type: ignore[attr-defined]

    async def async_step_zone(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        zones = self._zones()
        current = next((z for z in zones if z[ZONE_ID] == self._editing), None)
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[ZONE_NAME].strip()
            if not name:
                errors[ZONE_NAME] = "name_required"
            elif any(z[ZONE_NAME].casefold() == name.casefold() and z is not current for z in zones):
                errors[ZONE_NAME] = "name_taken"
            try:
                parse_windows(user_input.get(ZONE_HOURS))
            except ValueError:
                errors[ZONE_HOURS] = "invalid_hours"
            if not user_input.get(ZONE_MONTHS):
                errors[ZONE_MONTHS] = "months_required"
            if not errors:
                zone = {
                    ZONE_ID: current[ZONE_ID] if current else f"z{secrets.token_hex(3)}",
                    ZONE_NAME: name,
                    ZONE_ENERGY: float(user_input[ZONE_ENERGY]),
                    ZONE_DIST: float(user_input[ZONE_DIST]),
                    ZONE_MONTHS: sorted(int(m) for m in user_input[ZONE_MONTHS]),
                    ZONE_DAYS: user_input.get(ZONE_DAYS, DAYS_ALL),
                    ZONE_HOURS: (user_input.get(ZONE_HOURS) or "").strip(),
                }
                if current:
                    zones[zones.index(current)] = zone
                else:
                    zones.append(zone)
                self._data[CONF_ZONES] = zones
                return await self.async_step_zones()

        d = dict(user_input or current or {})
        months = [str(m) for m in d.get(ZONE_MONTHS, ALL_MONTHS)]
        schema = {
            _suggested(ZONE_NAME, d, required=True): TextSelector(),
            _suggested(ZONE_ENERGY, d, required=True): _number("zł/kWh"),
            _suggested(ZONE_DIST, d, required=True): _number("zł/kWh"),
            vol.Required(ZONE_MONTHS, default=months): _select(ALL_MONTHS, "months", multiple=True),
            vol.Required(ZONE_DAYS, default=d.get(ZONE_DAYS, DAYS_ALL)): _select(list(DAY_KINDS), "days"),
            _suggested(ZONE_HOURS, d): TextSelector(),
        }
        return self.async_show_form(step_id="zone", data_schema=vol.Schema(schema), errors=errors)  # type: ignore[attr-defined]

    async def async_step_zones_done(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        problem = self._zones_problem()
        if problem and isinstance(self, ConfigFlow):
            self._warning = f"⚠️ {problem}"
            return await self.async_step_zones()
        return await self._after("zones")


class EnergyBillConfigFlow(_Steps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data = {}
        self._warning = ""
        self._editing = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_meters(user_input)

    async def _after(self, step: str) -> ConfigFlowResult:
        if step == "meters":
            return await self.async_step_contract()
        if step == "contract":
            if self._data.get(CONF_SCHEME) == SCHEME_NONE:
                return await self.async_step_forecast()
            return await self.async_step_settlement()
        if step == "settlement":
            return await self.async_step_forecast()
        if step == "forecast":
            return await self.async_step_zones()
        data = dict(self._data)
        title = data.pop(CONF_NAME, DEFAULT_NAME)
        return self.async_create_entry(title=title, data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergyBillOptionsFlow()


class EnergyBillOptionsFlow(_Steps, OptionsFlow):
    """Options: a menu of sections; each section returns to the menu."""

    def __init__(self) -> None:
        self._data = {}
        self._warning = ""
        self._editing = None
        self._loaded = False

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self._loaded:
            self._data = {**self.config_entry.data, **self.config_entry.options}
            self._loaded = True
        options = ["meters", "contract"]
        if self._data.get(CONF_SCHEME) != SCHEME_NONE:
            options.append("settlement")
        options += ["zones", "forecast", "save"]
        warning, self._warning = self._warning, ""
        return self.async_show_menu(
            step_id="init",
            menu_options=options,
            description_placeholders={"zones": _zones_text(self._zones()), "warning": warning},
        )

    async def _after(self, step: str) -> ConfigFlowResult:
        return await self.async_step_init()

    async def async_step_save(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        problem = self._zones_problem()
        if problem:
            self._warning = f"⚠️ {problem}"
            return await self.async_step_init()
        self.hass.config_entries.async_update_entry(self.config_entry, data=dict(self._data), options={})
        return self.async_create_entry(data={})
