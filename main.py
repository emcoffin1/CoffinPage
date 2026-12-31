from imports import ui, run, app, background_tasks, asyncio
from config import (
    LOGGER, CARD_COLUMNS,
    CARD_WIDTH, card_width, FLUSH_INTERVALS
    )
from objects import SENSORS, WEATHERCARD, STORAGEMANAGER, SETTINGSMANAGER, NOTIFICATIONMANAGER
from services import (temperature_validity_loop, weather_update,
                        network_refresh_loop, device_info, device_cards, mesh_nodes, local_temperature_loop)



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

    .section-banner {
        background: rgba(4, 47, 46, 0.6);
        color: white;
        padding: 1rem 1.5rem;
    }

    .section-banner .q-icon {
        color: #5eead4;
    }

    .section-banner .q-item__label {
        font-size: 1.5rem;
        line-height: 2rem;
        font-weight: 700;
    }

    .ha-device-editor-input,
    .ha-device-editor-input .q-field__inner,
    .ha-device-editor-input .q-field__control,
    .ha-device-editor-input .q-field__control-container,
    .ha-device-editor-input textarea.q-field__native {
        height: 100%;
        min-height: 0;
    }

    .ha-device-editor-input textarea.q-field__native {
        resize: none;
        font-family: monospace;
    }

    .notification-scroll {
        scrollbar-width: thin;
        scrollbar-color: #3b9e92 #0f172a;
    }

    .notification-scroll:hover {
        scrollbar-color: #5eead4 #0f172a;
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
        font-size: clamp(2rem, 35cqi, 4rem);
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

async def storage_flush_loop():
    while True:
        await run.io_bound(STORAGEMANAGER.flush)
        await asyncio.sleep(FLUSH_INTERVALS["value"])

def header():
    with ui.header().classes('items-center gap-3 bg-teal-950 text-white backdrop-blur-lg'):
        ui.icon('dns').classes('text-xl text-teal-300')
        ui.label("Coffin Web Server").classes('text-xl font-bold')

def navigation(active_page):
    pages = [
        ("Home", "/", 'home'),
        ("Network", "/network", "lan"),
        ("Storage", "/storage", "storage"),
        ("Notifications", None, "notifications"),
        ("Settings", "/settings", "settings"),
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
            on_click = None if path is None else (lambda p=path: ui.navigate.to(p))
            
            with ui.button(
                on_click=on_click
            ).props('flat no-caps').classes(
                'min-w-16 px-3 py-2 rounded-xl'
                + (
                    'bg-slate-700 text-white'
                    if selected else
                    'text-slate-400 hover:bg-slate-800 hover:text-white'
                )
            ):

                with ui.column().classes('items-center gap-1'):
                    # ui.icon(icon).classes('text-xl')

                    with ui.element("div").classes("relative"):
                        ui.icon(icon).classes("text-xl")

                        if path is None:  # Notifications is the only item without a page
                            badge = ui.badge("", color=None).props("floating rounded")

                            def update_badge():
                                unread = sum(
                                    not notice.get("acknowledged", False)
                                    for notice in NOTIFICATIONMANAGER.active_notifications
                                )
                                badge.set_text(str(unread))
                                badge.set_visibility(unread > 0)
                                badge.classes(replace=NOTIFICATIONMANAGER.worse_notice)

                            update_badge()
                            ui.timer(1.0, update_badge)

                    ui.label(name).classes('text-xs')

                if path is None:
                    NOTIFICATIONMANAGER.open_menu()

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

    # background_tasks.create(
    #     server_temperature_loop(),
    #     name='server-temperature'
    # )

    # background_tasks.create(
    #     i2c_temperature_loop(),
    #     name='i2c-temperature'
    # )

    background_tasks.create(
        local_temperature_loop(),
        name="local-update"
    )
    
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

        base_width = CARD_WIDTH["value"]

        with ui.element('div').classes(
            f'flex flex-col gap-4'
        ).style(f'width: min(100%, {card_width(5,4)})'):
            
            with ui.row().classes('w-full gap-4 flex-wrap'):
                current_column = 0
                
                for sensor in SENSORS.values():
                    with ui.element('div').style(f'flex: 1 1 {base_width}; min-width: min(100%, {base_width});'):
                        sensor.card()

                    
                    if current_column >= CARD_COLUMNS["value"]:
                        current_column = 0
            with ui.row().classes(
                        f'gap-4 w-full max-w-[{card_width(5,4)}] items-center justify-center flex-wrap'
                        ):
                with ui.element('div').classes('w-full min-w-0'):
                    rendered_at = None

                    @ui.refreshable
                    def render_weather():
                        nonlocal rendered_at
                        # Render the latest forecast from the background updater.
                        rendered_at = WEATHERCARD.time_of_update
                        if rendered_at is None:
                            ui.label('Weather data still loading...')
                            return

                        WEATHERCARD.card()
                        WEATHERCARD.update_timer()

                    def refresh_weather_if_updated():
                        # Rebuild this section only when a forecast finishes loading.
                        if WEATHERCARD.time_of_update != rendered_at:
                            render_weather.refresh()

                    render_weather()
                    # Keep the page timer outside the section it refreshes.
                    ui.timer(1.0, refresh_weather_if_updated)
                


    navigation("Home")



@ui.page('/network')
def network_page():
    header()

    with ui.column().classes('w-full min-h-screen items-center p-8 pb-24 bg-slate-900'):

        # Device configuration side
        with ui.element('div').style(
            f'width: min(100%, {card_width(5,4)})'
        ).classes('flex flex-col gap-4'):


            # Node Section
            mesh_nodes({'mac': None})
            
            # Device Section
            with ui.column().classes(
                'w-full min-w-0 items-center overflow-hidden rounded-[40px] '
                'border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg'
                ):
                # Header
                with ui.row().classes('section-banner w-full items-center justify-between gap-3'):
                    with ui.row().classes('items-center gap-3'):
                        ui.icon('devices').classes('text-xl')
                        ui.label("Device overview").classes('text-2xl font-bold')

                    with ui.dialog() as dialog, ui.card():
                        ui.label("Device Configuration")
                        ui.label("Configure the names of the devices here")
                        ui.button("Close", on_click=dialog.close)
                
                    ui.button(text="Configure", on_click=dialog.open).props(
                        'outline dense no-caps color=teal-3'
                    ).classes('rounded-xl px-3')

                # Info card, pass is due to it being empty on init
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


@ui.page("/storage")
def storage_page():
    header()

    navigation("Storage")


@ui.page('/settings')
def settings_page():
    """
    Configurable settings page
    """
    header()
    with ui.column().classes('w-full min-h-screen items-center p-8 pb-24 bg-slate-900'):

        # Heading
        ui.label('Settings').classes('text-3xl font-bold text-white')

        # Settings primary container
        # Device configuration side
        # with ui.element('div').style(
        #     f'width: min(100%, {card_width(5,4)})'
        # ).classes(f'max-w-[{card_width(5,4)}] gap-4'):
        
        with ui.element('div').classes(
                    f'flex flex-col gap-4'
                ).style(f'width: min(100%, {card_width(5,4)})'):
        

            # Applicaiton Settings dropdown 
            with ui.expansion("Application settings", icon="settings", value=False).classes(
                "w-full min-w-0 overflow-hidden rounded-[40px] "
                "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
            ).props('dark header-class=section-banner'):
                with ui.column().classes("w-full gap-2 p-4"):
                    SETTINGSMANAGER.setting_card()

            # Update check
            with ui.expansion("Update check", icon="system_update_alt", value=False).classes(
                "w-full min-w-0 overflow-hidden rounded-[40px] "
                "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
            ).props('dark header-class=section-banner'):
                with ui.column().classes("w-full gap-2 p-4"):
                    SETTINGSMANAGER.update_card()

    navigation("Settings")


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(title="Coffin Server", host='0.0.0.0', port=8080)
