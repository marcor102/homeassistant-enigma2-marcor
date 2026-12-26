"""DataUpdateCoordinator for Enigma2 (MarCor)."""

from __future__ import annotations

from datetime import timedelta
import logging
import time
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .api import Enigma2Client
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Refresh /web/movielist at most once every 60 seconds to keep polling light
MOVIELIST_INTERVAL_SECONDS = 60.0


class Enigma2Coordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Coordinate polling updates for an Enigma2 receiver."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: Enigma2Client,
        name: str,
        unique_id: str,
        scan_interval: int,
        bouquet: str,
        picon_mode: str,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{name}",
            update_interval=timedelta(seconds=max(5, scan_interval)),
        )
        self.client = client
        self.receiver_name = name
        self.receiver_unique_id = unique_id
        self.bouquet = bouquet
        self.picon_mode = picon_mode

        self._about: dict[str, str] = {}
        self._source_names: list[str] = []
        self._sources: dict[str, str] = {}
        self._movies: list[dict[str, Any]] = []
        self._last_movielist_fetch: float = 0.0
        self._last_power_on: bool | None = None

    @property
    def device_info(self) -> DeviceInfo:
        """Return DeviceInfo grouping all entities for this receiver."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.receiver_unique_id)},
            name=self.receiver_name,
            manufacturer=self._about.get("brand") or "Enigma2",
            model=self._about.get("model") or "OpenWebif Receiver",
            sw_version=self._about.get("image_version") or self._about.get("enigma_version") or None,
            configuration_url=f"http://{self.client.host}:{self.client.port}",
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch latest state, EPG, timers, and periodic movielist."""
        if not self._about:
            self._about = await self.client.async_get_about()

        power_on = await self.client.async_get_powerstate()
        timers = await self.client.async_get_timers()
        recording_timers = [t for t in timers if t.get("state") == "2"]

        now = time.monotonic()
        if (now - self._last_movielist_fetch) >= MOVIELIST_INTERVAL_SECONDS or not self._last_movielist_fetch:
            self._movies = await self.client.async_get_movies()
            self._last_movielist_fetch = now

        service_name = ""
        service_ref = ""
        epg: dict[str, Any] = {}
        volume: float | None = None
        muted: bool | None = None
        urls: dict[str, str | None] = {
            "picon_url": None,
            "screenshot_url": None,
            "stream_url": None,
        }

        if power_on is True:
            if self._last_power_on is not True or not self._source_names:
                self._source_names, self._sources = await self.client.async_get_sources(self.bouquet)

            svc = await self.client.async_get_current_service()
            service_name = svc.get("name", "")
            service_ref = svc.get("reference", "")
            epg = await self.client.async_get_epg_now(service_ref)
            vol = await self.client.async_get_volume()
            volume = vol.get("volume")
            muted = vol.get("muted")
            urls = self.client.build_image_urls(service_ref)

        self._last_power_on = power_on

        return {
            "power_on": power_on,
            "service_name": service_name,
            "service_ref": service_ref,
            "epg": epg,
            "position_updated_at": dt_util.utcnow() if epg else None,
            "volume": volume,
            "muted": muted,
            "source_names": self._source_names,
            "sources": self._sources,
            "timers": timers,
            "recording_timers": recording_timers,
            "is_recording": bool(recording_timers),
            "recording_title": recording_timers[0]["name"] if recording_timers else "",
            "movies": self._movies,
            **urls,
        }
