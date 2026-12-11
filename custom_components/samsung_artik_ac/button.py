"""Button platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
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
    async_add_entities([FilterResetButton(coordinator)])


class FilterResetButton(SamsungArtikEntity, ButtonEntity):
    """Reset the dust-filter usage counter after cleaning."""

    _attr_name = "Reset filtro"
    _attr_icon = "mdi:restart"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "filter_reset")

    @property
    def available(self) -> bool:
        return (
            super().available and self.coordinator.data.filter_reset_supported is True
        )

    async def async_press(self) -> None:
        await self.coordinator.async_send_command("filter_reset", None)
