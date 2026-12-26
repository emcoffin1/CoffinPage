
from .network_manager import NetworkManager
from .temp_card import TempCard, WeatherCard
from .storage_manager import TempStorageManager
from config import SENSOR_SETTINGS

NETWORK_MANAGER = NetworkManager()
DEVICE_INFO = []


# =================== #
# Temp Initialization #
# =================== #

SENSORS = [
    TempCard(i["name"], i["color"])
    for i in SENSOR_SETTINGS
]
WEATHERCARD = WeatherCard("Outside", "purple", True)


# =============== #
# Network Manager #
# =============== #

STORAGEMANAGER = TempStorageManager()


