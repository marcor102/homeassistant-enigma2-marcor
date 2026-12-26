# Enigma2 (MarCor) — Home Assistant Custom Integration

Integrazione locale per decoder Enigma2 / OpenWebif (es. Zgemma H7) con:

- **Configurazione da UI (`config_flow.py` + `OptionsFlow`)** — nessuna credenziale o configurazione in YAML
- **Zero dipendenze esterne** — usa solo la libreria standard Python (`xml.etree.ElementTree`) + `aiohttp` di Home Assistant
- **Dispositivo unificato (`device_info`)** — tutte le entità raggruppate sotto il decoder

## Entità create

- **`media_player`**: accensione/standby, volume/mute, cambio canale e bouquet, EPG completo (`media_duration`, `media_position`, descrizione estesa, orari, minuti rimanenti), timeshift (`play`/`pause`/`play_pause`), `stream_url` (porta `8001` per VLC/player esterni), immagine autenticata server-side senza esporre credenziali negli URL
- **`camera`**: screenshot live `/grab?format=png` autenticato
- **`binary_sensor`**: `In registrazione`
- **`sensor`**:
  - `Timer attivi` (conteggio + lista timer)
  - `Registrazioni salvate` (conteggio + elenco da `/web/movielist` con titolo, canale, durata, dimensione in MB, `filename` e `download_url`)
  - `Programma in onda` (titolo + descrizione EPG + `stream_url`)
- **`button`**: `Avvia registrazione`, `Ferma registrazione`, `Timeshift Pausa`, `Timeshift Play`

## Azioni / Servizi

- `enigma2_marcor.record_now` (`mode`: `current` | `indefinite`)
- `enigma2_marcor.stop_recording`
- `enigma2_marcor.send_key` (`command`: codice tasto OpenWebif)
- `enigma2_marcor.send_message` (`message`, `display_time`, `message_type`)
- `enigma2_marcor.download_recording` (`filename`, `destination_dir`, default `/media/enigma2_recordings`)

## Installazione

1. Copia la cartella `custom_components/enigma2_marcor` nella tua configurazione di Home Assistant.
2. Riavvia Home Assistant.
3. Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e cerca **Enigma2 (MarCor)**.
4. Inserisci IP, porta (default `80`), utente, password e modalità immagine (`screenshot` o `picon`).
