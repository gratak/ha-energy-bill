"""Turn the stored configuration into tariff/scheme objects (no HA imports)."""

from __future__ import annotations

import re
from typing import Any

from .const import (
    CONF_CLAMP_NEGATIVE,
    CONF_DEPOSIT_MULTIPLIER,
    CONF_EXTRA_VARIABLE,
    CONF_FIXED_MONTHLY,
    CONF_HOURLY_NETTING,
    CONF_METERING_RATIO,
    CONF_PERIOD_MONTHS,
    CONF_PRICES_GROSS,
    CONF_RCEM_VALUES,
    CONF_REFUND_PCT,
    CONF_SALE_MODE,
    CONF_SCHEME,
    CONF_VAT,
    CONF_ZONES,
    DEFAULT_DEPOSIT_MULTIPLIER,
    DEFAULT_VAT,
)
from .settlement import SALE_RCE, SALE_RCEM, SCHEME_NET_BILLING, Scheme, Tariff
from .zones import ZONE_DIST, ZONE_ENERGY, ZONE_ID, ZONE_NAME, schedule_from_zones


def _f(value: Any, default: float = 0.0) -> float:
    try:
        return float(value) if value not in (None, "") else default
    except (TypeError, ValueError):
        return default


_RCEM_LINE = re.compile(r"^\s*(?:(\d{4})[-./](\d{1,2})|(\d{1,2})[-./](\d{4}))(?:\s*[:=]\s*|\s+)(-?\d+(?:[.,]\d+)?)\s*$")


def parse_rcem_values(text: str | None) -> dict[str, float]:
    """Official RCEm per month from text such as "2026-10: 439,78" (one per line or ";").

    Values above 10 are taken as PLN/MWh (as PSE publishes them), others as
    PLN/kWh. Raises ValueError on a line it cannot read.
    """
    out: dict[str, float] = {}
    for raw in re.split(r"[\n;]+", text or ""):
        if not raw.strip():
            continue
        m = _RCEM_LINE.match(raw)
        if not m:
            raise ValueError(raw.strip())
        year, month = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        if not 1 <= int(month) <= 12:
            raise ValueError(raw.strip())
        value = float(m.group(5).replace(",", "."))
        out[f"{int(year):04d}-{int(month):02d}"] = value / 1000 if abs(value) > 10 else value
    return out


def rcem_values(conf: dict[str, Any]) -> dict[str, float]:
    try:
        return parse_rcem_values(conf.get(CONF_RCEM_VALUES))
    except ValueError:
        return {}


def metering_ratio(value: Any) -> float:
    """Net-metering ratio as a fraction; the options store it as a percentage ("80")."""
    ratio = _f(value, 0.8)
    return ratio / 100 if ratio > 1 else ratio


def zones(conf: dict[str, Any]) -> list[dict[str, Any]]:
    return list(conf.get(CONF_ZONES) or [])


def vat(conf: dict[str, Any]) -> float:
    """VAT to add on top of the entered prices (0 when they are already gross)."""
    if conf.get(CONF_PRICES_GROSS):
        return 0.0
    return _f(conf.get(CONF_VAT), DEFAULT_VAT)


def build_tariff(conf: dict[str, Any]) -> Tariff:
    zone_list = zones(conf)
    return Tariff(
        schedule=schedule_from_zones(zone_list),
        energy_price={str(z[ZONE_NAME]): _f(z.get(ZONE_ENERGY)) for z in zone_list},
        dist_price={str(z[ZONE_ID]): _f(z.get(ZONE_DIST)) for z in zone_list},
        dist_common=_f(conf.get(CONF_EXTRA_VARIABLE)),
        fixed_monthly=_f(conf.get(CONF_FIXED_MONTHLY)),
        vat=vat(conf),
    )


def build_scheme(conf: dict[str, Any]) -> Scheme:
    sale_mode = conf.get(CONF_SALE_MODE, SALE_RCE)
    if sale_mode not in (SALE_RCE, SALE_RCEM):
        sale_mode = SALE_RCE
    return Scheme(
        kind=conf.get(CONF_SCHEME, SCHEME_NET_BILLING),
        sale_mode=sale_mode,
        deposit_multiplier=_f(conf.get(CONF_DEPOSIT_MULTIPLIER), DEFAULT_DEPOSIT_MULTIPLIER),
        clamp_negative=bool(conf.get(CONF_CLAMP_NEGATIVE, True)),
        refund_pct=_f(conf.get(CONF_REFUND_PCT), 0.3 if sale_mode == SALE_RCE else 0.2),
        metering_ratio=metering_ratio(conf.get(CONF_METERING_RATIO)),
        hourly_netting=bool(conf.get(CONF_HOURLY_NETTING, True)),
    )


def period_months(conf: dict[str, Any]) -> int:
    return int(_f(conf.get(CONF_PERIOD_MONTHS), 1)) or 1
