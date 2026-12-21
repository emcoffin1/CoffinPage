from imports import ui, run, app, background_tasks
from config import (
    LOGGER, CARD_COLUMNS, SENSOR_SETTINGS, NETWORK_RESFRESH_RATE_S, WEATHER_INTERVAL,
    CARD_WIDTH, card_width 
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
ui.add_head_html(
    '<link rel="stylesheet" href="/weather-icons/css/weather-icons.min.css">',
    shared=True
)
app.add_static_files(
    '/meteocons',
    'assets/meteocons'
)

ui.add_head_html("""
    <style>
    .weather-icon svg * {
        animation-duration: 15s !important;
    }
    </style>
""", shared=True)


# Font
ui.add_head_html("""
    <link href="https://fonts.googleapis.com/css2?family=Roboto:wght@400;500;700&display=swap" rel="stylesheet">

    <style>
        body {
            font-family: 'Ubuntu', sans-serif;
        }
    </style>
""", shared=True)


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
            sensor.update(temperature, True)
            return True

    LOGGER.warning(f"Recieved temp for unkown sensor: {sensor_name}")

    return False

async def temperature_validity_loop():
    while True:
        try:
            for sensor in SENSORS:
                sensor._check_if_valid()

            WEATHERCARD.update_timer()

        except Exception:
            LOGGER.exception("Temp validity check failed")

        await asyncio.sleep(1)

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
def device_cards():
    # Display network devices
    if not DEVICE_INFO:
        ui.label('Loading network devices...')

    else:
        with ui.grid(columns=CARD_COLUMNS).classes('gap-2 p-3'):
            for device in DEVICE_INFO:
                if device.is_visible:
                    device.card()

def navigation():
    with ui.header().classes('items-center justify-between'):
        ui.label("Webpage app test").classes('text-xl font-bold')

        with ui.row():
            ui.link('Homepage', '/')
            ui.link('Backup data', '/about')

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

@ui.page('/')
def main_page():
    navigation()

    # Full page structure (top-bottom)
    with ui.column().classes(
        'w-full min-h-screen items-center p-8 bg-slate-900 text-white'
    ):

        # Homepage label
        ui.label('Homepage').classes('text-3xl font-bold')

        # Sensor Grid container
        with ui.row().classes(
            f'gap-4 w-full max-w-[{card_width(5,4)}] justify-center flex-wrap border-1'
            ):
            current_column = 0
            
            for sensor in SENSORS:
                span = 4 if sensor.wide else 1
                with ui.element('div').classes(f'flex-1 min-w-[{card_width(2,0)}] max-w-[calc(5*{CARD_WIDTH})]'):
                    sensor.card()

                
                if current_column >= CARD_COLUMNS:
                    current_column = 0
        with ui.row().classes(
                    f'gap-4 w-full max-w-[{card_width(5,4)}] justify-center flex-wrap border-1'
                    ):
            with ui.element('div').classes(f'flex-1 min-w-[{card_width(2,0)})] max-w-[calc(6*{CARD_WIDTH})]'):
                WEATHERCARD.card()
            
            
        with ui.card().classes('w-96'):
            ui.label('System Status').classes('text-xl font-bold')
            ui.label("Application is running")
            ui.badge('Online', color='green')

        ui.button(
            'Visit Backup data', on_click=lambda: ui.navigate.to('/about')
        )




@ui.page('/about')
def about():
    navigation()

    with ui.column().classes('w-full items-center p-8'):
        ui.label('About').classes('text-3xl font-bold')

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
        with ui.column().classes(
                'w-full items-center bg-slate-900 '
                'rounded-[40px] overflow-hidden'
            ):
            with ui.row().classes(
                    'w-full items-center justify-between bg-teal-500 '
                    'px-10 pt-4 pb-4'
                ):
                ui.label("Network Overview").classes('text-2xl font-bold text-white')

                with ui.dialog() as dialog, ui.card():
                    ui.label("Device Configuration")
                    ui.label("Configure the names of the devices here")
                    ui.button("Close", on_click=dialog.close)
            
                ui.button(text="Configure", on_click=dialog.open)
            device_cards()
        

if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Coffin Server", host='0.0.0.0', port=8080)