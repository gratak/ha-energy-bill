"""Sensors of Energy Bill."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_COMPARE_IMPORT, CONF_SCHEME, DOMAIN
from .coordinator import BillData, EnergyBillCoordinator
from .model import build_scheme
from .settlement import SCHEME_NET_BILLING, SCHEME_NET_METERING, PeriodBill

PLN = "PLN"
PLN_KWH = "PLN/kWh"
HISTORY_LEN = 24


@dataclass(frozen=True, kw_only=True)
class BillSensorDescription(SensorEntityDescription):
    value: Callable[[BillData], Any]
    attrs: Callable[[BillData], dict[str, Any]] | None = None
    period_reset: bool = False  # state_class total with last_reset at period start
    schemes: tuple[str, ...] | None = None
    needs_compare: bool = False


def _cur(field: str) -> Callable[[BillData], Any]:
    def get(data: BillData) -> Any:
        bill = data.current
        return None if bill is None else round(getattr(bill, field), 2)

    return get


def _period_attrs(data: BillData) -> dict[str, Any]:
    bill = data.current
    if bill is None:
        return {}
    now = dt_util.now().date()
    return {
        "period": bill.period.label(),
        "period_start": bill.period.start.isoformat(),
        "period_end": bill.period.end.isoformat(),
        "days_elapsed": (now - bill.period.start).days,
        "days_total": bill.period.days,
    }


def _forecast_value(data: BillData) -> float | None:
    bill = data.forecast or data.current
    return None if bill is None else round(bill.to_pay, 2)


def _forecast_attrs(data: BillData) -> dict[str, Any]:
    attrs = _period_attrs(data)
    if data.forecast:
        attrs["forecast"] = data.forecast.as_dict()
        if data.forecast.to_pay_low is not None:
            attrs["range_low"] = round(data.forecast.to_pay_low, 2)
            attrs["range_high"] = round(data.forecast.to_pay_high, 2)
        attrs["forecast_method"] = data.forecast.forecast_method
        attrs["pv_forecast_kwh"] = round(data.forecast.pv_forecast_kwh, 2)
    if data.current:
        attrs["so_far"] = data.current.as_dict()
    if data.rce_missing_days:
        attrs["rce_missing_days"] = data.rce_missing_days
    return attrs


def _so_far_attrs(data: BillData) -> dict[str, Any]:
    attrs = _period_attrs(data)
    if data.current:
        attrs.update(data.current.as_dict())
    return attrs


def _previous_value(data: BillData) -> float | None:
    bill = data.previous
    return None if bill is None else round(bill.to_pay, 2)


def _previous_attrs(data: BillData) -> dict[str, Any]:
    attrs: dict[str, Any] = {}
    if data.previous:
        attrs.update(data.previous.as_dict())
    attrs["history"] = [_compact(b) for b in data.bills[-HISTORY_LEN:]]
    return attrs


def _compact(bill: PeriodBill) -> dict[str, Any]:
    d = bill.as_dict()
    keys = ("period", "label", "complete", "imp_kwh", "exp_kwh", "energy", "distribution", "fixed",
            "export_value", "deposit_used", "offset_kwh", "carry_balance", "balance", "to_pay")
    return {k: d[k] for k in keys}


def _sale_attrs(data: BillData) -> dict[str, Any]:
    attrs = _period_attrs(data)
    bill = data.current
    if bill is not None:
        attrs["sold_kwh"] = round(bill.sale_kwh, 3)
        attrs["period_avg_price"] = None if bill.rce_avg_price is None else round(bill.rce_avg_price, 4)
        attrs["timing_gain"] = round(bill.sale_bonus, 2)
        attrs["best_hours"] = bill.best_sales
    return attrs


def _imp_attrs(data: BillData) -> dict[str, Any]:
    attrs = _period_attrs(data)
    if data.current:
        attrs["by_zone"] = {z: round(v, 3) for z, v in data.current.imp_by_zone.items()}
    return attrs


def _compare_value(data: BillData) -> float | None:
    bill = data.current
    other = data.compare.get(bill.period.key) if bill else None
    if other is None:
        return None
    return round(other["main_imp_kwh"] - other["imp_kwh"], 3)


def _compare_attrs(data: BillData) -> dict[str, Any]:
    """Main vs comparison meter per period, both summed over the same hours."""
    rows = []
    for bill in data.bills[-HISTORY_LEN:]:
        other = data.compare.get(bill.period.key)
        if other is None:
            continue
        row = {
            "period": bill.period.key,
            "until": other["until"],
            "imp_kwh": round(other["main_imp_kwh"], 3),
            "imp_kwh_compare": round(other["imp_kwh"], 3),
            "exp_kwh": round(other["main_exp_kwh"], 3),
            "exp_kwh_compare": round(other["exp_kwh"], 3),
        }
        if other["imp_kwh"]:
            row["imp_diff_pct"] = round((other["main_imp_kwh"] / other["imp_kwh"] - 1) * 100, 2)
        if other["exp_kwh"]:
            row["exp_diff_pct"] = round((other["main_exp_kwh"] / other["exp_kwh"] - 1) * 100, 2)
        rows.append(row)
    attrs: dict[str, Any] = {"periods": rows}
    if rows and data.current and rows[-1]["period"] == data.current.period.key:
        attrs["compared_until"] = rows[-1]["until"]
        attrs["exp_diff_kwh"] = round(rows[-1]["exp_kwh"] - rows[-1]["exp_kwh_compare"], 3)
    return attrs


def _carry_value(data: BillData) -> float | None:
    bills = data.bills
    return None if not bills else round(bills[-1].carry_balance, 2)


DESCRIPTIONS: tuple[BillSensorDescription, ...] = (
    BillSensorDescription(
        key="forecast_to_pay",
        translation_key="forecast_to_pay",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_forecast_value,
        attrs=_forecast_attrs,
    ),
    BillSensorDescription(
        key="to_pay_so_far",
        translation_key="to_pay_so_far",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("to_pay"),
        attrs=_so_far_attrs,
        period_reset=True,
    ),
    BillSensorDescription(
        key="energy_cost",
        translation_key="energy_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("energy"),
        attrs=_period_attrs,
        period_reset=True,
    ),
    BillSensorDescription(
        key="distribution_cost",
        translation_key="distribution_cost",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("distribution"),
        attrs=_period_attrs,
        period_reset=True,
    ),
    BillSensorDescription(
        key="fixed_charges",
        translation_key="fixed_charges",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("fixed"),
        attrs=_period_attrs,
        period_reset=True,
    ),
    BillSensorDescription(
        key="grid_import",
        translation_key="grid_import",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=_cur("imp_kwh"),
        attrs=_imp_attrs,
        period_reset=True,
    ),
    BillSensorDescription(
        key="grid_export",
        translation_key="grid_export",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=_cur("exp_kwh"),
        attrs=_period_attrs,
        period_reset=True,
        schemes=(SCHEME_NET_BILLING, SCHEME_NET_METERING),
    ),
    BillSensorDescription(
        key="export_value",
        translation_key="export_value",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("export_value"),
        attrs=_period_attrs,
        period_reset=True,
        schemes=(SCHEME_NET_BILLING,),
    ),
    BillSensorDescription(
        key="sale_avg_price",
        translation_key="sale_avg_price",
        native_unit_of_measurement=PLN_KWH,
        suggested_display_precision=4,
        value=lambda d: None if d.current is None or d.current.sale_avg_price is None else round(d.current.sale_avg_price, 4),
        attrs=_sale_attrs,
        schemes=(SCHEME_NET_BILLING,),
    ),
    BillSensorDescription(
        key="deposit_balance",
        translation_key="deposit_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_carry_value,
        schemes=(SCHEME_NET_BILLING,),
    ),
    BillSensorDescription(
        key="offset_energy",
        translation_key="offset_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=_cur("offset_kwh"),
        attrs=_period_attrs,
        period_reset=True,
        schemes=(SCHEME_NET_METERING,),
    ),
    BillSensorDescription(
        key="energy_bank",
        translation_key="energy_bank",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=_carry_value,
        schemes=(SCHEME_NET_METERING,),
    ),
    BillSensorDescription(
        key="period_balance",
        translation_key="period_balance",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_cur("balance"),
        attrs=_period_attrs,
        schemes=(SCHEME_NET_BILLING, SCHEME_NET_METERING),
    ),
    BillSensorDescription(
        key="previous_to_pay",
        translation_key="previous_to_pay",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=PLN,
        suggested_display_precision=2,
        value=_previous_value,
        attrs=_previous_attrs,
    ),
    BillSensorDescription(
        key="meter_difference",
        translation_key="meter_difference",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value=_compare_value,
        attrs=_compare_attrs,
        needs_compare=True,
    ),
    BillSensorDescription(
        key="tariff_zone",
        translation_key="tariff_zone",
        value=lambda d: d.zone_now.zone if d.zone_now else None,
        attrs=lambda d: {"price_key": d.zone_now.key} if d.zone_now else {},
    ),
    BillSensorDescription(
        key="buy_price",
        translation_key="buy_price",
        native_unit_of_measurement=PLN_KWH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value=lambda d: None if d.buy_price_now is None else round(d.buy_price_now, 4),
    ),
    BillSensorDescription(
        key="sell_price",
        translation_key="sell_price",
        native_unit_of_measurement=PLN_KWH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=4,
        value=lambda d: None if d.sell_price_now is None else round(d.sell_price_now, 4),
        schemes=(SCHEME_NET_BILLING,),
    ),
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: EnergyBillCoordinator = entry.runtime_data
    conf = coordinator.conf
    scheme = build_scheme(conf).kind
    async_add_entities(
        EnergyBillSensor(coordinator, entry, d)
        for d in DESCRIPTIONS
        if (d.schemes is None or scheme in d.schemes) and (not d.needs_compare or conf.get(CONF_COMPARE_IMPORT))
    )


class EnergyBillSensor(CoordinatorEntity[EnergyBillCoordinator], SensorEntity):
    entity_description: BillSensorDescription
    _attr_has_entity_name = True

    def __init__(self, coordinator: EnergyBillCoordinator, entry: ConfigEntry, description: BillSensorDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        if description.period_reset:
            self._attr_state_class = SensorStateClass.TOTAL
        elif description.device_class == SensorDeviceClass.MONETARY:
            self._attr_state_class = SensorStateClass.TOTAL
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="Energy Bill",
            model="Symulacja rachunku",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value(self.coordinator.data)

    @property
    def last_reset(self) -> datetime | None:
        if not self.entity_description.period_reset or self.coordinator.data is None:
            return None
        bill = self.coordinator.data.current
        if bill is None:
            return None
        return dt_util.start_of_local_day(bill.period.start)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.coordinator.data is None or self.entity_description.attrs is None:
            return None
        attrs = self.entity_description.attrs(self.coordinator.data)
        if self.entity_description.key == "forecast_to_pay":
            # Lets the Lovelace card find its config entry.
            attrs["entry_id"] = self.coordinator.entry.entry_id
            attrs["scheme"] = self.coordinator.conf.get(CONF_SCHEME)
        return attrs
