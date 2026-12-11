"""Climate platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from typing import Any, ClassVar

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.components.climate.const import ATTR_HVAC_MODE
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PRECISION_WHOLE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DEVICE_MODE_TO_HA,
    HA_FAN_MODES,
    HA_MODES,
    HA_SWING_MODES,
    PRESET_NONE,
)
from .coordinator import SamsungArtikCoordinator
from .entity import SamsungArtikEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SamsungArtikCoordinator = hass.data["samsung_artik_ac"][entry.entry_id]
    async_add_entities([SamsungArtikClimate(coordinator)])


class SamsungArtikClimate(SamsungArtikEntity, ClimateEntity):
    """Primary climate entity for one ARTIK051 room air conditioner."""

    _attr_name = None
    _attr_icon = "mdi:air-conditioner"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_precision = PRECISION_WHOLE
    _attr_target_temperature_step = 1.0
    _attr_min_temp = 16.0
    _attr_max_temp = 30.0
    _attr_hvac_modes: ClassVar[list[HVACMode]] = [HVACMode(mode) for mode in HA_MODES]
    _attr_fan_modes: ClassVar[list[str]] = list(HA_FAN_MODES)
    _attr_swing_modes: ClassVar[list[str]] = list(HA_SWING_MODES)
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.SWING_MODE
        | ClimateEntityFeature.PRESET_MODE
    )

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "climate")

    @property
    def hvac_modes(self) -> list[HVACMode]:
        modes = [HVACMode.OFF]
        for raw in self.coordinator.data.supported_modes:
            ha_mode = DEVICE_MODE_TO_HA.get(raw)
            if ha_mode and HVACMode(ha_mode) not in modes:
                modes.append(HVACMode(ha_mode))
        if len(modes) == 1:
            return list(self._attr_hvac_modes)
        return modes

    @property
    def current_temperature(self) -> float | None:
        return self.coordinator.data.current_temp

    @property
    def target_temperature(self) -> float | None:
        return self.coordinator.data.desired_temp

    @property
    def hvac_mode(self) -> HVACMode:
        return HVACMode(self.coordinator.data.ha_mode)

    @property
    def fan_mode(self) -> str | None:
        return self.coordinator.data.ha_fan

    @property
    def swing_mode(self) -> str:
        return self.coordinator.data.ha_swing

    @property
    def preset_mode(self) -> str:
        return self.coordinator.data.ha_preset

    @property
    def preset_modes(self) -> list[str]:
        return self.coordinator.data.ha_presets

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.data
        return {
            "raw_mode": state.raw_mode,
            "raw_fan": state.raw_fan,
            "raw_swing": state.raw_swing,
            "raw_preset": state.raw_preset,
            "supported_modes": state.supported_modes,
            "supported_swing": state.supported_swing,
            "supported_presets": state.supported_presets,
            "options": state.options,
            "host": self.coordinator.host,
            "transport": "OCF CoAP over TLS/TCP",
            "last_update": state.last_update,
        }

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        await self.coordinator.async_send_command("mode", hvac_mode.value)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        hvac_mode = kwargs.get(ATTR_HVAC_MODE)
        if hvac_mode is not None:
            await self.async_set_hvac_mode(HVACMode(hvac_mode))
        temperature = kwargs.get("temperature")
        if temperature is not None:
            await self.coordinator.async_send_command("temperature", temperature)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        await self.coordinator.async_send_command("fan_mode", fan_mode)

    async def async_set_swing_mode(self, swing_mode: str) -> None:
        await self.coordinator.async_send_command("swing_mode", swing_mode)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self.coordinator.async_send_command(
            "preset_mode", preset_mode or PRESET_NONE
        )
