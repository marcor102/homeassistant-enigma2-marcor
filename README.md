# Enigma2 (MarCor) — Home Assistant Custom Integration

Local polling integration for Enigma2 / OpenWebif set-top boxes (e.g. Zgemma H7) featuring:

- **UI Configuration (`config_flow.py` + `OptionsFlow`)** — no credentials or configuration required in YAML
- **Zero external dependencies** — uses only Python's standard library (`xml.etree.ElementTree`) and Home Assistant's `aiohttp` session
- **Unified device (`device_info`)** — all entities are grouped under a single receiver device
- **Credential-safe image & media handling** — screenshots and picons are fetched server-side using `aiohttp.BasicAuth` with no plaintext passwords exposed in URLs or attributes

## Entities

- **`media_player`**: power/standby, volume/mute, channel & bouquet zapping, full EPG details (`media_duration`, `media_position`, extended description, start/end times, remaining minutes), timeshift (`play`/`pause`/`play_pause`), `stream_url` (port `8001` for VLC/external players), and authenticated screenshot/picon preview
- **`camera`**: live authenticated screenshot (`/grab?format=png`)
- **`binary_sensor`**: `In registrazione` (currently recording)
- **`sensor`**:
  - `Timer attivi` (count + list of scheduled/active timers)
  - `Registrazioni salvate` (count + list from `/web/movielist` with title, channel, duration, size in MB, `filename`, and `download_url`)
  - `Programma in onda` (current EPG title, description, and `stream_url`)
- **`button`**: `Avvia registrazione`, `Ferma registrazione`, `Timeshift Pausa`, `Timeshift Play`

## Actions / Services

- `enigma2_marcor.record_now` (`mode`: `current` | `indefinite`)
- `enigma2_marcor.stop_recording`
- `enigma2_marcor.send_key` (`command`: OpenWebif keycode)
- `enigma2_marcor.send_message` (`message`, `display_time`, `message_type`)
- `enigma2_marcor.download_recording` (`filename`, `destination_dir`, default `/media/enigma2_recordings`)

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
