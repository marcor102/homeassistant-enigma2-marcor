"""Button platform for Enigma2 (MarCor)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import Enigma2ConfigEntry
from .const import KEY_PAUSE, KEY_PLAY
from .coordinator import Enigma2Coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Enigma2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Enigma2 control buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            Enigma2RecordNowButton(coordinator),
            Enigma2StopRecordingButton(coordinator),
            Enigma2TimeshiftPauseButton(coordinator),
            Enigma2TimeshiftPlayButton(coordinator),
        ]
    )


class _Enigma2BaseButton(CoordinatorEntity[Enigma2Coordinator], ButtonEntity):
    """Base class for Enigma2 buttons."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: Enigma2Coordinator, key: str, name: str, icon: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_{key}"
        self._attr_name = name
        self._attr_icon = icon
        self._attr_device_info = coordinator.device_info


class Enigma2RecordNowButton(_Enigma2BaseButton):
    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator, "record_now", "Avvia registrazione", "mdi:record-circle-outline")

    async def async_press(self) -> None:
        await self.coordinator.client.async_record_now("current")
        await self.coordinator.async_request_refresh()


class Enigma2StopRecordingButton(_Enigma2BaseButton):
    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator, "stop_recording", "Ferma registrazione", "mdi:stop-circle-outline")

    async def async_press(self) -> None:
        for timer in self.coordinator.data.get("recording_timers", []):
            await self.coordinator.client.async_delete_timer(
                timer["sRef"], timer["begin"], timer["end"]
            )
        await self.coordinator.async_request_refresh()


class Enigma2TimeshiftPauseButton(_Enigma2BaseButton):
    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator, "timeshift_pause", "Timeshift Pausa", "mdi:pause-circle-outline")

    async def async_press(self) -> None:
        await self.coordinator.client.async_send_key(KEY_PAUSE)


class Enigma2TimeshiftPlayButton(_Enigma2BaseButton):
    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        super().__init__(coordinator, "timeshift_play", "Timeshift Play", "mdi:play-circle-outline")

    async def async_press(self) -> None:
        await self.coordinator.client.async_send_key(KEY_PLAY)
