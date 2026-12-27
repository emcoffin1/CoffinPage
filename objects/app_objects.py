
from .network_manager import NetworkManager
from .temp_card import TempCard, WeatherCard
from .storage_manager import TempStorageManager
from .settings_manager import SettingsManager
from config import SENSOR_SETTINGS, SETTINGS

NETWORK_MANAGER = NetworkManager()
DEVICE_INFO = []


# =================== #
# Temp Initialization #
# =================== #

SENSORS = {
    i["id"]:
    TempCard(i["name"], i["color"], i["id"])
    for i in SENSOR_SETTINGS
    if i.get("enabled", True)
}
WEATHERCARD = WeatherCard("Outside", "purple", True)


# =============== #
# Network Manager #
# =============== #

STORAGEMANAGER = TempStorageManager()


# ================ #
# SETTINGS MANAGER #
# ================ #

SETTINGSMANAGER = SettingsManager(SETTINGS)