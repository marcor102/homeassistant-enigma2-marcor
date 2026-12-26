"""Camera platform (live screenshot) for Enigma2 (MarCor)."""

from __future__ import annotations

from homeassistant.components.camera import Camera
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
    """Set up Enigma2 live screenshot camera."""
    coordinator = entry.runtime_data
    async_add_entities([Enigma2ScreenshotCamera(coordinator)])


class Enigma2ScreenshotCamera(CoordinatorEntity[Enigma2Coordinator], Camera):
    """Camera exposing the live OpenWebif screenshot (/grab)."""

    _attr_has_entity_name = True
    _attr_name = "Screenshot"
    _attr_content_type = "image/png"

    def __init__(self, coordinator: Enigma2Coordinator) -> None:
        """Initialize camera."""
        CoordinatorEntity.__init__(self, coordinator)
        Camera.__init__(self)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_screenshot"
        self._attr_device_info = coordinator.device_info

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Return a PNG screenshot from the receiver using authenticated session."""
        service_ref = self.coordinator.data.get("service_ref")
        return await self.coordinator.client.async_fetch_screenshot(service_ref)
