from imports import ui, run, app, background_tasks, webcolors, Path, SMBus, time
from config import (
    LOGGER, CARD_COLUMNS, SENSOR_SETTINGS, NETWORK_RESFRESH_RATE_S, WEATHER_INTERVAL,
    CARD_WIDTH, card_width, i2c_available, I2C_BUS, I2C_ADDRESS
    )
import traceback
from objects import TempCard, NetworkManager, DeviceCard, WeatherCard
from api import create_esp_router, parse_readings
import asyncio

# ========= #
# File Init #
# ========= #

# Weather Icons
app.add_static_files('/weather-icons', 'assets/weather_icons')
# ui.add_head_html(
#     '<link rel="stylesheet" href="/weather-icons/css/weather-icons.min.css">',
#     shared=True
# )
app.add_static_files(
    '/meteocons',
    'assets/meteocons'
)

ui.add_head_html("""
    <link href="https://fonts.googleapis.com/css2?family=Ubuntu:wght@400;500;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/weather-icons/css/weather-icons.min.css">
    <style>

    body {
                font-family: 'Ubuntu', sans-serif;
                background-color: #0f172a;
            }

    .device-grid {
        display: grid;
        grid-template-columns: repeat(2,minmax(0,1fr));
        grid-template-rows: auto;
    }

    .weather-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        grid-template-rows: auto;
        gap: 12px;
        width: 100%;
        align-items: stretch;
    }

    .weather-panel {
        min-width: 0;
        min-height: 0;
        height: auto;
        container-type: inline-size;

        background: #202b3d;
        border: 1px solid #334155;
        border-radius: 16px;
        padding: 16px;
    }
            
    .weather-icon {
        width: clamp(2rem, 40cqi, 40rem);
        height: auto;
        object-fit: contain;
    }

    .weather-temp {
        font-size: clamp(2rem, 15cqi, 4rem);
        font-weight: 700;
        line-height: 1.1;
    }

    .weather-description {
        font-size: clamp(0.8rem, 5cqi, 1.25rem);
    }

    .weather-subtext {
        font-size: clamp(0.65rem, 3.5cqi, 1.9rem);
    }

    .forecast-heading {
        font-size: clamp(0.8rem, 4cqi, 1.1rem);
        font-weight: 600;
    }

    .forecast-icon {
        font-size: clamp(1rem, 6cqi, 1.6rem);
        line-height: 1.2;
    }

    .forecast-text {
        font-size: clamp(0.65rem, 3.2cqi, 0.9rem);
        white-space: nowrap;
    }

    .weather-metric-value {
        font-size: clamp(0.85rem, 5cqi, 3rem);
        font-weight: 600;
    }

    @media (max-width: 650px) {
        .weather-grid {
            grid-template-columns: minmax(0, 1fr);
        }
    }

    </style>
""", shared=True)


# Font
# ui.add_head_html("""
#     <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">

#     <style>
#         body {
#             font-family: 'Ubuntu', sans-serif;
#         }
#     </style>
# """, shared=True)


# ====================== #
# Network Initialization #
# ====================== #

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
WEATHERCARD.pull_weather()



def update_temperature(sensor_name: str, temperature: float):
    for sensor in SENSORS:
        if sensor.sensor_name == sensor_name:
            sensor.update(temperature)
            return True

    LOGGER.warning(f"Recieved temp for unkown sensor: {sensor_name}")

    return False

def read_server_temperature():
    """Read raspberry pi cpu temp and return Fahrenheit"""
    try:
        temp_c = float(
            Path('/sys/class/thermal/thermal_zone0/temp').read_text()
        ) / 1000
        return round(temp_c * 9 / 5 + 32, 1)

    except (OSError, ValueError):
        LOGGER.exception("Unable to read server temp")
        return None

def read_i2c_temp() -> float:
    """Read the I2C temp, only works on Raspberry PI"""
    if i2c_available():
        return

    with SMBus(I2C_BUS) as bus:
        chip_id = bus.read_byte_data(I2C_ADDRESS, 0xD0)
        if chip_id != 0x58:
            raise OSError(f"Unexpected BMP280 chip id: {hex(chip_id)}")

        calibration = bus.read_i2c_block_data(
            I2C_ADDRESS, 0x88, 6
        )

        dig_t1 = int.from_bytes(bytes(calibration[0:2]), 'little')
        dig_t2 = int.from_bytes(bytes(calibration[2:4]), 'little', signed=True)
        dig_t3 = int.from_bytes(bytes(calibration[4:6]), 'little', signed=True)

        # Configure sensor
        bus.write_byte_data(I2C_ADDRESS, 0xFA, 3)

        time.sleep(0.01)

        # Read raw temp
        raw = bus.read_i2c_block_data(I2C_ADDRESS, 0xFA, 3)
        adc_temps = (
            (raw[0] << 12) |
            (raw[1] >> 4) |
            (raw[2] >> 4)
        )

        # Bosch temp compensation formula
        var1 = (
            (adc_temps / 16384.0 - dig_t1 / 1024.0)
            * dig_t2
        )
        var2 = (
            (adc_temps / 131072.0 - dig_t1 / 8192.0) ** 2
        ) * dig_t3

        temp_c = (var1 + var2) / 5120.0

        return round(temp_c, 2)



