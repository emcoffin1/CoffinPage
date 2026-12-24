from imports import ui, run, app, background_tasks, webcolors, asyncio
from config import (
    LOGGER, CARD_COLUMNS,
    CARD_WIDTH, card_width, FLUSH_INTERVALS
    )
from objects import SENSORS, WEATHERCARD, STORAGEMANAGER 
from services import (temperature_validity_loop, 
                        server_temperature_loop, i2c_temperature_loop, weather_update,
                        network_refresh_loop, device_info, device_cards)


# ========= #
# File Init #
# ========= #

# Weather Icons
app.add_static_files('/weather-icons', 'assets/weather_icons')
app.add_static_files('/meteocons', 'assets/meteocons')

ui.add_head_html("""
    <link href="https://fonts.googleapis.com/css2?family=Ubuntu:wght@400;500;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/weather-icons/css/weather-icons.min.css">
    <link rel="stylesheet" href="/weather-icons/css/weather-icons-wind.css">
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
        grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr));
        gap: 12px;
        width: 100%;
        align-items: stretch;
    }

    .weather-panel {
        min-width: 0;
        min-height: 0;
        height: auto;
        container-type: inline-size;

        background: #171717;
        border: 1px solid #334155;
        border-radius: 40px;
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
        color: #94a3b8;
    }

    .forecast-text {
        font-size: clamp(0.65rem, 3.2cqi, 0.9rem);
        white-space: nowrap;
    }

    .weather-metric-value {
        font-size: clamp(0.85rem, 10cqi, 3rem);
        font-weight: 600;
    }

    .weather-metric-icons {
        font-size: clamp(0.85rem, 7cqi, 2rem);
        color: #94a3b8;
    }

    @media (max-width: 650px) {
        .weather-grid {
            grid-template-columns: minmax(0, 1fr);
        }
    }

    </style>
""", shared=True)


# ================== # 
# API Initializaiton #
# ================== #

# app.include_router(create_esp_router(update_temperature))

async def storage_flush_loop():
    while True:
        await run.io_bound(STORAGEMANAGER.flush)
        await asyncio.sleep(FLUSH_INTERVALS)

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
async def start_background_tasks():
    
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

    # if WEATHERCARD.c_df:
    background_tasks.create(
        weather_update(),
        name='weather-update'
    )

    background_tasks.create(
        storage_flush_loop(),
        name="storage-flush"
    )


@app.on_shutdown
async def shutdown():
    await run.io_bound(STORAGEMANAGER.flush)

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
                    with ui.element('div').classes(f'flex-none min-w-[{card_width(2,0)}] max-w-[calc(5*{CARD_WIDTH})]'):
                        sensor.card()

                    
                    if current_column >= CARD_COLUMNS:
                        current_column = 0
            with ui.row().classes(
                        f'gap-4 w-full max-w-[{card_width(5,4)}] items-center justify-center flex-wrap'
                        ):
                with ui.element('div').classes('w-full min-w-0'):
                    WEATHERCARD.pull_weather()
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