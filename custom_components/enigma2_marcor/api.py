"""Async OpenWebif XML API client for Enigma2 (MarCor).

Version: 1.2.0
Changes:
- Added local picon lookup/save in /config/www/picon (lowercase SNP, service ref, SRP).
- Added magic-byte image validation for OpenWebif and local/remote picons.
- Added automatic fallback to GitHub picons/picons (SRP/SNP indexes, PNG/SVG) with atomic local save.
- Added resilient partial index loading and in-memory caching of online misses.
"""

from __future__ import annotations

import asyncio
import html
import logging
import os
import re
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

_PICON_BASE_URL = "https://raw.githubusercontent.com/picons/picons/master/build-source"
_PICON_INDEX_RETRY_SECONDS = 300.0
_PICON_CACHE_MAX_SIZE = 200
_PICON_QUALITY_SUFFIX_RE = re.compile(r"(fhd|uhd|4k|hd)$")
_PICON_PARENS_RE = re.compile(r"\([^)]*\)")
_LOCAL_PICON_EXTS = (".png", ".svg", ".jpg", ".jpeg", ".webp", ".gif")
_EXT_FOR_CONTENT_TYPE = {
    "image/png": ".png",
    "image/svg+xml": ".svg",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}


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


def _srp_key(service_ref: str) -> str | None:
    """Extract SID_TSID_ONID_NAMESPACE key used by picons/picons srp.index."""
    clean = service_ref.split("::", 1)[0]
    parts = clean.split(":")
    if len(parts) < 7:
        return None
    return "_".join(parts[3:7]).upper()


def _normalize_snp(name: str) -> str:
    """Normalize a channel name following Enigma2 SNP rules."""
    normalized = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    normalized = normalized.replace("&", "and").replace("+", "plus").replace("*", "star")
    return re.sub(r"[^a-z0-9]", "", normalized.lower())


def _snp_candidates(service_name: str) -> list[str]:
    """Return ordered SNP lookup candidates for a channel name."""
    if not service_name:
        return []
    raw_variants = [service_name]
    stripped_parens = _PICON_PARENS_RE.sub("", service_name).strip()
    if stripped_parens and stripped_parens != service_name:
        raw_variants.append(stripped_parens)

    candidates: list[str] = []
    for variant in raw_variants:
        norm = _normalize_snp(variant)
        if not norm:
            continue
        if norm not in candidates:
            candidates.append(norm)
        no_suffix = _PICON_QUALITY_SUFFIX_RE.sub("", norm)
        if no_suffix and no_suffix not in candidates:
            candidates.append(no_suffix)
    return candidates


def _detect_image_content_type(data: bytes | None) -> str | None:
    """Detect image MIME type from raw bytes, rejecting non-image payloads."""
    if not data:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    head = data[:512].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in data[:2048].lower()):
        return "image/svg+xml"
    return None


def _parse_picon_index(text: str) -> dict[str, str]:
    """Parse key=value lines from a picons/picons index file."""
    index: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if key and val:
            index[key] = val
    return index


def _local_picon_stems(service_ref: str, service_name: str = "") -> list[str]:
    """Return ordered filename stems to search in the local picon directory."""
    stems: list[str] = []
    ref_stem = _clean_ref_for_path(service_ref)
    if ref_stem and ref_stem not in stems:
        stems.append(ref_stem)
    for candidate in _snp_candidates(service_name):
        if candidate not in stems:
            stems.append(candidate)
    srp = _srp_key(service_ref)
    if srp and srp not in stems:
        stems.append(srp)
    return stems


def _read_local_picon_sync(picon_dir: str, stems: list[str]) -> tuple[bytes, str] | None:
    """Synchronously check local picon directory for any matching image file."""
    if not picon_dir or not os.path.isdir(picon_dir):
        return None
    for stem in stems:
        for ext in _LOCAL_PICON_EXTS:
            path = os.path.join(picon_dir, f"{stem}{ext}")
            if not os.path.isfile(path):
                continue
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
            except OSError as err:
                _LOGGER.debug("Failed reading local picon %s: %s", path, err)
                continue
            content_type = _detect_image_content_type(data)
            if data and content_type:
                return data, content_type
    return None


