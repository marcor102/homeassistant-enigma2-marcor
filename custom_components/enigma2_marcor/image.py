"""Image platform (channel picon) for Enigma2 (MarCor).

Version: 1.2.0
Changes:
- 1.1.0: Added authenticated Picon image entity.
- 1.2.0: Pass service_name for local/SNP resolution, invalidate cache on name change,
  and update content_type dynamically (image/png, image/svg+xml, etc.).
"""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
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
    """Set up Enigma2 channel picon image entity."""
    coordinator = entry.runtime_data
    async_add_entities([Enigma2PiconImage(hass, coordinator)])


class Enigma2PiconImage(CoordinatorEntity[Enigma2Coordinator], ImageEntity):
    """Image entity exposing the current channel logo (picon) via authenticated session."""

    _attr_has_entity_name = True
    _attr_name = "Picon"
    _attr_content_type = "image/png"

    def __init__(self, hass: HomeAssistant, coordinator: Enigma2Coordinator) -> None:
        """Initialize picon image entity."""
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self._attr_unique_id = f"{coordinator.receiver_unique_id}_picon"
        self._attr_device_info = coordinator.device_info
        self._last_service_ref: str | None = coordinator.data.get("service_ref")
        self._last_service_name: str | None = coordinator.data.get("service_name")
        self._attr_image_last_updated = dt_util.utcnow()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Clear cached image and update timestamp whenever the active channel changes."""
        new_ref = self.coordinator.data.get("service_ref")
        new_name = self.coordinator.data.get("service_name")
        if new_ref != self._last_service_ref or new_name != self._last_service_name:
            self._last_service_ref = new_ref
            self._last_service_name = new_name
            self._cached_image = None
            self._attr_image_last_updated = dt_util.utcnow()
        super()._handle_coordinator_update()

    async def async_image(self) -> bytes | None:
        """Return image bytes for the current channel picon."""
        service_ref = self.coordinator.data.get("service_ref")
        if not service_ref:
            return None
        service_name = self.coordinator.data.get("service_name", "")
        result = await self.coordinator.client.async_fetch_picon_with_type(service_ref, service_name)
        if not result:
            return None
        data, content_type = result
        self._attr_content_type = content_type
        return data
