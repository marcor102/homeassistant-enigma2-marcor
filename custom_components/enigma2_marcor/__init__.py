"""The Enigma2 (MarCor) integration.

Version: 1.2.0
Changes vs 1.0.0:
- 1.1.0: Added image (Picon) entity, Standby/Muted binary sensors, and EPG remaining/start/end sensors.
- 1.2.0: Configured local picon cache/override directory (/config/www/picon) on Enigma2Client.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_PORT, CONF_TIMEOUT, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers import aiohttp_client

from .api import Enigma2Client
from .const import (
    CONF_BOUQUET,
    CONF_PICON_MODE,
    CONF_SCAN_INTERVAL,
    DEFAULT_BOUQUET,
    DEFAULT_NAME,
    DEFAULT_PASSWORD,
    DEFAULT_PICON_MODE,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_USERNAME,
    PLATFORMS,
)
from .coordinator import Enigma2Coordinator

type Enigma2ConfigEntry = ConfigEntry[Enigma2Coordinator]


async def async_setup_entry(hass: HomeAssistant, entry: Enigma2ConfigEntry) -> bool:
    """Set up Enigma2 (MarCor) from a config entry."""
    host = entry.data[CONF_HOST]
    port = entry.data.get(CONF_PORT, DEFAULT_PORT)
    name = entry.data.get(CONF_NAME, DEFAULT_NAME)

    username = entry.options.get(CONF_USERNAME, entry.data.get(CONF_USERNAME, DEFAULT_USERNAME))
    password = entry.options.get(CONF_PASSWORD, entry.data.get(CONF_PASSWORD, DEFAULT_PASSWORD))
    timeout = entry.options.get(CONF_TIMEOUT, entry.data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT))
    scan_interval = entry.options.get(
        CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    bouquet = entry.options.get(CONF_BOUQUET, entry.data.get(CONF_BOUQUET, DEFAULT_BOUQUET))
    picon_mode = entry.options.get(
        CONF_PICON_MODE, entry.data.get(CONF_PICON_MODE, DEFAULT_PICON_MODE)
    )

    session = aiohttp_client.async_get_clientsession(hass)
    client = Enigma2Client(
        session=session,
        host=host,
        port=port,
        username=username,
        password=password,
        timeout=timeout,
        picon_dir=hass.config.path("www", "picon"),
    )

    coordinator = Enigma2Coordinator(
        hass=hass,
        client=client,
        name=name,
        unique_id=entry.unique_id or f"{host}:{port}",
        scan_interval=scan_interval,
        bouquet=bouquet,
        picon_mode=picon_mode,
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: Enigma2ConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_entry(hass: HomeAssistant, entry: Enigma2ConfigEntry) -> None:
    """Reload config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