def _write_local_picon_sync(picon_dir: str, filename: str, data: bytes) -> None:
    """Synchronously save a downloaded picon atomically in the local directory."""
    os.makedirs(picon_dir, exist_ok=True)
    dest_path = os.path.join(picon_dir, filename)
    tmp_path = f"{dest_path}.tmp"
    with open(tmp_path, "wb") as fh:
        fh.write(data)
    os.replace(tmp_path, dest_path)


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
        picon_dir: str | None = None,
    ) -> None:
        """Initialize client."""
        self._session = session
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.timeout = aiohttp.ClientTimeout(total=max(3.0, float(timeout)))
        self._base_url = f"http://{host}:{port}"
        self.picon_dir = picon_dir
        self._snp_index: dict[str, str] | None = None
        self._srp_index: dict[str, str] | None = None
        self._picon_index_attempted_at: float = 0.0
        self._picon_cache: dict[str, tuple[bytes, str] | None] = {}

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

    async def _async_fetch_external_bytes(self, url: str) -> bytes | None:
        """Fetch raw bytes from an external URL without receiver BasicAuth."""
        try:
            async with self._session.get(url, timeout=self.timeout) as resp:
                if resp.status != 200:
                    _LOGGER.debug("HTTP %s fetching external URL %s", resp.status, url)
                    return None
                return await resp.read()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.debug("Failed fetching external URL %s: %s", url, err)
            return None

    async def _async_ensure_picon_indexes(self) -> bool:
        """Lazy-load SRP/SNP indexes from picons/picons repository."""
        if self._snp_index is not None and self._srp_index is not None:
            return True
        now = time.monotonic()
        if self._picon_index_attempted_at and (now - self._picon_index_attempted_at) < _PICON_INDEX_RETRY_SECONDS:
            return self._snp_index is not None or self._srp_index is not None
        self._picon_index_attempted_at = now

        tasks = []
        fetch_snp = self._snp_index is None
        fetch_srp = self._srp_index is None
        if fetch_snp:
            tasks.append(self._async_fetch_external_bytes(f"{_PICON_BASE_URL}/snp.index"))
        if fetch_srp:
            tasks.append(self._async_fetch_external_bytes(f"{_PICON_BASE_URL}/srp.index"))
        results = await asyncio.gather(*tasks)
        idx = 0
        if fetch_snp:
            snp_data = results[idx]
            idx += 1
            if snp_data:
                self._snp_index = _parse_picon_index(snp_data.decode("utf-8", errors="ignore"))
        if fetch_srp:
            srp_data = results[idx]
            if srp_data:
                self._srp_index = _parse_picon_index(srp_data.decode("utf-8", errors="ignore"))

        loaded = self._snp_index is not None or self._srp_index is not None
        if loaded:
            _LOGGER.debug(
                "Loaded online picon indexes (SNP: %d, SRP: %d)",
                len(self._snp_index or {}),
                len(self._srp_index or {}),
            )
        return loaded

    async def _async_fetch_online_picon(
        self, service_ref: str, service_name: str = ""
    ) -> tuple[bytes, str] | None:
        """Fetch a channel logo from the public picons/picons GitHub repository."""
        if not await self._async_ensure_picon_indexes():
            return None

        logo_name: str | None = None
        if self._srp_index:
            srp = _srp_key(service_ref)
            if srp:
                logo_name = self._srp_index.get(srp)
        if not logo_name and self._snp_index and service_name:
            for candidate in _snp_candidates(service_name):
                logo_name = self._snp_index.get(candidate)
                if logo_name:
                    break
        if not logo_name:
            _LOGGER.debug("No online picon match for ref=%s name=%s", service_ref, service_name)
            return None

        for suffix in (".default.png", ".default.svg"):
            url = f"{_PICON_BASE_URL}/logos/{logo_name}{suffix}"
            data = await self._async_fetch_external_bytes(url)
            content_type = _detect_image_content_type(data)
            if data and content_type:
                return data, content_type
        return None

    async def _async_load_local_picon(
        self, service_ref: str, service_name: str = ""
    ) -> tuple[bytes, str] | None:
        """Load a picon from the local cache/override directory if present."""
        if not self.picon_dir:
            return None
        stems = _local_picon_stems(service_ref, service_name)
        if not stems:
            return None
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, _read_local_picon_sync, self.picon_dir, stems)

    async def _async_save_local_picon(
        self, service_ref: str, service_name: str, data: bytes, content_type: str
    ) -> None:
        """Persist a downloaded picon in the local directory for reuse and manual overrides."""
        if not self.picon_dir:
            return
        ext = _EXT_FOR_CONTENT_TYPE.get(content_type)
        if not ext:
            return
        snp_candidates = _snp_candidates(service_name)
        stem = snp_candidates[0] if snp_candidates else _clean_ref_for_path(service_ref)
        if not stem:
            return
        filename = f"{stem}{ext}"
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, _write_local_picon_sync, self.picon_dir, filename, data)
            _LOGGER.debug("Saved online picon to %s/%s", self.picon_dir, filename)
        except OSError as err:
            _LOGGER.warning("Failed saving picon %s to %s: %s", filename, self.picon_dir, err)

    async def async_fetch_picon_with_type(
        self, service_ref: str, service_name: str = ""
    ) -> tuple[bytes, str] | None:
        """Fetch channel picon: local folder -> OpenWebif -> GitHub (saved locally)."""
        if not service_ref or service_ref == "N/A" or service_ref.startswith("1:0:0:0:0:0:0:0:0:0:"):
            return None

        local = await self._async_load_local_picon(service_ref, service_name)
        if local:
            return local

        data = await self._request_bytes(f"/picon/{_clean_ref_for_path(service_ref)}.png")
        content_type = _detect_image_content_type(data)
        if data and content_type:
            return data, content_type

        cache_key = f"{service_ref}|{service_name}"
        if cache_key in self._picon_cache:
            return self._picon_cache[cache_key]

        online = await self._async_fetch_online_picon(service_ref, service_name)
        if online:
            await self._async_save_local_picon(service_ref, service_name, online[0], online[1])
            return online

        if self._snp_index is not None or self._srp_index is not None:
            if len(self._picon_cache) >= _PICON_CACHE_MAX_SIZE:
                self._picon_cache.clear()
            self._picon_cache[cache_key] = None
        return None

    async def async_fetch_picon(self, service_ref: str, service_name: str = "") -> bytes | None:
        """Fetch raw picon bytes from OpenWebif (with online fallback)."""
        result = await self.async_fetch_picon_with_type(service_ref, service_name)
        return result[0] if result else None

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
