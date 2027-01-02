
from .network_manager import NetworkManager, PiHoleManager
from .temp_card import TempCard, WeatherCard
from .storage_manager import TempStorageManager
from .settings_manager import SettingsManager
from .alert_manager import AlertManager
from .ha_manager import HomeAssistantCard
from .file_explorer import FileExplorer
from config import SENSOR_SETTINGS, SETTINGS, HA_DEVICES




# ===========================================
# NOTIFICATION MANAGER
# ===========================================

NOTIFICATIONMANAGER = AlertManager()


# ===========================================
# NETWORK MANAGER
# ===========================================

NETWORK_MANAGER = NetworkManager(NOTIFICATIONMANAGER.add_notification)
PIHOLE_MANAGER = PiHoleManager(NOTIFICATIONMANAGER.add_notification)
DEVICE_INFO = []


# =================== #
# Temp Initialization #
# =================== #

SENSORS = {
    i["id"]:
    TempCard(i["name"], i["color"], i["id"], NOTIFICATIONMANAGER.add_notification)
    for i in SENSOR_SETTINGS
    if i.get("enabled", True)
}
# Resolve display names from older firmware, with configured IDs taking precedence.
SENSOR_ALIASES = {sensor["name"].strip().casefold(): sensor["id"] for sensor in SENSOR_SETTINGS}
SENSOR_ALIASES.update({sensor["id"].strip().casefold(): sensor["id"] for sensor in SENSOR_SETTINGS})
WEATHERCARD = WeatherCard("Outside", "purple", NOTIFICATIONMANAGER.add_notification)


# =============== #
# STORAGE Manager #
# =============== #

STORAGEMANAGER = TempStorageManager(add_notification=NOTIFICATIONMANAGER.add_notification)


# =================== #
# HOMEASSISTANT CARDS #
# =================== #

HA_DECK = [
    HomeAssistantCard(device_settings=device_setting, add_notification=NOTIFICATIONMANAGER.add_notification)
    for device_setting in HA_DEVICES
    ]


# ================ #
# SETTINGS MANAGER #
# ================ #

SETTINGSMANAGER = SettingsManager(
    SETTINGS, add_notification=NOTIFICATIONMANAGER.add_notification, ha_deck=HA_DECK
)

# ===== #
# FILEX #
# ===== #

FILEMANAGER = FileExplorer()
