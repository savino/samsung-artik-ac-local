"""Binary sensor platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
    async_add_entities(
        [
            AutoCleanRunningBinarySensor(coordinator),
            FilterAlarmBinarySensor(coordinator),
        ]
    )


class AutoCleanRunningBinarySensor(SamsungArtikEntity, BinarySensorEntity):
    """Whether the auto-clean cycle is running."""

    _attr_name = "Auto-clean in corso"
    _attr_icon = "mdi:spray-bottle"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "auto_clean_running")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.auto_clean_status == "Start"


class FilterAlarmBinarySensor(SamsungArtikEntity, BinarySensorEntity):
    """Whether the dust-filter alarm is active."""

    _attr_name = "Allarme filtro"
    _attr_icon = "mdi:air-filter"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SamsungArtikCoordinator) -> None:
        super().__init__(coordinator, "filter_alarm")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.filter_alarm)
