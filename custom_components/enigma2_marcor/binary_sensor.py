"""Binary sensor platform for Enigma2 (MarCor)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import Enigma2ConfigEntry
from .coordinator import Enigma2Coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Enigma2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Enigma2 binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            Enigma2RecordingBinarySensor(coordinator),
            Enigma2StandbyBinarySensor(coordinator),
            Enigma2MutedBinarySensor(coordinator),
        ]
    )


class Enigma2RecordingBinarySensor(CoordinatorEntity[Enigma2Coordinator], BinarySensorEntity):
    """Binary sensor indicating whether the receiver is currently recording."""

    _attr_has_entity_name = True
    _attr_name = "In registrazione"
    _attr_icon = "mdi:record-rec"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_is_recording"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get("is_recording", False))

    @property
    def extra_state_attributes(self) -> dict[str, object]:
        return {
            "recording_title": self.coordinator.data.get("recording_title", ""),
            "recording_timers": self.coordinator.data.get("recording_timers", []),
        }


class Enigma2StandbyBinarySensor(CoordinatorEntity[Enigma2Coordinator], BinarySensorEntity):
    """Binary sensor indicating whether the receiver is in standby."""

    _attr_has_entity_name = True
    _attr_name = "Standby"
    _attr_icon = "mdi:power-standby"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_standby"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        power_on = self.coordinator.data.get("power_on")
        if power_on is None:
            return None
        return not power_on


class Enigma2MutedBinarySensor(CoordinatorEntity[Enigma2Coordinator], BinarySensorEntity):
    """Binary sensor indicating whether the receiver audio is muted."""

    _attr_has_entity_name = True
    _attr_name = "Muto"
    _attr_icon = "mdi:volume-off"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_muted"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.data.get("muted")
