"""Constants for the Samsung ARTIK AC Local integration."""

from __future__ import annotations

DOMAIN = "samsung_artik_ac"
NAME = "Samsung ARTIK AC Local"
VERSION = "0.1.0"

# Public Samsung AC14K_M bundle used only to bootstrap the owner UUID from
# /oic/sec/doxm and to sign a per-install ECDSA leaf.  It is fetched at
# provisioning time, never committed to this repository.
BUNDLE_URL = (
    "https://raw.githubusercontent.com/brayStorm/samsung-appliance-token/main/cert.pem"
)
# Pinned identity of the AC14K_M signing certificate (SHA-256 fingerprint of
# the DER certificate, lowercase hex).  Pinning the certificate rather than
# the bundle file allows PEM formatting/line-ending changes without weakening
# the trust decision.
AC14K_M_FINGERPRINT = "6ab4638ff5eb3c4fa46f620bfd727eda294652b5bca817a1c9509878d543dfe8"

CONF_HOST = "host"
CONF_NAME = "name"
CONF_REPROVISION = "reprovision"
CONF_DI = "di"
CONF_MODEL = "model"
CONF_SERIAL = "serial"
CONF_SW_VERSION = "sw_version"
CONF_LEAF_CERT_PEM = "leaf_cert_pem"
CONF_LEAF_KEY_PEM = "leaf_key_pem"
DEFAULT_POLL_INTERVAL = 20
SLOW_INTERVAL = 60

# Device <-> Home Assistant mappings.
HA_MODES = ("off", "cool", "dry", "fan_only", "auto", "heat")
DEVICE_MODE_TO_HA = {
    "Cool": "cool",
    "Dry": "dry",
    "Wind": "fan_only",
    "Fan": "fan_only",
    "Auto": "auto",
    "Heat": "heat",
}
HA_MODE_TO_DEVICE = {
    "cool": "Cool",
    "dry": "Dry",
    "fan_only": "Wind",
    "auto": "Auto",
    "heat": "Heat",
}

HA_FAN_MODES = ("auto", "low", "medium", "high", "turbo")
DEVICE_FAN_CODE = {
    "auto": "0",
    "low": "1",
    "medium": "2",
    "high": "3",
    "turbo": "4",
}
DEVICE_FAN_NAME_TO_HA = {
    "auto": "auto",
    "low": "low",
    "mid": "medium",
    "medium": "medium",
    "high": "high",
    "turbo": "turbo",
}

HA_SWING_MODES = ("off", "vertical", "horizontal", "both")
DEVICE_SWING_TO_HA = {
    "Fix": "off",
    "Up_And_Low": "vertical",
    "Left_And_Right": "horizontal",
    "All": "both",
}
HA_SWING_TO_DEVICE = {value: key for key, value in DEVICE_SWING_TO_HA.items()}

PRESET_NONE = "none"
DEFAULT_PRESETS = ("sleep", "speed", "wind_free", "wind_free_sleep", "quiet")
# Quiet is not advertised in /mode/convenient/vs/0 on ARTIK051_PRAC_20K, but
# the firmware accepts it (CoAP 4.00 yet the resource reports Quiet).  Kept as
# an explicit extra so users can try it; remove here if a board ignores it.
EXTRA_PRESETS = ("quiet",)
DEVICE_PRESET_TO_HA = {
    "Off": PRESET_NONE,
    "Sleep": "sleep",
    "Speed": "speed",
    "Nano": "wind_free",
    "NanoSleep": "wind_free_sleep",
    "Quiet": "quiet",
    "Comfort": "comfort",
    "Smart": "smart",
}
HA_PRESET_TO_DEVICE = {
    value: key for key, value in DEVICE_PRESET_TO_HA.items() if value != PRESET_NONE
}
HA_PRESET_TO_DEVICE[PRESET_NONE] = "Off"

FILTER_THRESHOLDS = ("180", "300", "500", "700")

PLATFORMS = (
    "climate",
    "sensor",
    "binary_sensor",
    "switch",
    "number",
    "select",
    "button",
)
