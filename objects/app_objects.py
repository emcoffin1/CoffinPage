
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
    TempCard(i[0], i[1], i[2])
    for i in SENSOR_SETTINGS
]
WEATHERCARD = WeatherCard("Outside", "purple", True)


# =============== #
# Network Manager #
# =============== #

STORAGEMANAGER = TempStorageManager()


