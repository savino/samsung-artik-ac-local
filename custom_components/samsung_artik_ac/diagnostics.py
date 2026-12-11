"""Diagnostics support for Samsung ARTIK AC Local."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_LEAF_CERT_PEM, CONF_LEAF_KEY_PEM, CONF_SERIAL, DOMAIN


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics; certificate and key are never included."""
    coordinator = hass.data[DOMAIN][entry.entry_id]
    entry_data = {
        key: value
        for key, value in entry.data.items()
        if key not in (CONF_LEAF_CERT_PEM, CONF_LEAF_KEY_PEM)
    }
    if CONF_SERIAL in entry_data:
        entry_data[CONF_SERIAL] = "**REDACTED**"
    state = asdict(coordinator.data)
    state["serial_number"] = "**REDACTED**"
    return {
        "entry": entry_data,
        "options": dict(entry.options),
        "state": state,
        "transport": "OCF CoAP over TLS/TCP",
        "last_update_success": coordinator.last_update_success,
    }
