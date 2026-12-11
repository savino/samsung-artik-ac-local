"""Config flow for Samsung ARTIK AC Local."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    AC14K_M_FINGERPRINT,
    BUNDLE_URL,
    CONF_DI,
    CONF_HOST,
    CONF_LEAF_CERT_PEM,
    CONF_LEAF_KEY_PEM,
    CONF_MODEL,
    CONF_NAME,
    CONF_REPROVISION,
    CONF_SERIAL,
    CONF_SW_VERSION,
    DOMAIN,
)
from .provision import InvalidBundle, ProvisionError, provision_device, split_bundle

_LOGGER = logging.getLogger(__name__)


async def async_fetch_bundle(hass: HomeAssistant) -> str:
    """Fetch and pin the public AC14K_M bundle used for provisioning."""
    session = async_get_clientsession(hass)
    async with session.get(BUNDLE_URL, timeout=20) as response:
        response.raise_for_status()
        data = await response.read()
    text = data.decode("utf-8")
    bundle = split_bundle(text)
    cert = x509.load_pem_x509_certificate(bundle.certs[0].encode("ascii"))
    if cert.fingerprint(hashes.SHA256()).hex() != AC14K_M_FINGERPRINT:
        raise InvalidBundle("AC14K_M certificate does not match the pinned fingerprint")
    return text


class SamsungArtikConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add one ARTIK051 room air conditioner."""

    VERSION = 1
    MINOR_VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            return await self._async_create_or_show(user_input, errors)
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Optional(CONF_NAME, default=""): str,
                }
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            title = user_input.get(CONF_NAME, "").strip() or entry.title
            if not host:
                errors["base"] = "invalid_host"
            elif user_input.get(CONF_REPROVISION):
                # One TLS session: stop the live coordinator before re-provisioning.
                coordinator = self.hass.data.get(DOMAIN, {}).get(entry.entry_id)
                if coordinator is not None:
                    await coordinator.async_shutdown()
                result = await self._async_provision(user_input, errors)
                if result is not None:
                    data = self._entry_data(result, title)
                    return self.async_update_reload_and_abort(
                        entry,
                        data=data,
                        title=title,
                        unique_id=result.di,
                    )
                await self.hass.config_entries.async_reload(entry.entry_id)
            else:
                data = dict(entry.data)
                data[CONF_HOST] = host
                data[CONF_NAME] = title
                return self.async_update_reload_and_abort(entry, data=data, title=title)
            return self.async_show_form(
                step_id="reconfigure",
                data_schema=self._reconfigure_schema(entry),
                errors=errors,
            )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._reconfigure_schema(entry),
            errors=errors,
        )

    async def _async_create_or_show(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ) -> ConfigFlowResult:
        result = await self._async_provision(user_input, errors)
        if result is None:
            return self.async_show_form(
                step_id="user",
                data_schema=vol.Schema(
                    {
                        vol.Required(CONF_HOST): str,
                        vol.Optional(CONF_NAME, default=""): str,
                    }
                ),
                errors=errors,
            )
        await self.async_set_unique_id(result.di)
        self._abort_if_unique_id_configured()
        title = (
            user_input.get(CONF_NAME, "").strip()
            or f"Samsung AC {user_input[CONF_HOST].strip()}"
        )
        return self.async_create_entry(
            title=title, data=self._entry_data(result, title)
        )

    async def _async_provision(
        self, user_input: dict[str, Any], errors: dict[str, str]
    ):
        host = user_input[CONF_HOST].strip()
        if not host:
            errors["base"] = "invalid_host"
            return None
        try:
            bundle = await async_fetch_bundle(self.hass)
        except InvalidBundle as exc:
            _LOGGER.warning("Invalid AC14K_M bundle: %s", exc)
            errors["base"] = "invalid_bundle"
            return None
        except (TimeoutError, OSError, ValueError, aiohttp.ClientError) as exc:
            _LOGGER.warning("Unable to fetch AC14K_M bundle: %s", exc)
            errors["base"] = "cannot_fetch_bundle"
            return None
        try:
            return await self.hass.async_add_executor_job(
                provision_device, host, bundle
            )
        except InvalidBundle as exc:
            _LOGGER.warning("Invalid AC14K_M bundle: %s", exc)
            errors["base"] = "invalid_bundle"
        except (ProvisionError, OSError) as exc:
            _LOGGER.warning("Provisioning %s failed: %s", host, exc)
            errors["base"] = "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected provisioning error for %s", host)
            errors["base"] = "unknown"
        return None

    def _entry_data(self, result, title: str | None = None) -> dict[str, Any]:
        return {
            CONF_HOST: result.host,
            CONF_NAME: title or result.name or result.host,
            CONF_DI: result.di,
            CONF_MODEL: result.model,
            CONF_SERIAL: result.serial,
            CONF_SW_VERSION: result.sw_version,
            CONF_LEAF_CERT_PEM: result.cert_pem,
            CONF_LEAF_KEY_PEM: result.key_pem,
        }

    def _reconfigure_schema(self, entry: ConfigEntry) -> vol.Schema:
        return vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str,
                vol.Optional(CONF_NAME, default=entry.title): str,
                vol.Optional(CONF_REPROVISION, default=False): bool,
            }
        )
