from imports import os, logging, Path, subprocess, json, datetime, ZoneInfo, httpx
from dotenv import load_dotenv
from urllib.parse import urlsplit

# {
#         "id": "server-cpu",
#         "name": "Server",
#         "color": "orange",
#         "enabled": true,
#         "source": {
#             "type": "cpu"
#         },
#         "interval_seconds": 30
#     }

PROJECT_ROOT = Path(__file__).resolve().parents[0]
ASSET_ROOT = PROJECT_ROOT / "assets"
DATA_ROOT = PROJECT_ROOT / "data"
SETTINGS_PATH = PROJECT_ROOT / "settings.json"
SENSORS_PATH = PROJECT_ROOT / "sensors.json" 
NOTICE_PATH = PROJECT_ROOT / "notifications.jsonl"

with open(SETTINGS_PATH, "r") as file:
    SETTINGS = json.load(file)

TIME_ZONE = SETTINGS.get("TIME_ZONE", {"value": "America/Los_Angeles"})

# == Storage
RETENTION_SECONDS = 300
FLUSH_INTERVALS = SETTINGS['FLUSH_INTERVALS']
BATCH_SIZE = SETTINGS['BATCH_SIZE']

# == Logging

load_dotenv()

HTTPS_ONLY = os.environ.get("HTTPS_ONLY", "false").strip().lower() == "true"
TERMINAL_CMD_ENABLE = os.environ.get("ENABLE_TERMINAL_CMDS").strip().lower() == "true"

LOG_LEVEL = SETTINGS['LOG_LEVEL']
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL["value"]),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

LOGGER = logging.getLogger("CoffinLogger")



with open(SENSORS_PATH, "r") as file:
    SENSOR_SETTINGS = json.load(file)


CARD_COLUMNS = SETTINGS['CARD_COLUMNS']
CARD_WIDTH = SETTINGS["CARD_WIDTH"]
TEMP_VALIDITY_TIMEOUT_SEC = SETTINGS.get("TEMP_VALIDITY_TIMEOUT_SEC", {"value": 90})

DECO_REQUEST_TIMEOUT_SECONDS = SETTINGS["DECO_REQUEST_TIMEOUT_SECONDS"]
DECO_HOST = os.environ.get("DECO_HOST").strip().rstrip("/")
DECO_PASSWORD = os.environ.get("DECO_PASSWORD")
DECO_USERNAME = os.environ.get("DECO_USERNAME", "admin").strip() or "admin"
TAILSCALE_API = os.environ.get("TAILSCALE_API")
NETWORK_RESFRESH_RATE_S = SETTINGS['NETWORK_REFRESH_RATE']
NETWORK_ICON_PX = 20

LAT = SETTINGS["LAT"]
LON = SETTINGS["LON"]
WEATHER_INTERVAL = SETTINGS["WEATHER_UPDATE_INTERVAL_SEC"]


# ===========================================
# HOME ASSISTANT
# ===========================================

HA_TOKEN = os.environ.get("HA_TOKEN")
HA_URL = os.environ.get("HA_URL")
HA_CLIENT = httpx.AsyncClient(
            base_url=HA_URL,
            headers={
                "Authorization": f"Bearer {HA_TOKEN}",
                "Content-Type": "application/json"
            },
            timeout=5.0
        )
HA_DEVICES = SETTINGS["HOME_ASSISTANT_DEVICES"]["devices"]


# ===========================================
# PIHOLE
# ===========================================

PIHOLE_URL = (os.environ.get("PIHOLE_URL", "").strip() or "http://pi.hole/api").rstrip("/")
if not urlsplit(PIHOLE_URL).path:
    PIHOLE_URL += "/api"

PIHOLE_CLIENT = httpx.AsyncClient(
    base_url=PIHOLE_URL,
    timeout=5.0
)
PIHOLE_PSWD = os.environ.get("PIHOLE_PSWD")

# ===========================================
# FILEX
# ===========================================

FILEX_URL = os.environ.get("FILEX_URL")
FILEX_TOKEN = os.environ.get("FILEX_TOKEN")



