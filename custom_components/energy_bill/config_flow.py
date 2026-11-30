"""Config and options flow for Energy Bill."""

from __future__ import annotations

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
    TextSelector,
    TextSelectorConfig,
)

from .const import (
    CONF_BILLING_DAY,
    CONF_CAPACITY_FEE,
    CONF_CAPACITY_TIER,
    CONF_CLAMP_NEGATIVE,
    CONF_COGENERATION,
    CONF_COMPARE_EXPORT,
    CONF_COMPARE_IMPORT,
    CONF_DEPOSIT_MULTIPLIER,
    CONF_EXCISE,
    CONF_EXPORT_ENTITY,
    CONF_IMPORT_ENTITY,
    CONF_INITIAL_BALANCE,
    CONF_METERING_RATIO,
    CONF_NETWORK_FIXED,
    CONF_OTHER_FIXED,
    CONF_OZE,
    CONF_PERIOD_MONTHS,
    CONF_PHASES,
    CONF_PRESET,
    CONF_QUALITY,
    CONF_RCE_ENTITY,
    CONF_REFUND_PCT,
    CONF_SALE_MODE,
    CONF_SCHEDULE,
    CONF_SCHEME,
    CONF_START_DATE,
    CONF_SUBSCRIPTION,
    CONF_TRADE_FEE,
    CONF_VAT,
    DEFAULT_BILLING_DAY,
    DEFAULT_DEPOSIT_MULTIPLIER,
    DEFAULT_VAT,
    DIST_PREFIX,
    DOMAIN,
    ENERGY_PREFIX,
    PERIOD_MONTH_OPTIONS,
)
from .detect import async_suggest
from .model import build_schedule, capacity_tier, period_months, phases, preset_defaults
from .settlement import SALE_RCE, SALE_RCEM, SCHEME_NET_BILLING, SCHEME_NET_METERING, SCHEME_NONE
from .zones import CAPACITY_TIERS, CUSTOM_PRESET, PRESETS, format_schedule, parse_schedule

CONF_NAME = "name"
DEFAULT_NAME = "Rachunek za prąd"

_ENERGY_SELECTOR = EntitySelector(EntitySelectorConfig(domain="sensor", device_class="energy"))
_PRESET_SAVED_KEYS = (CONF_PRESET, CONF_PHASES, CONF_PERIOD_MONTHS, CONF_CAPACITY_TIER)


def _money(unit: str, step: float | str = "any", maximum: float = 100000) -> NumberSelector:
    return NumberSelector(
        NumberSelectorConfig(min=0, max=maximum, step=step, mode=NumberSelectorMode.BOX, unit_of_measurement=unit)
    )


def _select(options: list[str] | list[SelectOptionDict], key: str | None = None) -> SelectSelector:
    config = SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
    if key:
        config["translation_key"] = key
    return SelectSelector(config)


def _opt(key: str, data: dict[str, Any]) -> vol.Optional:
    """Optional field whose current value is suggested (can be cleared)."""
    value = data.get(key)
    return vol.Optional(key, description={"suggested_value": value} if value not in (None, "") else None)


