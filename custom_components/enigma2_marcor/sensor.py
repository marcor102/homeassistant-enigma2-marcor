"""Sensor platform for Enigma2 (MarCor)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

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
            Enigma2RemainingTimeSensor(coordinator),
            Enigma2StartTimeSensor(coordinator),
            Enigma2EndTimeSensor(coordinator),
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


class Enigma2RemainingTimeSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Sensor showing remaining minutes of the current EPG program."""

    _attr_has_entity_name = True
    _attr_name = "Tempo rimanente"
    _attr_icon = "mdi:clock-end"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_remaining_time"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> int | None:
        if self.coordinator.data.get("power_on") is not True:
            return None
        epg = self.coordinator.data.get("epg", {})
        start = epg.get("start")
        duration = epg.get("duration")
        current = epg.get("current_time")
        if start is None or duration is None or current is None:
            return None
        elapsed = max(0, min(current - start, duration))
        return max(0, round((duration - elapsed) / 60))


class Enigma2StartTimeSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Timestamp sensor showing start time of the current EPG program."""

    _attr_has_entity_name = True
    _attr_name = "Ora inizio"
    _attr_icon = "mdi:clock-start"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_epg_start"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> datetime | None:
        if self.coordinator.data.get("power_on") is not True:
            return None
        start = self.coordinator.data.get("epg", {}).get("start")
        if start is None:
            return None
        return dt_util.utc_from_timestamp(start)


class Enigma2EndTimeSensor(CoordinatorEntity[Enigma2Coordinator], SensorEntity):
    """Timestamp sensor showing end time of the current EPG program."""

    _attr_has_entity_name = True
    _attr_name = "Ora fine"
    _attr_icon = "mdi:clock-outline"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_epg_end"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> datetime | None:
        if self.coordinator.data.get("power_on") is not True:
            return None
        epg = self.coordinator.data.get("epg", {})
        start = epg.get("start")
        duration = epg.get("duration")
        if start is None or duration is None:
            return None
        return dt_util.utc_from_timestamp(start + duration)
