"""Async OpenWebif XML API client for Enigma2 (MarCor)."""

from __future__ import annotations

import asyncio
import html
import logging
import os
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


class Enigma2Error(Exception):
    """Base exception for Enigma2 API errors."""


class Enigma2CannotConnect(Enigma2Error):
    """Raised when unable to connect to the receiver."""


class Enigma2InvalidAuth(Enigma2Error):
    """Raised when authentication fails."""


def _xml_text(parent: ET.Element | None, tag: str, default: str = "") -> str:
    """Safely extract stripped, unescaped text from a child XML tag."""
    if parent is None:
        return default
    elem = parent.find(tag)
    if elem is None or elem.text is None:
        return default
    return html.unescape(elem.text).strip()


def _xml_int(parent: ET.Element | None, tag: str) -> int | None:
    """Safely extract an integer from a child XML tag."""
    raw = _xml_text(parent, tag)
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _clean_ref_for_path(reference: str) -> str:
    """Normalize a service reference into picon/grab filename format."""
    if "::" in reference:
        reference = reference.split("::", 1)[0] + ":"
    return reference.replace(":", "_")[:-1] if reference.endswith(":") else reference.replace(":", "_")


class Enigma2Client:
    """Minimal, zero-external-dep OpenWebif client."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int = 80,
        username: str = "root",
        password: str = "",
        timeout: int = 10,
    ) -> None:
        """Initialize client."""
        self._session = session
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.timeout = aiohttp.ClientTimeout(total=max(3.0, float(timeout)))
        self._base_url = f"http://{host}:{port}"

    def _auth(self) -> aiohttp.BasicAuth | None:
        if self.username and self.password:
            return aiohttp.BasicAuth(self.username, self.password)
        return None

    async def _request_bytes(self, path: str, raise_on_error: bool = False) -> bytes | None:
        """Perform an HTTP GET request against OpenWebif."""
        url = f"{self._base_url}{path}"
        try:
            async with self._session.get(url, auth=self._auth(), timeout=self.timeout) as resp:
                if resp.status in (401, 403):
                    if raise_on_error:
                        raise Enigma2InvalidAuth(f"HTTP {resp.status} for {url}")
                    _LOGGER.warning("Authentication error (%s) calling %s", resp.status, url)
                    return None
                if resp.status >= 400:
                    if raise_on_error:
                        raise Enigma2CannotConnect(f"HTTP {resp.status} for {url}")
                    _LOGGER.debug("HTTP %s calling %s", resp.status, url)
                    return None
                return await resp.read()
        except (Enigma2InvalidAuth, Enigma2CannotConnect):
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            if raise_on_error:
                raise Enigma2CannotConnect(str(err)) from err
            _LOGGER.debug("Request failed for %s: %s", url, err)
            return None

    async def _request_xml(self, path: str, raise_on_error: bool = False) -> ET.Element | None:
        """Fetch and parse an XML response from OpenWebif."""
        data = await self._request_bytes(path, raise_on_error=raise_on_error)
        if not data:
            return None
        try:
            return ET.fromstring(data)
        except ET.ParseError as err:
            _LOGGER.debug("Invalid XML from %s: %s", path, err)
            return None

    async def async_get_about(self, raise_on_error: bool = False) -> dict[str, str]:
        """Return receiver model, image version, and Enigma2 version."""
        root = await self._request_xml("/web/about", raise_on_error=raise_on_error)
        if root is None:
            return {}
        info = root.find("e2about")
        if info is None:
            info = root
        return {
            "model": _xml_text(info, "e2model"),
            "brand": _xml_text(info, "e2brand"),
            "image_version": _xml_text(info, "e2imageversion"),
            "enigma_version": _xml_text(info, "e2enigmaversion"),
            "webif_version": _xml_text(info, "e2webifversion"),
        }

    async def async_get_powerstate(self, raise_on_error: bool = False) -> bool | None:
        """Return True if receiver is powered on (not in standby), False if standby, None if unreachable."""
        root = await self._request_xml("/web/powerstate", raise_on_error=raise_on_error)
        if root is None:
            return None
        raw = _xml_text(root, ".//e2instandby").lower()
        if "false" in raw:
            return True
        if "true" in raw:
            return False
        return None

    async def async_get_current_service(self) -> dict[str, str]:
        """Return currently tuned service name and reference."""
        root = await self._request_xml("/web/subservices")
        if root is None:
            return {"name": "", "reference": ""}
        return {
            "name": _xml_text(root, ".//e2servicename"),
            "reference": _xml_text(root, ".//e2servicereference"),
        }

    async def async_get_epg_now(self, service_ref: str) -> dict[str, Any]:
        """Return current EPG event metadata for the given service reference."""
        if not service_ref or service_ref == "N/A" or service_ref.startswith("1:0:0:0:0:0:0:0:0:0:"):
            return {}
        encoded = urllib.parse.quote(service_ref, safe=":")
        root = await self._request_xml(f"/web/epgservicenow?sRef={encoded}")
        if root is None:
            return {}
        event = root.find(".//e2event")
        if event is None:
            return {}
        return {
            "event_id": _xml_text(event, "e2eventid"),
            "title": _xml_text(event, "e2eventtitle"),
            "description": _xml_text(event, "e2eventdescription"),
            "description_extended": _xml_text(event, "e2eventdescriptionextended"),
            "start": _xml_int(event, "e2eventstart"),
            "duration": _xml_int(event, "e2eventduration"),
            "current_time": _xml_int(event, "e2eventcurrenttime"),
        }

    async def async_get_volume(self) -> dict[str, Any]:
        """Return current volume level (0..1) and muted flag."""
        root = await self._request_xml("/web/vol")
        if root is None:
            return {"volume": None, "muted": None}
        vol_int = _xml_int(root, ".//e2current")
        muted_raw = _xml_text(root, ".//e2ismuted").lower()
        return {
            "volume": (max(0, min(vol_int, 100)) / 100.0) if vol_int is not None else None,
            "muted": (muted_raw == "true") if muted_raw else None,
        }

    async def async_get_bouquet_reference(self) -> str:
        """Return the reference of the first bouquet."""
        root = await self._request_xml("/web/getallservices")
        if root is None:
            return ""
        return _xml_text(root, ".//e2servicereference")

    async def async_get_sources(self, bouquet_ref: str = "") -> tuple[list[str], dict[str, str]]:
        """Load channel names and mapping name -> sRef for a bouquet."""
        ref = bouquet_ref or await self.async_get_bouquet_reference()
        if not ref:
            return [], {}
        encoded = urllib.parse.quote_plus(ref)
        root = await self._request_xml(f"/web/epgnow?bRef={encoded}")
        if root is None:
            return [], {}
        names: list[str] = []
        mapping: dict[str, str] = {}
        for event in root.findall("e2event"):
            name = _xml_text(event, "e2eventservicename")
            sref = _xml_text(event, "e2eventservicereference")
            if name and sref:
                names.append(name)
                mapping[name] = sref
        return names, mapping

    async def async_get_timers(self) -> list[dict[str, str]]:
        """Return list of configured/active timers."""
        root = await self._request_xml("/web/timerlist")
        if root is None:
            return []
        timers: list[dict[str, str]] = []
        for timer in root.findall("e2timer"):
            timers.append(
                {
                    "name": _xml_text(timer, "e2name"),
                    "service": _xml_text(timer, "e2servicename"),
                    "sRef": _xml_text(timer, "e2servicereference"),
                    "begin": _xml_text(timer, "e2timebegin"),
                    "end": _xml_text(timer, "e2timeend"),
                    "state": _xml_text(timer, "e2state"),
                }
            )
        return timers

    async def async_get_movies(self) -> list[dict[str, Any]]:
        """Return list of saved recordings from /web/movielist."""
        root = await self._request_xml("/web/movielist")
        if root is None:
            return []
        movies: list[dict[str, Any]] = []
        for movie in root.findall("e2movie"):
            filename = _xml_text(movie, "e2filename")
            size_bytes = _xml_int(movie, "e2filesize") or 0
            movies.append(
                {
                    "title": _xml_text(movie, "e2title"),
                    "description": _xml_text(movie, "e2description"),
                    "service": _xml_text(movie, "e2servicename"),
                    "length": _xml_text(movie, "e2length"),
                    "time": _xml_int(movie, "e2time"),
                    "size_mb": round(size_bytes / (1024 * 1024), 1),
                    "filename": filename,
                    "download_url": (
                        f"{self._base_url}/file?file={urllib.parse.quote(filename, safe='')}"
                        if filename
                        else ""
                    ),
                }
            )
        return movies

    def build_image_urls(self, service_ref: str) -> dict[str, str | None]:
        """Build credential-free picon, screenshot, and stream URLs."""
        if not service_ref or service_ref == "N/A" or service_ref.startswith("1:0:0:0:0:0:0:0:0:0:"):
            return {"picon_url": None, "screenshot_url": None, "stream_url": None}
        ref_path = _clean_ref_for_path(service_ref)
        clean_ref = service_ref.split("::", 1)[0]
        return {
            "picon_url": f"{self._base_url}/picon/{ref_path}.png",
            "screenshot_url": f"{self._base_url}/grab?format=png&r=720&mode=all&reference={ref_path}",
            "stream_url": f"http://{self.host}:8001/{clean_ref}",
        }

    async def async_fetch_screenshot(self, service_ref: str | None = None) -> bytes | None:
        """Fetch raw PNG screenshot bytes from OpenWebif using authenticated session."""
        path = "/grab?format=png&r=720&mode=all"
        if service_ref and service_ref != "N/A" and not service_ref.startswith("1:0:0:0:0:0:0:0:0:0:"):
            path += f"&reference={_clean_ref_for_path(service_ref)}"
        return await self._request_bytes(path)

    async def async_fetch_picon(self, service_ref: str) -> bytes | None:
        """Fetch raw PNG picon bytes from OpenWebif using authenticated session."""
        if not service_ref or service_ref == "N/A" or service_ref.startswith("1:0:0:0:0:0:0:0:0:0:"):
            return None
        return await self._request_bytes(f"/picon/{_clean_ref_for_path(service_ref)}.png")

    async def async_download_recording(self, remote_filename: str, destination_dir: str) -> str:
        """Download a recording from /file?file=... to a local directory safely."""
        safe_name = os.path.basename(remote_filename)
        if not safe_name:
            raise Enigma2Error("Invalid remote filename")
        os.makedirs(destination_dir, exist_ok=True)
        dest_path = os.path.join(destination_dir, safe_name)
        encoded = urllib.parse.quote(remote_filename, safe="")
        url = f"{self._base_url}/file?file={encoded}"
        dl_timeout = aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=120)

        def _write_chunk(fh: Any, chunk: bytes) -> None:
            fh.write(chunk)

        async with self._session.get(url, auth=self._auth(), timeout=dl_timeout) as resp:
            if resp.status >= 400:
                raise Enigma2CannotConnect(f"Failed to download {remote_filename}: HTTP {resp.status}")
            loop = asyncio.get_running_loop()
            with open(dest_path, "wb") as fh:
                async for chunk in resp.content.iter_chunked(65536):
                    await loop.run_in_executor(None, _write_chunk, fh, chunk)
        return dest_path

    # Control actions
    async def async_turn_on(self) -> None:
        await self._request_bytes("/web/powerstate?newstate=4")

    async def async_turn_off(self) -> None:
        await self._request_bytes("/web/powerstate?newstate=5")

    async def async_zap(self, service_ref: str) -> None:
        await self._request_bytes(f"/web/zap?sRef={urllib.parse.quote_plus(service_ref)}")

    async def async_volume_up(self) -> None:
        await self._request_bytes("/web/vol?set=up")

    async def async_volume_down(self) -> None:
        await self._request_bytes("/web/vol?set=down")

    async def async_set_volume(self, volume: float) -> None:
        vol_int = max(0, min(round(volume * 100), 100))
        await self._request_bytes(f"/web/vol?set=set{vol_int}")

    async def async_toggle_mute(self) -> None:
        await self._request_bytes("/web/vol?set=mute")

    async def async_send_key(self, command: int) -> None:
        await self._request_bytes(f"/web/remotecontrol?command={int(command)}")

    async def async_record_now(self, mode: str = "current") -> None:
        path = "/web/recordnow?undefinite" if mode == "indefinite" else "/web/recordnow"
        await self._request_bytes(path)

    async def async_delete_timer(self, sref: str, begin: str, end: str) -> None:
        await self._request_bytes(
            "/web/timerdelete"
            f"?sRef={urllib.parse.quote_plus(sref)}"
            f"&begin={urllib.parse.quote_plus(begin)}"
            f"&end={urllib.parse.quote_plus(end)}"
        )

    async def async_send_message(self, message: str, display_time: int = 20, message_type: str = "2") -> None:
        encoded = urllib.parse.quote(message)
        await self._request_bytes(
            f"/web/message?text={encoded}&type={urllib.parse.quote_plus(str(message_type))}&timeout={int(display_time)}"
        )
