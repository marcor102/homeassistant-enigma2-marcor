# Enigma2 (SAT Decoder) — Home Assistant Custom Integration [MarCor]

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![license](https://img.shields.io/github/license/marcor102/homeassistant-enigma2-marcor)](LICENSE)

Local polling integration for Enigma2 / OpenWebif set-top boxes (e.g. Zgemma H7) featuring:

- **UI Configuration (`config_flow.py` + `OptionsFlow`)** — no credentials or configuration required in YAML
- **Zero external dependencies** — uses only Python's standard library (`xml.etree.ElementTree`) and Home Assistant's `aiohttp` session
- **Unified device (`device_info`)** — all entities are grouped under a single receiver device
- **Credential-safe image & media handling** — screenshots and picons are fetched server-side using `aiohttp.BasicAuth` with no plaintext passwords exposed in URLs or attributes
- **Smart Picon caching & fallback** — local folder `/config/www/picon` → OpenWebif → automatic download from GitHub (`picons/picons`) saved locally

## Entities

- **`media_player`**: power/standby, volume/mute, channel & bouquet zapping, full EPG details (`media_duration`, `media_position`, extended description, start/end times, remaining minutes), timeshift (`play`/`pause`/`play_pause`), `stream_url` (port `8001` for VLC/external players), and authenticated screenshot/picon preview
- **`camera`**: live authenticated screenshot (`/grab?format=png`)
- **`image`**: current channel logo (`Picon`) with local cache, OpenWebif, and automatic GitHub fallback
- **`binary_sensor`**:
  - `In registrazione` (currently recording)
  - `Standby`
  - `Muto` (muted)
- **`sensor`**:
  - `Timer attivi` (count + list of scheduled/active timers)
  - `Registrazioni salvate` (count + list from `/web/movielist` with title, channel, duration, size in MB, `filename`, and `download_url`)
  - `Programma in onda` (current EPG title, description, and `stream_url`)
  - `Tempo rimanente` (remaining minutes of the current EPG program)
  - `Ora inizio` (timestamp sensor for EPG program start)
  - `Ora fine` (timestamp sensor for EPG program end)
- **`button`**: `Avvia registrazione`, `Ferma registrazione`, `Timeshift Pausa`, `Timeshift Play`

## Picon Handling

On every channel change, the `image` (`Picon`) entity — and `media_player` when image mode is set to `picon` — resolves the channel logo in this order:

1. **Local folder (`/config/www/picon`)** — checks by service reference (`1_0_19_...png`), normalized SNP channel name (`rai1.svg`, `canale5hd.svg`, `la7d.png`, …), or SRP key. Supported formats: `.png`, `.svg`, `.jpg`, `.jpeg`, `.webp`, `.gif`.
2. **OpenWebif** — fetches `http://<IP>:<port>/picon/<service_ref>.png` using the authenticated session and validates image magic bytes.
3. **Automatic download from GitHub (`picons/picons`)** — looks up `srp.index` / `snp.index`, downloads `.default.png` (or `.default.svg`), and **saves it atomically to `/config/www/picon/`** with a readable lowercase SNP filename (e.g. `rai1.svg`) so future channel switches load it straight from disk.

To manually add or override a missing logo (e.g. `LA7d`), place the file in `/config/www/picon/` using a **lowercase** name with no spaces or symbols (e.g. `la7d.png` or `la7d.jpg`). Linux filesystems in Home Assistant are case-sensitive, and local files always take priority.

## Actions / Services

- `enigma2_marcor.record_now` (`mode`: `current` | `indefinite`)
- `enigma2_marcor.stop_recording`
- `enigma2_marcor.send_key` (`command`: OpenWebif keycode)
- `enigma2_marcor.send_message` (`message`, `display_time`, `message_type`)
- `enigma2_marcor.download_recording` (`filename`, `destination_dir`, default `/media/enigma2_recordings`)

## Changelog

### v1.2.0
- Added local picon cache & manual override support in `/config/www/picon` (checked first, non-blocking I/O, atomic saves).
- Added automatic fallback to the public [`picons/picons`](https://github.com/picons/picons) GitHub repository (SRP and SNP indexes, `.default.png` / `.default.svg`) with dynamic `Content-Type` handling (`image/png`, `image/svg+xml`, etc.).
- Added magic-byte validation for images returned by OpenWebif, local files, and GitHub.
- Updated `media_player` `async_get_media_image` (in `picon` mode) to use the same local → OpenWebif → GitHub chain before falling back to live `/grab` screenshots.
- Invalidated `image` entity cache on both `service_ref` and `service_name` changes.
- Added resilient partial index loading and in-memory miss caching (adding a file manually to `/config/www/picon` still takes effect immediately).

### v1.1.0
- Added `image` platform (`Picon` entity).
- Added `Standby` and `Muto` binary sensors.
- Added `Tempo rimanente`, `Ora inizio`, and `Ora fine` EPG sensors.

### v1.0.0
- Initial public release with UI config flow, `media_player`, `camera`, `binary_sensor` (`In registrazione`), `sensor` (`Timer attivi`, `Registrazioni salvate`, `Programma in onda`), `button`, and services.

## Installation

### Via HACS (Custom Repository)
1. Open **HACS → ⋮ → Custom repositories**.
2. Add `https://github.com/marcor102/homeassistant-enigma2-marcor` with category **Integration**.
3. Download **Enigma2 (MarCor)** and restart Home Assistant.

### Manual
1. Copy the `custom_components/enigma2_marcor` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

### Setup
1. Go to **Settings → Devices & Services → Add Integration** and search for **Enigma2 (MarCor)**.
2. Enter the receiver IP, port (default `80`), username, password, and default image mode (`screenshot` or `picon`).