async def temperature_validity_loop():
    while True:
        try:
            for sensor in SENSORS:
                sensor._check_if_valid()

            WEATHERCARD.update_timer()

        except Exception:
            LOGGER.exception("Temp validity check failed")

        await asyncio.sleep(1)


async def server_temperature_loop():
    while True:
        temperature = await run.io_bound(read_server_temperature)
        
        if temperature is not None:
            update_temperature("Server", temperature)
        await asyncio.sleep(30)

async def i2c_temperature_loop():
    while True:
        temperature = await run.io_bound(read_i2c_temp)

        if temperature is not None:
            update_temperature('Bedroom', temperature)
        await asyncio.sleep(30)

async def weather_update():
    while True:
        WEATHERCARD.pull_weather()
        await asyncio.sleep(WEATHER_INTERVAL)

# ================== # 
# API Initializaiton #
# ================== #

app.include_router(create_esp_router(update_temperature))



async def network_refresh_loop():
    global DEVICE_INFO

    while True:
        try: 
            LOGGER.info("Refreshing network devices")

            # Run device update and get list of dictionaries containing all devices
            device_data = await run.io_bound(
                NETWORK_MANAGER.update_devices
            )

            # Log the rows as name and device object
            existing_cards = {
                card.dev_i['name']: card
                for card in DEVICE_INFO
            }

            # for each dict in the list, get the name 
            for device in device_data:
                device_id = device['name']

                # if the name is already in the existing cards list, just update that item
                if device_id in existing_cards:
                    card = existing_cards[device_id]

                    if hasattr(card, 'wifi_img'):
                        card.update_card(device)
                    else:
                        card.dev_i = device
                # else generate the new card object, create it's visual card
                # and then add it to the device list
                else:
                    new_card = DeviceCard(device)
                    DEVICE_INFO.append(new_card)
            
            LOGGER.info(f"Network refresh complete: {len(DEVICE_INFO)} devices found")
            device_cards.refresh()
            
        except Exception:
            LOGGER.exception("Network refresh failed")

        await asyncio.sleep(NETWORK_RESFRESH_RATE_S)

@ui.refreshable
def device_cards(on_click, selected_device=None):
    # Display network devices
    if not DEVICE_INFO:
        ui.label('Loading network devices...')

    else:
        with ui.element('div').classes(
            'grid w-full gap-2 p-3 '
            'grid-cols-[repeat(auto-fit,minmax(145px,1fr))]'
            ):
            for device in DEVICE_INFO:
                if (device.is_visible and device.dev_i['name'] != selected_device):
                    device.card(on_click)

def device_info(device, on_close):
    """Generates additional info for cards"""

    # Content breakdown
    name = device['name']

    wired_up = device['wired_ip'] if 'wired_ip' in device else None
    wired_max = device['wired_mac'] if 'wired_mac' in device else None

    wireless_ip = device['wireless_ip'] if 'wireless_ip' in device else None
    wireless_mac = device['wireless_mac'] if 'wireless_mac' in device else None

    tail_ip = device['tail_ip'] if 'tail_ip' in device else None

    up = device['up'] if 'up' in device else None
    down = device['down'] if 'down' in device else None

    color = 'slategray'
    r,g,b = webcolors.name_to_rgb(color)
                
    # Build card
    with ui.card().classes(
        'w-full bg-[#171717] text-white '
        f'border-1 border-{color}-200 rounded-[40px] '
        f'shadow-[0_0_20px_rgba({r},{g},{b},0.25)] '
        'hover:shadow-none '
        'hover:border-transparent '       
        'cursor-pointer '
        ) as info_card:
        with ui.row().classes('w-full flex-nowrap gap-2 items-stretch'):
            # Left column: name, up, down
            with ui.column().classes('w-1/2 justify-start items-start'):
                ui.label(text=name).classes("text-slategray text-3xl")
                ui.separator().classes('w-3/4 bg-slate-500').style('height: 1px')

                with ui.row().classes("w-full"):
                    ui.label(text=f'UP: {up}mbps').classes('text-white text-l')
                    ui.label(text=f'DOWN: {down}mbps').classes('text-white text-l')

            # Vertical separator
            ui.separator().props('vertical').style(
                'width: 1px; align-self: stretch'
            ).classes('bg-slate-200')
            
            # Right column: info
            with ui.column().classes('w-1/2'):
                ui.label("right")

    info_card.on("click", on_close)


def header():
    with ui.header().classes('items-center justify-between bg-[#171717]/90 backdrop-blur-lg '):
        ui.label("Coffin Web Server").classes('text-xl font-bold')

        # with ui.row():
        #     ui.link('Homepage', '/')
        #     ui.link('Backup data', '/about')

