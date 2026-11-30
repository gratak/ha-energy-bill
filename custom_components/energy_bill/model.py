"""Turn the stored configuration into tariff/scheme objects (no HA imports)."""

from __future__ import annotations

from typing import Any

from .const import (
    CONF_CAPACITY_FEE,
    CONF_CAPACITY_TIER,
    CONF_CLAMP_NEGATIVE,
    CONF_COGENERATION,
    CONF_DEPOSIT_MULTIPLIER,
    CONF_EXCISE,
    CONF_METERING_RATIO,
    CONF_NETWORK_FIXED,
    CONF_OTHER_FIXED,
    CONF_OZE,
    CONF_PERIOD_MONTHS,
    CONF_PHASES,
    CONF_PRESET,
    CONF_QUALITY,
    CONF_REFUND_PCT,
    CONF_SALE_MODE,
    CONF_SCHEDULE,
    CONF_SCHEME,
    CONF_SUBSCRIPTION,
    CONF_TRADE_FEE,
    CONF_VAT,
    DEFAULT_DEPOSIT_MULTIPLIER,
    DEFAULT_VAT,
    DIST_PREFIX,
    ENERGY_PREFIX,
)
from .settlement import SALE_RCE, SALE_RCEM, SCHEME_NET_BILLING, Scheme, Tariff
from .zones import CAPACITY_TIERS, CUSTOM_PRESET, PRESETS, Schedule, parse_schedule

FIXED_KEYS = (CONF_TRADE_FEE, CONF_NETWORK_FIXED, CONF_SUBSCRIPTION, CONF_CAPACITY_FEE, CONF_OTHER_FIXED)


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


def schedule_text(conf: dict[str, Any]) -> str:
    preset = conf.get(CONF_PRESET)
    if preset in PRESETS and not conf.get(CONF_SCHEDULE):
        return PRESETS[preset].schedule_text
    return conf.get(CONF_SCHEDULE) or "calodobowa: *"


def build_schedule(conf: dict[str, Any]) -> Schedule:
    return parse_schedule(schedule_text(conf))


def preset_defaults(preset_id: str, phases: int, period_months: int, capacity_tier: str | None) -> dict[str, float]:
    """Net distribution rates a preset fills in, as flat config keys."""
    preset = PRESETS.get(preset_id)
    if preset is None or preset_id == CUSTOM_PRESET:
        return {}
    out: dict[str, float] = {f"{DIST_PREFIX}{k}": v for k, v in preset.dist_rates.items()}
    out[CONF_QUALITY] = preset.quality
    out[CONF_OZE] = preset.oze
    out[CONF_COGENERATION] = preset.cogeneration
    if preset.network_fixed:
        out[CONF_NETWORK_FIXED] = preset.network_fixed.get(phases, preset.network_fixed.get(3, 0.0))
    if preset.subscription:
        out[CONF_SUBSCRIPTION] = preset.subscription.get(period_months, preset.subscription.get(1, 0.0))
    if preset.capacity and capacity_tier in CAPACITY_TIERS:
        out[CONF_CAPACITY_FEE] = preset.capacity[CAPACITY_TIERS.index(capacity_tier)]
    return out


def build_tariff(conf: dict[str, Any]) -> Tariff:
    schedule = build_schedule(conf)
    return Tariff(
        schedule=schedule,
        energy_price={z: _f(conf.get(f"{ENERGY_PREFIX}{z}")) for z in schedule.zones},
        dist_price={k: _f(conf.get(f"{DIST_PREFIX}{k}")) for k in schedule.keys},
        dist_common=_f(conf.get(CONF_QUALITY)) + _f(conf.get(CONF_OZE)) + _f(conf.get(CONF_COGENERATION)),
        excise=_f(conf.get(CONF_EXCISE)),
        fixed_monthly=sum(_f(conf.get(k)) for k in FIXED_KEYS),
        vat=_f(conf.get(CONF_VAT), DEFAULT_VAT),
    )


def build_scheme(conf: dict[str, Any]) -> Scheme:
    sale_mode = conf.get(CONF_SALE_MODE, SALE_RCE)
    return Scheme(
        kind=conf.get(CONF_SCHEME, SCHEME_NET_BILLING),
        sale_mode=sale_mode if sale_mode in (SALE_RCE, SALE_RCEM) else SALE_RCE,
        deposit_multiplier=_f(conf.get(CONF_DEPOSIT_MULTIPLIER), DEFAULT_DEPOSIT_MULTIPLIER),
        clamp_negative=bool(conf.get(CONF_CLAMP_NEGATIVE, True)),
        refund_pct=_f(conf.get(CONF_REFUND_PCT), 0.3 if sale_mode == SALE_RCE else 0.2),
        metering_ratio=_f(conf.get(CONF_METERING_RATIO), 0.8),
    )


def period_months(conf: dict[str, Any]) -> int:
    return int(_f(conf.get(CONF_PERIOD_MONTHS), 1)) or 1


def phases(conf: dict[str, Any]) -> int:
    return int(_f(conf.get(CONF_PHASES), 3)) or 3


def capacity_tier(conf: dict[str, Any]) -> str:
    tier = conf.get(CONF_CAPACITY_TIER)
    return tier if tier in CAPACITY_TIERS else CAPACITY_TIERS[-1]
