"""Constants for the Enigma2 (MarCor) integration."""

from homeassistant.const import Platform

DOMAIN = "enigma2_marcor"

PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.CAMERA,
    Platform.IMAGE,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.BUTTON,
]

CONF_BOUQUET = "bouquet"
CONF_PICON_MODE = "picon_mode"
CONF_SCAN_INTERVAL = "scan_interval"

DEFAULT_PORT = 80
DEFAULT_STREAM_PORT = 8001
DEFAULT_NAME = "Enigma2"
DEFAULT_USERNAME = "root"
DEFAULT_PASSWORD = ""
DEFAULT_TIMEOUT = 10
DEFAULT_BOUQUET = ""
DEFAULT_PICON_MODE = "screenshot"
DEFAULT_SCAN_INTERVAL = 10
DEFAULT_DOWNLOAD_DIR = "/media/enigma2_recordings"

PICON_MODES = ["screenshot", "picon"]

# Standard Linux input.h keycodes used by OpenWebif /web/remotecontrol
KEY_PAUSE = 119
KEY_STOP = 128
KEY_PLAYPAUSE = 164
KEY_RECORD = 167
KEY_PLAY = 207
KEY_CHANNEL_UP = 106
KEY_CHANNEL_DOWN = 105

# Digit key mapping (0 -> 11, 1 -> 2, ..., 9 -> 10)
DIGIT_KEYS = {str(i): (11 if i == 0 else i + 1) for i in range(10)}
