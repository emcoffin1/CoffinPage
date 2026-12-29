
from .network_manager import NetworkManager
from .temp_card import TempCard, WeatherCard
from .storage_manager import TempStorageManager
from .settings_manager import SettingsManager
from .alert_manager import AlertManager
from config import SENSOR_SETTINGS, SETTINGS




# ===========================================
# NOTIFICATION MANAGER
# ===========================================

NOTIFICATIONMANAGER = AlertManager()


# ===========================================
# NETWORK MANAGER
# ===========================================

NETWORK_MANAGER = NetworkManager(NOTIFICATIONMANAGER.add_notification)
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
WEATHERCARD = WeatherCard("Outside", "purple", NOTIFICATIONMANAGER.add_notification)


# =============== #
# STORAGE Manager #
# =============== #

STORAGEMANAGER = TempStorageManager(add_notification=NOTIFICATIONMANAGER.add_notification)


# ================ #
# SETTINGS MANAGER #
# ================ #

SETTINGSMANAGER = SettingsManager(SETTINGS, add_notification=NOTIFICATIONMANAGER.add_notification)

