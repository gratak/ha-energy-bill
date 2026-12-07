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
CONF_SCHEME = "scheme"
CONF_BILLING_DAY = "billing_day"
CONF_PERIOD_MONTHS = "period_months"
CONF_START_DATE = "start_date"
CONF_INITIAL_BALANCE = "initial_balance"

# Prices (entered by the user; nothing is prefilled)
CONF_ZONES = "zones"
CONF_PRICES_GROSS = "prices_gross"
CONF_VAT = "vat"
CONF_FIXED_MONTHLY = "fixed_monthly"
CONF_EXTRA_VARIABLE = "extra_variable"

# Settlement
CONF_SALE_MODE = "sale_mode"
CONF_DEPOSIT_MULTIPLIER = "deposit_multiplier"
CONF_CLAMP_NEGATIVE = "clamp_negative"
CONF_REFUND_PCT = "refund_pct"
CONF_METERING_RATIO = "metering_ratio"
CONF_RCE_ENTITY = "rce_entity"
CONF_RCEM_VALUES = "rcem_values"
CONF_HOURLY_NETTING = "hourly_netting"

# Forecast
CONF_PV_ENTITY = "pv_energy_entity"
CONF_PV_FORECAST = "pv_forecast_entries"

DEFAULT_VAT = 0.23
DEFAULT_DEPOSIT_MULTIPLIER = 1.23
DEFAULT_BILLING_DAY = 1
DEFAULT_PERIOD_MONTHS = 1
UPDATE_MINUTES = 15
HISTORY_MONTHS = 13  # how far back to bill when no start date is set

PERIOD_MONTH_OPTIONS = ["1", "2", "6", "12"]

FRONTEND_URL = "/energy_bill/energy-bill-card.js"
