"""Select platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from typing import ClassVar

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, FILTER_THRESHOLDS
from .coordinator import SamsungArtikCoordinator
from .entity import SamsungArtikEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SamsungArtikCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([FilterThresholdSelect(coordinator)])


class FilterThresholdSelect(SamsungArtikEntity, SelectEntity):
    """Dust-filter alarm threshold in hours."""

    _attr_name = "Soglia filtro"
    _attr_icon = "mdi:alarm"
    _attr_options: ClassVar[list[str]] = list(FILTER_THRESHOLDS)
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "filter_threshold")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.filter_desired is not None

    @property
    def current_option(self) -> str | None:
        return self.coordinator.data.filter_desired

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_send_command("filter_threshold", option)