WEATHER_CODES = {
    0:  ["Clear sky", "clear-day", "clear-night", "wi-day-sunny", "wi-night-clear"],
    1:  ["Mainly clear", "mostly-clear-day", "mostly-clear-night", "wi-day-sunny", "wi-night-clear"],
    2:  ["Partly cloudy", "partly-cloudy-day", "partly-cloudy-night", "wi-day-cloudy", "wi-night-alt-cloudy"],
    3:  ["Overcast", "overcast", "overcast", "wi-cloudy", "wi-cloudy"],

    45: ["Fog", "fog-day", "fog-night", "wi-day-fog", "wi-night-fog"],
    48: ["Rime fog", "fog-day", "fog-night", "wi-day-fog", "wi-night-fog"],

    51: ["Light drizzle", "drizzle", "drizzle", "wi-sprinkle", "wi-sprinkle"],
    53: ["Moderate drizzle", "drizzle", "drizzle", "wi-sprinkle", "wi-sprinkle"],
    55: ["Dense drizzle", "drizzle", "drizzle", "wi-sprinkle", "wi-sprinkle"],
    56: ["Freezing drizzle", "sleet", "sleet", "wi-rain-mix", "wi-rain-mix"],
    57: ["Freezing drizzle", "sleet", "sleet", "wi-rain-mix", "wi-rain-mix"],

    61: ["Slight rain", "partly-cloudy-day-rain", "partly-cloudy-night-rain", "wi-day-rain", "wi-night-alt-rain"],
    63: ["Moderate rain", "rain", "rain", "wi-rain", "wi-rain"],
    65: ["Heavy rain", "extreme-rain", "extreme-rain", "wi-rain", "wi-rain"],
    66: ["Freezing rain", "sleet", "sleet", "wi-rain-mix", "wi-rain-mix"],
    67: ["Freezing rain", "sleet", "sleet", "wi-rain-mix", "wi-rain-mix"],

    71: ["Slight snow", "partly-cloudy-day-snow", "partly-cloudy-night-snow", "wi-day-snow", "wi-night-alt-snow"],
    73: ["Moderate snow", "snow", "snow", "wi-snow", "wi-snow"],
    75: ["Heavy snow", "snow", "snow", "wi-snow", "wi-snow"],
    77: ["Snow grains", "snow", "snow", "wi-snow", "wi-snow"],

    80: ["Slight rain showers", "partly-cloudy-day-rain", "partly-cloudy-night-rain", "wi-day-showers", "wi-night-alt-showers"],
    81: ["Moderate rain showers", "rain", "rain", "wi-showers", "wi-showers"],
    82: ["Heavy rain showers", "extreme-rain", "extreme-rain", "wi-showers", "wi-showers"],

    85: ["Slight snow showers", "partly-cloudy-day-snow", "partly-cloudy-night-snow", "wi-day-snow", "wi-night-alt-snow"],
    86: ["Heavy snow showers", "snow", "snow", "wi-snow", "wi-snow"],

    95: ["Thunderstorm", "thunderstorms-day", "thunderstorms-night", "wi-day-thunderstorm", "wi-night-alt-thunderstorm"],
    96: ["Thunderstorm with hail", "thunderstorms-day-hail", "thunderstorms-night-hail", "wi-day-storm-showers", "wi-night-alt-storm-showers"],
    99: ["Thunderstorm with heavy hail", "thunderstorms-extreme", "thunderstorms-extreme", "wi-storm-showers", "wi-storm-showers"]
}

def weather_html(link: str, size: str = "3rem"):
    return f'<i class="wi {link} forecast-icon" style="font-size: {size};"></i>'

def meteocon_image(icon: str):
    return f'/meteocons/fill/{icon}.svg'

def card_width(units:float, gaps:float) -> str:
    return f'calc({units} * {CARD_WIDTH["value"]} + {gaps} * 1rem)'

def i2c_available(bus: int) -> bool:
    try:
        Path(f"/dev/i2c-{bus}").stat()
    except FileNotFoundError:
        return False
    return True

def git_command(*args):
    return subprocess.run(
        ["git", *args],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True
    )

def terminal_command(*args):
    return subprocess.run(
        args,
        cwd=PROJECT_ROOT
    )

def local_time():
    return datetime.now(ZoneInfo(TIME_ZONE["value"]))
