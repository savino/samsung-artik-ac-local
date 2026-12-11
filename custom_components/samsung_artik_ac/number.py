"""Number platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import SamsungArtikCoordinator
from .entity import SamsungArtikEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SamsungArtikCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([GoodSleepNumber(coordinator)])


class GoodSleepNumber(SamsungArtikEntity, NumberEntity):
    """Good Sleep timer, in hours (0 = off)."""

    _attr_name = "Good sleep"
    _attr_icon = "mdi:sleep"
    _attr_native_min_value = 0.0
    _attr_native_max_value = 12.0
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "good_sleep")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.good_sleep_hours is not None

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.good_sleep_hours

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_send_command("good_sleep", value)
