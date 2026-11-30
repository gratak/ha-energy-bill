"""Constants for Energy Bill."""

from __future__ import annotations

DOMAIN = "energy_bill"
STORAGE_VERSION = 1

# Meters
CONF_IMPORT_ENTITY = "import_entity"
CONF_EXPORT_ENTITY = "export_entity"
CONF_COMPARE_IMPORT = "compare_import_entity"
CONF_COMPARE_EXPORT = "compare_export_entity"

# Contract
CONF_PRESET = "preset"
CONF_SCHEDULE = "schedule"
CONF_SCHEME = "scheme"
CONF_BILLING_DAY = "billing_day"
CONF_PERIOD_MONTHS = "period_months"
CONF_START_DATE = "start_date"
CONF_PHASES = "phases"
CONF_CAPACITY_TIER = "capacity_tier"
CONF_INITIAL_BALANCE = "initial_balance"

# Prices (net). Per-zone prices are stored flat as energy_<zone> / dist_<key>.
ENERGY_PREFIX = "energy_"
DIST_PREFIX = "dist_"
CONF_TRADE_FEE = "trade_fee"
CONF_QUALITY = "quality_fee"
CONF_OZE = "oze_fee"
CONF_COGENERATION = "cogeneration_fee"
CONF_NETWORK_FIXED = "network_fixed_fee"
CONF_SUBSCRIPTION = "subscription_fee"
CONF_CAPACITY_FEE = "capacity_fee"
CONF_OTHER_FIXED = "other_fixed_fee"
CONF_EXCISE = "excise"
CONF_VAT = "vat"

# Settlement
CONF_SALE_MODE = "sale_mode"
CONF_DEPOSIT_MULTIPLIER = "deposit_multiplier"
CONF_CLAMP_NEGATIVE = "clamp_negative"
CONF_REFUND_PCT = "refund_pct"
CONF_METERING_RATIO = "metering_ratio"
CONF_RCE_ENTITY = "rce_entity"

DEFAULT_VAT = 0.23
DEFAULT_DEPOSIT_MULTIPLIER = 1.23
DEFAULT_BILLING_DAY = 1
DEFAULT_PERIOD_MONTHS = 1
UPDATE_MINUTES = 15
HISTORY_MONTHS = 13  # how far back to bill when no start date is set

PERIOD_MONTH_OPTIONS = ["1", "2", "6", "12"]