def navigation(active_page):
    pages = [
        ("Home", "/", 'home'),
        ("Network", "/network", "lan"),
        ("Settings", "/settings", "settings")
    ]

    with ui.element('div').classes(
       'fixed bottom-5 left-1/2 -translate-x-1/2 z-50 '
        'flex items-center gap-2 '
        'bg-[#171717]/90 backdrop-blur-lg '
        'border border-slate-700 '
        'rounded-2xl px-3 py-2 '
        'shadow-xl'
    ):
        for name, path, icon in pages:
            selected = name == active_page

            with ui.button(
                on_click=lambda p=path: ui.navigate.to(p)
            ).props('flat no-caps').classes(
                'min-w-16 px-3 py-2 rounded-xl'
                + (
                    'bg-slate-700 text-white'
                    if selected else
                    'text-slate-400 hover:bg-slate-800 hover:text-white'
                )
            ):

                with ui.column().classes('items-center gap-1'):
                    ui.icon(icon).classes('text-xl')
                    ui.label(name).classes('text-xs')

@app.on_startup
def start_background_tasks():
    background_tasks.create(
        network_refresh_loop(),
        name='network-refresh'
    )

    background_tasks.create(
        temperature_validity_loop(),
        name='temperature-validity'
    )

    background_tasks.create(
        server_temperature_loop(),
        name='server-temperature'
    )

    background_tasks.create(
        i2c_temperature_loop(),
        name='i2c-temperature'
    )

@ui.page('/')
def main_page():
    header()

    # Full page structure (top-bottom)
    with ui.column().classes(
        'w-full min-h-screen items-center p-8 pb-24 bg-slate-900 text-white'
    ):

        # Homepage label
        ui.label('Homepage').classes('text-3xl font-bold')

        with ui.element('div').classes(
            f'flex flex-col max-w-[{card_width(5,4)}] gap-4'
        ):
            # Sensor Grid container
            with ui.row().classes(
                # f'gap-4 w-full max-w-[{card_width(5,4)}] justify-center flex-wrap'
                f'gap-4 max-w-[{card_width(5,4)}] justify-center flex-wrap'
                ):
                current_column = 0
                
                for sensor in SENSORS:
                    with ui.element('div').classes(f'flex-1 min-w-[{card_width(2,0)}] max-w-[calc(5*{CARD_WIDTH})]'):
                        sensor.card()

                    
                    if current_column >= CARD_COLUMNS:
                        current_column = 0
            with ui.row().classes(
                        f'gap-4 w-full max-w-[{card_width(5,4)}] items-center justify-center flex-wrap'
                        ):
                with ui.element('div').classes('w-full min-w-0'):
                    WEATHERCARD.card()
                


    navigation("Home")



@ui.page('/network')
def network():
    header()

    with ui.column().classes('w-full min-h-screen items-center p-8 pb-24 bg-slate-900'):
        ui.label('Network').classes('text-3xl font-bold')

        ui.label(
            'This is a demonstration of a multi-page NiceGUI application.'
        )

        with ui.card().classes('w-96'):
            ui.label('Application Information').classes('text-xl font-bold')
            ui.label('Framework: NiceGUI')
            ui.label('Language: Python')
            ui.label('Pages: 2')

        ui.button(
            'Return to Dashboard',
            on_click=lambda: ui.navigate.to('/')
        )


        # Device configuration side
        with ui.element('div').style(
            f'width: min(100%, {card_width(5,4)})'
        ).classes(f'max-w-[{card_width(5,4)}] gap-4'):
            color = 'green'
            r,g,b = webcolors.name_to_rgb(color)
            with ui.column().classes(
                f'w-full min-w-0 '
                'items-center bg-slate-900 '
                'overflow-hidden '
                f'border-2 border-{color}-500/50 rounded-[40px] '
                f'shadow-[0_0_20px_rgba({r},{g},{b},0.25)] '
                'hover:shadow-transparent'
                ):
                # Header
                with ui.row().classes(
                        'w-full items-center justify-between bg-teal-500 '
                        'px-10 pt-4 pb-4 flex-nowrap'
                    ):
                    ui.label("Network Overview").classes('text-2xl font-bold text-white')

                    with ui.dialog() as dialog, ui.card():
                        ui.label("Device Configuration")
                        ui.label("Configure the names of the devices here")
                        ui.button("Close", on_click=dialog.close)
                
                    ui.button(text="Configure", on_click=dialog.open)

                # Info card
                with ui.column().classes('w-full gap-2') as info_container:
                    pass

                active_device = {'name': None}

                def close_device_info():
                    info_container.clear()
                    active_device['name'] = None
                    device_cards.refresh(toggle_device_info, None)

                def toggle_device_info(device):
                    
                    device_name = device['name']

                    # Same device clicked, close
                    if active_device['name'] == device_name:
                        close_device_info()
                        return

                    info_container.clear()
                    active_device['name'] = device_name

                    with info_container:
                        device_info(device, close_device_info)

                    device_cards.refresh(toggle_device_info, active_device['name'])


                # Individual cards
                device_cards(toggle_device_info, active_device['name'])


    navigation('Network')

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Coffin Server", host='0.0.0.0', port=8080)