class _Steps:
    """Steps shared by the config flow and the options flow."""

    _data: dict[str, Any]
    _saved: dict[str, Any]

    def _finish(self) -> ConfigFlowResult:  # pragma: no cover - overridden
        raise NotImplementedError

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_IMPORT_ENTITY) == user_input.get(CONF_EXPORT_ENTITY):
                errors[CONF_EXPORT_ENTITY] = "same_entity"
            else:
                for key in (CONF_EXPORT_ENTITY, CONF_COMPARE_IMPORT, CONF_COMPARE_EXPORT):
                    self._data.pop(key, None)
                self._data.update(user_input)
                return await self.async_step_contract()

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
        imp = data.get(CONF_IMPORT_ENTITY)
        schema[vol.Required(CONF_IMPORT_ENTITY, description={"suggested_value": imp} if imp else None)] = _ENERGY_SELECTOR
        for key in (CONF_EXPORT_ENTITY, CONF_COMPARE_IMPORT, CONF_COMPARE_EXPORT):
            schema[_opt(key, data)] = _ENERGY_SELECTOR
        return self.async_show_form(step_id="meters", data_schema=vol.Schema(schema), errors=errors)  # type: ignore[attr-defined]

    async def async_step_contract(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            if not user_input.get(CONF_START_DATE):
                self._data.pop(CONF_START_DATE, None)
            self._data.update(user_input)
            if self._data[CONF_PRESET] == CUSTOM_PRESET:
                return await self.async_step_schedule()
            self._data.pop(CONF_SCHEDULE, None)
            return await self.async_step_prices()

        d = self._data
        presets = [SelectOptionDict(value=p.id, label=f"{p.operator}: {p.group}") for p in PRESETS.values()]
        presets.append(SelectOptionDict(value=CUSTOM_PRESET, label="Własny harmonogram stref"))
        schema = {
            vol.Required(CONF_PRESET, default=d.get(CONF_PRESET, "tauron_g13")): _select(presets),
            vol.Required(CONF_SCHEME, default=d.get(CONF_SCHEME, SCHEME_NET_BILLING)): _select(
                [SCHEME_NET_BILLING, SCHEME_NET_METERING, SCHEME_NONE], "scheme"
            ),
            vol.Required(CONF_BILLING_DAY, default=int(d.get(CONF_BILLING_DAY, DEFAULT_BILLING_DAY))): NumberSelector(
                NumberSelectorConfig(min=1, max=31, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(CONF_PERIOD_MONTHS, default=str(period_months(d))): _select(PERIOD_MONTH_OPTIONS, "period_months"),
            _opt(CONF_START_DATE, d): DateSelector(),
            vol.Required(CONF_PHASES, default=str(phases(d))): _select(["1", "3"], "phases"),
            vol.Required(CONF_CAPACITY_TIER, default=capacity_tier(d)): _select(list(CAPACITY_TIERS), "capacity_tier"),
            _opt(CONF_INITIAL_BALANCE, d): _money("zł / kWh"),
        }
        return self.async_show_form(step_id="contract", data_schema=vol.Schema(schema))  # type: ignore[attr-defined]

    async def async_step_schedule(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None:
            try:
                parse_schedule(user_input[CONF_SCHEDULE])
            except ValueError as err:
                errors[CONF_SCHEDULE] = "invalid_schedule"
                placeholders["error"] = str(err)
            else:
                self._data[CONF_SCHEDULE] = user_input[CONF_SCHEDULE]
                return await self.async_step_prices()
        default = self._data.get(CONF_SCHEDULE) or format_schedule(PRESETS["tauron_g13"].schedule)
        schema = {vol.Required(CONF_SCHEDULE, default=default): TextSelector(TextSelectorConfig(multiline=True))}
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="schedule", data_schema=vol.Schema(schema), errors=errors, description_placeholders=placeholders
        )

    async def async_step_prices(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        d = self._data
        schedule = build_schedule(d)
        if user_input is not None:
            for key in [k for k in d if k.startswith((ENERGY_PREFIX, DIST_PREFIX))]:
                d.pop(key)
            d.pop(CONF_RCE_ENTITY, None)  # optional: absent means it was cleared
            d.update(user_input)
            return self._finish()

        # Preset rates win when the preset (or what selects its rates) changed.
        defaults = preset_defaults(d.get(CONF_PRESET, CUSTOM_PRESET), phases(d), period_months(d), capacity_tier(d))
        preset_changed = any(d.get(k) != self._saved.get(k) for k in _PRESET_SAVED_KEYS)
        values = {**d, **defaults} if preset_changed else {**defaults, **d}

        def number(key: str, unit: str, default: float | None = None) -> tuple[Any, Any]:
            value = values.get(key, default)
            marker = vol.Required(key, default=value) if value is not None else vol.Required(key)
            return marker, _money(unit)

        schema: dict[Any, Any] = {}
        for zone in schedule.zones:
            schema.update([number(f"{ENERGY_PREFIX}{zone}", "zł/kWh")])
        schema.update([number(CONF_TRADE_FEE, "zł/mies.", 0.0)])
        for key in schedule.keys:
            schema.update([number(f"{DIST_PREFIX}{key}", "zł/kWh")])
        for key in (CONF_QUALITY, CONF_OZE, CONF_COGENERATION):
            schema.update([number(key, "zł/kWh", 0.0)])
        for key in (CONF_NETWORK_FIXED, CONF_SUBSCRIPTION, CONF_CAPACITY_FEE, CONF_OTHER_FIXED):
            schema.update([number(key, "zł/mies.", 0.0)])
        schema.update([number(CONF_EXCISE, "zł/kWh", 0.0)])
        schema[vol.Required(CONF_VAT, default=values.get(CONF_VAT, DEFAULT_VAT))] = NumberSelector(
            NumberSelectorConfig(min=0, max=1, step=0.01, mode=NumberSelectorMode.BOX)
        )

        scheme = d.get(CONF_SCHEME)
        if scheme == SCHEME_NET_BILLING:
            sale = values.get(CONF_SALE_MODE, SALE_RCE)
            schema[vol.Required(CONF_SALE_MODE, default=sale)] = _select([SALE_RCE, SALE_RCEM], "sale_mode")
            schema.update([number(CONF_DEPOSIT_MULTIPLIER, "×", DEFAULT_DEPOSIT_MULTIPLIER)])
            schema[vol.Required(CONF_CLAMP_NEGATIVE, default=values.get(CONF_CLAMP_NEGATIVE, True))] = BooleanSelector()
            schema.update([number(CONF_REFUND_PCT, "×", 0.3 if sale == SALE_RCE else 0.2)])
            schema[_opt(CONF_RCE_ENTITY, values)] = EntitySelector(EntitySelectorConfig(domain="sensor"))
        elif scheme == SCHEME_NET_METERING:
            ratio = str(values.get(CONF_METERING_RATIO, "0.8"))
            schema[vol.Required(CONF_METERING_RATIO, default=ratio)] = _select(["0.8", "0.7"], "metering_ratio")

        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="prices",
            data_schema=vol.Schema(schema),
            description_placeholders={"preset": d.get(CONF_PRESET, "")},
        )


class EnergyBillConfigFlow(_Steps, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data = {}
        self._saved = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_meters(user_input)

    def _finish(self) -> ConfigFlowResult:
        data = dict(self._data)
        title = data.pop(CONF_NAME, DEFAULT_NAME)
        return self.async_create_entry(title=title, data=data)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergyBillOptionsFlow()


class EnergyBillOptionsFlow(_Steps, OptionsFlow):
    def __init__(self) -> None:
        self._data = {}
        self._saved = {}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not self._saved:
            self._saved = {**self.config_entry.data, **self.config_entry.options}
            self._data = dict(self._saved)
        return await self.async_step_meters(user_input)

    def _finish(self) -> ConfigFlowResult:
        self.hass.config_entries.async_update_entry(self.config_entry, data=dict(self._data), options={})
        return self.async_create_entry(data={})
