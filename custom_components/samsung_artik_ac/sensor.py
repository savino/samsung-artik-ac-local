"""Sensor platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import DeviceState, SamsungArtikCoordinator
from .entity import SamsungArtikEntity


@dataclass(frozen=True, kw_only=True)
class SamsungArtikSensorDescription(SensorEntityDescription):
    """Sensor description with a state extractor."""

    value_fn: Callable[[DeviceState], Any]


SENSORS: tuple[SamsungArtikSensorDescription, ...] = (
    SamsungArtikSensorDescription(
        key="humidity",
        name="Umidità",
        value_fn=lambda state: state.humidity,
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:water-percent",
    ),
    SamsungArtikSensorDescription(
        key="power",
        name="Potenza",
        value_fn=lambda state: state.power_w,
        native_unit_of_measurement=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:flash",
    ),
    SamsungArtikSensorDescription(
        key="energy",
        name="Energia",
        value_fn=lambda state: state.energy_wh,
        native_unit_of_measurement=UnitOfEnergy.WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
    ),
    SamsungArtikSensorDescription(
        key="auto_clean_progress",
        name="Auto-clean progresso",
        value_fn=lambda state: state.auto_clean_progress,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:progress-clock",
    ),
    SamsungArtikSensorDescription(
        key="filter_usage",
        name="Filtro antipolvere",
        value_fn=lambda state: state.filter_usage,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:air-filter",
    ),
    SamsungArtikSensorDescription(
        key="filter_usage_hours",
        name="Ore filtro",
        value_fn=lambda state: state.filter_usage_hours,
        native_unit_of_measurement=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:air-filter",
    ),
    SamsungArtikSensorDescription(
        key="filter_status",
        name="Stato filtro",
        value_fn=lambda state: state.filter_status,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:air-filter",
    ),
    SamsungArtikSensorDescription(
        key="outdoor_temperature",
        name="Temperatura esterna",
        value_fn=lambda state: state.outdoor_temp,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:home-thermometer-outline",
    ),
    SamsungArtikSensorDescription(
        key="dust",
        name="Polvere PM10",
        value_fn=lambda state: state.dust,
        native_unit_of_measurement="µg/m³",
        device_class=SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:cloud",
    ),
    SamsungArtikSensorDescription(
        key="fine_dust",
        name="Polvere PM2.5",
        value_fn=lambda state: state.fine_dust,
        native_unit_of_measurement="µg/m³",
        device_class=SensorDeviceClass.PM25,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:cloud-outline",
    ),
    SamsungArtikSensorDescription(
        key="super_fine_dust",
        name="Polvere PM1",
        value_fn=lambda state: state.super_fine_dust,
        native_unit_of_measurement="µg/m³",
        device_class=SensorDeviceClass.PM1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:weather-fog",
    ),
    SamsungArtikSensorDescription(
        key="odor",
        name="Odore",
        value_fn=lambda state: state.odor,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:weather-windy",
    ),
    SamsungArtikSensorDescription(
        key="clean_level",
        name="Clean level",
        value_fn=lambda state: state.clean_level,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:broom",
    ),
    SamsungArtikSensorDescription(
        key="software_version",
        name="Versione software",
        value_fn=lambda state: state.software_version,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:information-outline",
    ),
    SamsungArtikSensorDescription(
        key="firmware_version",
        name="Versione firmware",
        value_fn=lambda state: state.firmware_version,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        icon="mdi:information-outline",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SamsungArtikCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SamsungArtikSensor(coordinator, description) for description in SENSORS
    )


class SamsungArtikSensor(SamsungArtikEntity, SensorEntity):
    """One sensor reading from the appliance."""

    entity_description: SamsungArtikSensorDescription

    def __init__(
        self,
        coordinator: SamsungArtikCoordinator,
        description: SamsungArtikSensorDescription,
    ) -> None:
        self.entity_description = description
        super().__init__(coordinator, description.key)

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data)
