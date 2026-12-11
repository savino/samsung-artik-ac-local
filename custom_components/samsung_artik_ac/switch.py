"""Switch platform for Samsung ARTIK AC Local."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import DeviceState, SamsungArtikCoordinator
from .entity import SamsungArtikEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SamsungArtikCoordinator = hass.data[DOMAIN][entry.entry_id]
    state = coordinator.data
    entities: list[SamsungArtikSwitch] = []
    if state.display_light_on is not None:
        entities.append(
            SamsungArtikSwitch(
                coordinator,
                "display_light",
                "Luce display",
                "display_light",
                lambda current: current.display_light_on,
                "mdi:led-on",
            )
        )
    if state.beep_on is not None:
        entities.append(
            SamsungArtikSwitch(
                coordinator,
                "beep",
                "Beep",
                "beep",
                lambda current: current.beep_on,
                "mdi:volume-high",
            )
        )
    if state.auto_clean_setting is not None:
        entities.append(
            SamsungArtikSwitch(
                coordinator,
                "auto_clean",
                "Auto-clean",
                "auto_clean",
                lambda current: current.auto_clean_setting == "On",
                "mdi:spray-bottle",
            )
        )
    async_add_entities(entities)


class SamsungArtikSwitch(SamsungArtikEntity, SwitchEntity):
    """A boolean option exposed by the appliance."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: SamsungArtikCoordinator,
        key: str,
        name: str,
        action: str,
        value_fn: Callable[[DeviceState], bool | None],
        icon: str,
    ) -> None:
        self._action = action
        self._value_fn = value_fn
        self._attr_name = name
        self._attr_icon = icon
        super().__init__(coordinator, key)

    @property
    def is_on(self) -> bool:
        return bool(self._value_fn(self.coordinator.data))

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_send_command(self._action, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_send_command(self._action, False)
