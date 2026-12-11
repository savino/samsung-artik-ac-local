"""Base entity for Samsung ARTIK AC Local."""

from __future__ import annotations

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import SamsungArtikCoordinator


class SamsungArtikEntity(CoordinatorEntity[SamsungArtikCoordinator]):
    """Base entity bound to one appliance coordinator."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SamsungArtikCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.di}_{key}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.online
