"""Media player platform for Enigma2 (MarCor).

Version: 1.2.0
Changes:
- In picon mode, resolve channel logo via local cache -> OpenWebif -> GitHub (picons/picons)
  before falling back to live /grab screenshot, preserving detected content_type.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import Enigma2ConfigEntry
from .const import (
    DEFAULT_DOWNLOAD_DIR,
    DIGIT_KEYS,
    KEY_CHANNEL_DOWN,
    KEY_CHANNEL_UP,
    KEY_PAUSE,
    KEY_PLAY,
    KEY_PLAYPAUSE,
)
from .coordinator import Enigma2Coordinator

_LOGGER = logging.getLogger(__name__)

SUPPORT_ENIGMA2 = (
    MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PLAY_MEDIA
    | MediaPlayerEntityFeature.PAUSE
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Enigma2ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Enigma2 media player from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities([Enigma2MediaPlayer(coordinator)])

    platform = entity_platform.async_get_current_platform()
    platform.async_register_entity_service(
        "record_now",
        {vol.Optional("mode", default="current"): vol.In(["current", "indefinite"])},
        "async_record_now",
    )
    platform.async_register_entity_service("stop_recording", {}, "async_stop_recording")
    platform.async_register_entity_service(
        "send_key",
        {vol.Required("command"): vol.Coerce(int)},
        "async_send_key",
    )
    platform.async_register_entity_service(
        "send_message",
        {
            vol.Required("message"): cv.string,
            vol.Optional("display_time", default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=120)),
            vol.Optional("message_type", default="2"): vol.In(["0", "1", "2", "3"]),
        },
        "async_send_message",
    )
    platform.async_register_entity_service(
        "download_recording",
        {
            vol.Required("filename"): cv.string,
            vol.Optional("destination_dir", default=DEFAULT_DOWNLOAD_DIR): cv.string,
        },
        "async_download_recording",
    )


class Enigma2MediaPlayer(CoordinatorEntity[Enigma2Coordinator], MediaPlayerEntity):
    """Representation of an Enigma2 media player."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = SUPPORT_ENIGMA2
    _attr_media_content_type = MediaType.TVSHOW

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        """Initialize media player."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_media_player"
        self._attr_device_info = coordinator.device_info

    @property
    def state(self) -> MediaPlayerState | None:
        power = self.coordinator.data.get("power_on")
        if power is True:
            return MediaPlayerState.ON
        if power is False:
            return MediaPlayerState.OFF
        return None

    @property
    def volume_level(self) -> float | None:
        return self.coordinator.data.get("volume")

    @property
    def is_volume_muted(self) -> bool | None:
        return self.coordinator.data.get("muted")

    @property
    def source(self) -> str | None:
        return self.coordinator.data.get("service_name") or None

    @property
    def source_list(self) -> list[str]:
        return self.coordinator.data.get("source_names", [])

    @property
    def media_content_id(self) -> str | None:
        epg = self.coordinator.data.get("epg", {})
        return epg.get("event_id") or None

    @property
    def media_title(self) -> str | None:
        svc = self.coordinator.data.get("service_name", "")
        title = self.coordinator.data.get("epg", {}).get("title", "")
        if svc and title:
            return f"{svc} - {title}"
        return svc or title or None

    @property
    def media_duration(self) -> int | None:
        return self.coordinator.data.get("epg", {}).get("duration")

    @property
    def media_position(self) -> int | None:
        epg = self.coordinator.data.get("epg", {})
        start = epg.get("start")
        duration = epg.get("duration")
        current = epg.get("current_time")
        if start is None or duration is None or current is None:
            return None
        return max(0, min(current - start, duration))

    @property
    def media_position_updated_at(self):
        if self.media_position is None:
            return None
        return self.coordinator.data.get("position_updated_at")

    @property
    def media_image_url(self) -> str | None:
        """Return credential-free image URL so HA enables entity_picture proxy."""
        if self.coordinator.data.get("power_on") is not True:
            return None
        if self.coordinator.picon_mode == "screenshot":
            return self.coordinator.data.get("screenshot_url")
        return self.coordinator.data.get("picon_url")

    @property
    def media_image_remotely_accessible(self) -> bool:
        """Always proxy images server-side via async_get_media_image."""
        return False

    @property
    def media_image_hash(self) -> str | None:
        """Bust image cache on channel change (and every ~30s in screenshot mode)."""
        service_ref = self.coordinator.data.get("service_ref")
        if not service_ref or self.coordinator.data.get("power_on") is not True:
            return None
        safe_ref = service_ref.split("::", 1)[0].replace(":", "_")
        if self.coordinator.picon_mode == "screenshot":
            pos = self.media_position or 0
            return f"{safe_ref}_{pos // 30}"
        return safe_ref

    async def async_get_media_image(self) -> tuple[bytes | None, str | None]:
        """Fetch screenshot or picon securely (fallback to online picon then screenshot)."""
        service_ref = self.coordinator.data.get("service_ref")
        if not service_ref:
            return None, None
        if self.coordinator.picon_mode == "screenshot":
            img = await self.coordinator.client.async_fetch_screenshot(service_ref)
            return (img, "image/png") if img else (None, None)

        service_name = self.coordinator.data.get("service_name", "")
        result = await self.coordinator.client.async_fetch_picon_with_type(service_ref, service_name)
        if result:
            return result
        # IPTV / XStreamity channels often have no picon -> fall back to live grab
        img = await self.coordinator.client.async_fetch_screenshot(service_ref)
        return (img, "image/png") if img else (None, None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        epg = data.get("epg", {})
        attrs: dict[str, Any] = {
            "picon_url": data.get("picon_url"),
            "screenshot_url": data.get("screenshot_url"),
            "stream_url": data.get("stream_url"),
            "is_recording": data.get("is_recording", False),
            "active_timers": len(data.get("timers", [])),
            "recordings_count": len(data.get("movies", [])),
        }
        if data.get("recording_title"):
            attrs["recording_title"] = data["recording_title"]
        if epg.get("title"):
            attrs["epg_title"] = epg["title"]
        if epg.get("description"):
            attrs["epg_description"] = epg["description"]
        if epg.get("description_extended"):
            attrs["epg_description_extended"] = epg["description_extended"]
        if epg.get("start") is not None:
            tz = dt_util.get_default_time_zone()
            attrs["epg_start"] = dt_util.utc_from_timestamp(epg["start"]).astimezone(tz).isoformat()
            if epg.get("duration") is not None:
                attrs["epg_end"] = (
                    dt_util.utc_from_timestamp(epg["start"] + epg["duration"]).astimezone(tz).isoformat()
                )
                attrs["epg_duration_min"] = round(epg["duration"] / 60)
                pos = self.media_position
                if pos is not None:
                    attrs["epg_remaining_min"] = max(0, round((epg["duration"] - pos) / 60))
        return attrs

    # Controls
    async def async_turn_on(self) -> None:
        await self.coordinator.client.async_turn_on()
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self) -> None:
        await self.coordinator.client.async_turn_off()
        await self.coordinator.async_request_refresh()

    async def async_select_source(self, source: str) -> None:
        sref = self.coordinator.data.get("sources", {}).get(source)
        if not sref:
            _LOGGER.warning("Unknown source: %s", source)
            return
        await self.coordinator.client.async_zap(sref)
        await self.coordinator.async_request_refresh()

    async def async_volume_up(self) -> None:
        await self.coordinator.client.async_volume_up()
        await self.coordinator.async_request_refresh()

    async def async_volume_down(self) -> None:
        await self.coordinator.client.async_volume_down()
        await self.coordinator.async_request_refresh()

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.client.async_set_volume(volume)
        await self.coordinator.async_request_refresh()

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.client.async_toggle_mute()
        await self.coordinator.async_request_refresh()

    async def async_media_next_track(self) -> None:
        await self.coordinator.client.async_send_key(KEY_CHANNEL_UP)
        await self.coordinator.async_request_refresh()

    async def async_media_previous_track(self) -> None:
        await self.coordinator.client.async_send_key(KEY_CHANNEL_DOWN)
        await self.coordinator.async_request_refresh()

    async def async_media_play(self) -> None:
        await self.coordinator.client.async_send_key(KEY_PLAY)

    async def async_media_pause(self) -> None:
        await self.coordinator.client.async_send_key(KEY_PAUSE)

    async def async_media_play_pause(self) -> None:
        await self.coordinator.client.async_send_key(KEY_PLAYPAUSE)

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        if media_type != MediaType.CHANNEL:
            _LOGGER.error("Unsupported media type: %s", media_type)
            return
        for digit in str(media_id):
            key = DIGIT_KEYS.get(digit)
            if key is not None:
                await self.coordinator.client.async_send_key(key)
        await self.coordinator.async_request_refresh()

    # Entity services
    async def async_record_now(self, mode: str = "current") -> None:
        await self.coordinator.client.async_record_now(mode)
        await self.coordinator.async_request_refresh()

    async def async_stop_recording(self) -> None:
        for timer in self.coordinator.data.get("recording_timers", []):
            await self.coordinator.client.async_delete_timer(
                timer["sRef"], timer["begin"], timer["end"]
            )
        await self.coordinator.async_request_refresh()

    async def async_send_key(self, command: int) -> None:
        await self.coordinator.client.async_send_key(command)

    async def async_send_message(
        self, message: str, display_time: int = 20, message_type: str = "2"
    ) -> None:
        await self.coordinator.client.async_send_message(message, display_time, message_type)

    async def async_download_recording(
        self, filename: str, destination_dir: str = DEFAULT_DOWNLOAD_DIR
    ) -> None:
        saved_path = await self.coordinator.client.async_download_recording(filename, destination_dir)
        _LOGGER.info("Downloaded Enigma2 recording to %s", saved_path)
