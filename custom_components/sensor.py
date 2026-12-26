"""Sensor platform for Enigma2 (MarCor)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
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
    """Set up Enigma2 sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            Enigma2TimersSensor(coordinator),
            Enigma2RecordingsSensor(coordinator),
            Enigma2CurrentProgramSensor(coordinator),
        ]
    )


class Enigma2TimersSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Sensor showing count and list of scheduled/active timers."""

    _attr_has_entity_name = True
    _attr_name = "Timer attivi"
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_active_timers"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("timers", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"timers": self.coordinator.data.get("timers", [])}


class Enigma2RecordingsSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Sensor showing count and list of saved recordings (/web/movielist)."""

    _attr_has_entity_name = True
    _attr_name = "Registrazioni salvate"
    _attr_icon = "mdi:movie-open-outline"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_recordings"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("movies", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        movies = self.coordinator.data.get("movies", [])
        return {"recordings": movies}


class Enigma2CurrentProgramSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Sensor showing the current EPG program title and details."""

    _attr_has_entity_name = True
    _attr_name = "Programma in onda"
    _attr_icon = "mdi:television-guide"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_current_program"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> str | None:
        if self.coordinator.data.get("power_on") is not True:
            return None
        return self.coordinator.data.get("epg", {}).get("title") or None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        epg = self.coordinator.data.get("epg", {})
        return {
            "channel": self.coordinator.data.get("service_name", ""),
            "description": epg.get("description", ""),
            "description_extended": epg.get("description_extended", ""),
            "stream_url": self.coordinator.data.get("stream_url"),
        }
