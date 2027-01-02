from imports import ui, run, app, background_tasks, asyncio
from config import (
    LOGGER, CARD_COLUMNS,
    CARD_WIDTH, card_width, FLUSH_INTERVALS, local_time, ASSET_ROOT, TERMINAL_CMD_ENABLE, HTTPS_ONLY
    )
from api.https_gate import HTTPSGate
from objects import SENSORS, WEATHERCARD, STORAGEMANAGER, SETTINGSMANAGER, NOTIFICATIONMANAGER, HA_DECK, PIHOLE_MANAGER, FILEMANAGER
from objects.systemstate_manager import SystemState
from services import (temperature_validity_loop, weather_update,
                        network_refresh_loop, device_info, device_cards, mesh_nodes, local_temperature_loop)



# ========= #
# File Init #
# ========= #

if HTTPS_ONLY:
    app.add_middleware(HTTPSGate)

# Connect over HTTP first so a stalled Safari WebSocket cannot delay the first click.
app.config.socket_io_js_transports = ['polling', 'websocket']

# Weather Icons
app.add_static_files('/weather-icons', 'assets/weather_icons')
app.add_static_files('/meteocons', 'assets/meteocons')
app.add_static_files("/filex-assets", str(ASSET_ROOT / "filex"))


ui.add_head_html("""
    <link href="https://fonts.googleapis.com/css2?family=Ubuntu:wght@400;500;700&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="/weather-icons/css/weather-icons.min.css">
    <link rel="stylesheet" href="/weather-icons/css/weather-icons-wind.css">
    <style>

    body {
        font-family: 'Ubuntu', sans-serif;
        background-color: #0f172a;
    }

    .dashboard-header {
        padding-top: calc(1rem + env(safe-area-inset-top, 0px));
        padding-left: calc(1rem + env(safe-area-inset-left, 0px));
        padding-right: calc(1rem + env(safe-area-inset-right, 0px));
    }

    .dashboard-nav {
        bottom: calc(1.25rem + env(safe-area-inset-bottom, 0px));
    }

    .dashboard-nav-button {
        touch-action: manipulation;
    }

    @media (hover: none) and (pointer: coarse) {
        .dashboard-header, .dashboard-nav {
            -webkit-backdrop-filter: none;
            backdrop-filter: none;
        }

        .dashboard-nav { background-color: #171717; }

        .dashboard-page .q-expansion-item__container > .q-item {
            touch-action: manipulation;
        }

        .dashboard-notification-menu {
            --q-transition-duration: 0ms !important;
        }
    }

    @media (max-width: 1199px) {
        .dashboard-page {
            min-width: 0;
            padding-left: max(1.25rem, env(safe-area-inset-left, 0px));
            padding-right: max(1.25rem, env(safe-area-inset-right, 0px));
            padding-bottom: calc(6rem + env(safe-area-inset-bottom, 0px));
        }

        .dashboard-nav { gap: 0.25rem; }
        .dashboard-nav-button { padding-inline: 0.625rem; }
    }

    @media (max-width: 639px) {
        .dashboard-page {
            padding-top: 1rem;
            padding-left: max(0.75rem, env(safe-area-inset-left, 0px));
            padding-right: max(0.75rem, env(safe-area-inset-right, 0px));
            padding-bottom: calc(5rem + env(safe-area-inset-bottom, 0px));
        }

        .dashboard-nav {
            left: calc(0.5rem + env(safe-area-inset-left, 0px));
            right: calc(0.5rem + env(safe-area-inset-right, 0px));
            bottom: calc(0.5rem + env(safe-area-inset-bottom, 0px));
            width: auto;
            translate: none;
            transform: none;
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 0;
            padding: 0.25rem;
        }

        .dashboard-nav-button {
            min-width: 0;
            min-height: 44px;
            padding: 0;
        }

        .dashboard-nav-label { display: none; }

        .section-banner { padding: 0.75rem 1rem; }
        .section-banner :is(.q-item__label, .text-2xl) {
            font-size: 1.125rem;
            line-height: 1.5rem;
        }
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

    .ha-device-card {
        container: ha-card / size;
        border: 1px solid color-mix(in srgb, var(--ha-card-accent) 32%, #22242b);
        background: linear-gradient(
            150deg, color-mix(in srgb, var(--ha-card-accent) 9%, var(--ha-card-background)),
            var(--ha-card-background) 70%
        );
        box-shadow: 0 0 12px color-mix(in srgb, var(--ha-card-accent) 14%, transparent);
        border-radius: 1.5rem;
        padding: 0.875rem;
    }

    .ha-device-card:hover {
        border-color: color-mix(in srgb, var(--ha-card-accent) 50%, #22242b);
    }

    .ha-device-card.ha-device-enabled {
        border-color: color-mix(in srgb, var(--ha-card-accent) 66%, #22242b);
        box-shadow: 0 0 18px color-mix(in srgb, var(--ha-card-accent) 48%, transparent);
    }

    /* Scale from the rendered card so a change to the base cell size also scales the content. */
    .ha-device-content {
        --mark-size: clamp(1.75rem, 35cqmin, 4.25rem);
        --name-size: clamp(0.8125rem, 10cqi, 1.125rem);
        --toggle-size: clamp(1.75rem, 25cqi, 2.375rem);
        display: grid;
        flex: 1;
        width: 100%;
        min-height: 0;
        grid-template: "icon" minmax(0, 1fr) "details" auto / minmax(0, 1fr);
        gap: 0.5rem;
    }

    .ha-device-mark {
        grid-area: icon;
        display: grid;
        place-items: center;
        align-self: start;
        width: var(--mark-size);
        aspect-ratio: 1;
        border-radius: 27%;
        background: color-mix(in srgb, var(--ha-card-accent) 12%, var(--ha-card-background));
        color: var(--ha-card-accent);
        border: 1px solid color-mix(in srgb, var(--ha-card-accent) 18%, transparent);
    }

    .ha-device-mark > .q-icon {
        font-size: calc(var(--mark-size) * 0.56);
    }

    .ha-device-details {
        grid-area: details;
        display: flex;
        align-items: center;
        justify-content: space-between;
        min-width: 0;
        gap: 0.25rem;
    }

    .ha-device-label {
        display: -webkit-box;
        -webkit-box-orient: vertical;
        -webkit-line-clamp: 2;
        overflow: hidden;
        font-size: var(--name-size);
        line-height: 1.2;
        overflow-wrap: anywhere;
    }

    .ha-device-control .q-toggle__inner {
        font-size: var(--toggle-size);
    }

    .ha-device-move {
        background: #ffffff0d;
        border-radius: 50%;
    }

    /* A short, wide card reads from the icon to the switch in a single row. */
    @container ha-card (width >= 15rem) and (height < 15rem) {
        .ha-device-content {
            --mark-size: clamp(3rem, 58cqb, 7rem);
            --name-size: clamp(1rem, 9cqb, 1.375rem);
            --toggle-size: clamp(2.25rem, 30cqb, 3rem);
            grid-template: "icon details" minmax(0, 1fr) / auto minmax(0, 1fr);
            align-items: center;
            gap: clamp(0.875rem, 5cqi, 1.75rem);
            padding-inline: 0.25rem;
        }

        .ha-device-mark { align-self: center; }
        .ha-device-details { padding-right: 1.25rem; }
    }

    /* Tall cards center the icon and stack the name and switch in the footer. */
    @container ha-card (width < 15rem) and (height >= 15rem) {
        .ha-device-content {
            --mark-size: clamp(2.5rem, 66cqi, 8rem);
            --name-size: clamp(0.875rem, 12cqi, 1.5rem);
            --toggle-size: clamp(2.125rem, 30cqi, 3.25rem);
            gap: 0.75rem;
        }

        .ha-device-mark { place-self: center; }

        .ha-device-details {
            flex-direction: column;
            gap: 0.5rem;
            text-align: center;
            padding: 0.625rem 0.5rem;
            background: #ffffff08;
            border-radius: 0.75rem;
        }
    }

    /* Large cards use a larger icon and a full-width control bar. */
    @container ha-card (width >= 15rem) and (height >= 15rem) {
        .ha-device-content {
            --mark-size: clamp(6rem, 46cqmin, 13rem);
            --name-size: clamp(1.25rem, 7cqmin, 1.875rem);
            --toggle-size: clamp(2.75rem, 16cqmin, 3.75rem);
            gap: 0.875rem;
        }

        .ha-device-mark { place-self: center; }

        .ha-device-details {
            padding: clamp(0.625rem, 4cqmin, 1.25rem);
            background: #ffffff08;
            border-radius: 0.75rem;
        }
    }

    @container ha-card (width < 6rem) and (height < 15rem) {
        .ha-device-details {
            flex-direction: column;
            align-items: flex-start;
        }
    }

    .ha-device-board-shell { container: ha-board / inline-size; }

    .ha-device-board {
        --ha-board-padding: 2.5rem;
        --ha-board-gaps: calc((var(--ha-board-columns) - 1) * 1rem);
        --ha-cell-size: min(var(--ha-base-cell), max(5.75rem,
            calc((100cqi - var(--ha-board-padding) - var(--ha-board-gaps)) / var(--ha-board-columns))));
        grid-template-columns: repeat(var(--ha-board-columns), var(--ha-cell-size));
        grid-auto-rows: var(--ha-cell-size);
    }

    /* Keep the full grid available for moving cards, even in a narrow window. */
    @container ha-board (width < 42rem) {
        .ha-device-board:not(.ha-device-board-editing) {
            display: flex;
            flex-direction: column;
            width: 100%;
            gap: 0.625rem;
            padding: 0.625rem;
        }

        .ha-device-board:not(.ha-device-board-editing) .ha-device-slot { height: 4.75rem; }

        .ha-device-board:not(.ha-device-board-editing) .ha-device-card {
            padding: 0.625rem 3.125rem 0.625rem 0.75rem;
        }

        .ha-device-board:not(.ha-device-board-editing) .ha-device-content {
            --mark-size: 2.5rem;
            --name-size: 1rem;
            --toggle-size: 2.375rem;
            grid-template: "icon details" minmax(0, 1fr) / auto minmax(0, 1fr);
            align-items: center;
            gap: 0.625rem;
            padding: 0;
        }

        .ha-device-board:not(.ha-device-board-editing) .ha-device-mark { align-self: center; }
        .ha-device-board:not(.ha-device-board-editing) .ha-device-details {
            flex-direction: row;
            align-items: center;
            padding: 0;
        }

        .ha-device-board:not(.ha-device-board-editing) .ha-device-move {
            top: 50%;
            right: 0.625rem;
            transform: translateY(-50%);
        }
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

    .fe-modal__backdrop--fullbleed {
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        background: rgba(0, 0, 0, 0.7) !important;
    }

    .fe-modal__card--fullbleed {
        width: 90vw !important;
        height: 85vh !important;
        max-width: 1200px !important;
        max-height: 85vh !important;

        border-radius: 12px !important;
        overflow: hidden !important;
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
    with ui.header().classes('dashboard-header items-center gap-3 bg-teal-950 text-white backdrop-blur-lg'):
        ui.icon('dns').classes('text-xl text-teal-300')
        ui.label("Coffin Web Server").classes('text-xl font-bold')

def navigation(active_page):
    pages = [
        ("Home", "/", 'home'),
        ("Network", "/network", "lan"),
        ("Devices", "/devices", "device_hub"),
        ("Storage", "/storage", "storage"),
        ("Notifications", None, "notifications"),
        ("Settings", "/settings", "settings"),
    ]

    with ui.element('nav').classes(
        'dashboard-nav fixed left-1/2 -translate-x-1/2 z-50 '
        'flex w-max flex-nowrap items-stretch gap-2 whitespace-nowrap '
        'bg-[#171717]/90 backdrop-blur-lg '
        'border border-slate-700 '
        'rounded-2xl px-3 py-2 '
        'shadow-xl'
    ).props('aria-label="Dashboard navigation"'):
        for name, path, icon in pages:
            selected = name == active_page
            # Page links work directly in the browser, even while NiceGUI reconnects.
            if path is None:
                nav_button = ui.button().props('flat no-caps')
            else:
                nav_button = ui.link(target=path).classes('flex items-center justify-center no-underline')
            nav_button.classes(
                'dashboard-nav-button min-w-16 flex-none px-3 py-2 rounded-xl '
                + (
                    'bg-slate-700 text-white'
                    if selected else
                    'text-slate-400 hover:bg-slate-800 hover:text-white'
                )
            )
            nav_button.props["aria-label"] = name
            if selected:
                nav_button.props["aria-current"] = "page"

            with nav_button:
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

                    ui.label(name).classes('dashboard-nav-label text-xs')

                if path is None:
                    NOTIFICATIONMANAGER.open_menu()

async def update_ha_schedules():
    now = local_time()
    await asyncio.gather(*(card.apply_schedule(now) for card in HA_DECK))


@app.on_startup
async def start_background_tasks():
    app.timer(60, PIHOLE_MANAGER.refresh, immediate=True)
    app.timer(15, update_ha_schedules, immediate=True)
    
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
        'dashboard-page w-full min-h-screen items-center p-8 pb-24 bg-slate-900 text-white'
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

    with ui.column().classes('dashboard-page w-full min-h-screen items-center p-8 pb-24 bg-slate-900'):

        # Device configuration side
        with ui.element('div').style(
            f'width: min(100%, {card_width(5,4)})'
        ).classes('flex flex-col gap-4'):


            # Node Section
            mesh_nodes({'mac': None})

            with ui.expansion(value=False).classes(
                "w-full min-w-0 overflow-hidden rounded-[40px] "
                "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
            ).props("dark header-class=section-banner :model-value=null") as pihole:
                with pihole.add_slot("header"):
                    with ui.item_section().props("avatar"):
                        ui.icon("shield").classes("text-xl")
                    with ui.item_section():
                        ui.label("Pi-hole").classes("text-2xl font-bold")
                    with ui.item_section().props("side"):
                        with ui.row().classes("items-center gap-1 text-amber-300") as blocking_timer:
                            ui.icon("timer").classes("text-lg")
                            timer_label = ui.label().classes("text-sm tabular-nums")
                        blocking_timer.tooltip("Time until Pi-hole resumes blocking")
                    with ui.item_section().props("side"):
                        blocking_switch = ui.switch(value=False).props(
                            'dark dense color=teal-4 aria-label="Pi-hole blocking"'
                        ).disable()

                stat_labels = []
                with ui.element("div").classes("grid w-full grid-cols-2 gap-3 p-4"):
                    for label in ("Queries blocked", "Percentage blocked"):
                        with ui.column().classes(
                            "min-w-0 gap-1 rounded-2xl border border-slate-700 bg-slate-800/50 p-4"
                        ):
                            ui.label(label).classes("text-sm text-slate-300")
                            stat_labels.append(ui.label("—").classes("text-2xl font-semibold text-white"))

                def update_pihole_panel():
                    stats = PIHOLE_MANAGER.stats
                    stat_labels[0].set_text(f"{stats[0]:,}" if stats is not None else "—")
                    stat_labels[1].set_text(f"{stats[1]:.1f}%" if stats is not None else "—")
                    enabled = PIHOLE_MANAGER.blocking_enabled
                    blocking_switch.set_value(enabled)
                    blocking_timer.set_visibility(enabled is False)
                    if enabled is False:
                        remaining = PIHOLE_MANAGER.blocking_seconds_remaining
                        minutes, seconds = divmod(remaining, 60) if remaining is not None else (0, 0)
                        timer_label.set_text(f"{minutes}:{seconds:02d}" if remaining is not None else "No timer")

                update_pihole_panel()
                # Only update the display here. API polling is shared by all clients.
                ui.timer(1, update_pihole_panel)
            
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

                active_device = {'name': None}
                summary_cards = {}

                def close_device_info():
                    previous = summary_cards.get(active_device['name'])
                    if previous is not None:
                        previous.set_visibility(True)
                    active_device['name'] = None
                    show_device_info(None)

                def toggle_device_info(device):
                    device_name = device['name']
                    was_selected = active_device['name'] == device_name
                    close_device_info()
                    if was_selected:
                        return

                    active_device['name'] = device_name
                    summary = summary_cards.get(device_name)
                    if summary is not None:
                        summary.set_visibility(False)
                    show_device_info(device)

                # Build the panel once so the first tap only updates its contents.
                show_device_info = device_info(close_device_info)
                device_cards(toggle_device_info, active_device, summary_cards)


    navigation('Network')


def _device_grid_cells(row, column, row_span, column_span):
    """Return the cells covered by a card, using one-based CSS grid coordinates."""
    return {(r, c) for r in range(row, row + row_span) for c in range(column, column + column_span)}


def _device_grid_layout(cards, saved_positions, columns):
    layout = {}
    occupied = set()

    def place(device_id, row, column):
        row_span, column_span = sizes[device_id]
        if row < 1 or column < 1 or column + column_span - 1 > columns:
            return False
        cells = _device_grid_cells(row, column, row_span, column_span)
        if occupied & cells:
            return False
        layout[device_id] = (row, column, row_span, column_span)
        occupied.update(cells)
        return True

    # The appearance settings control size. Placement is saved separately by device ID.
    sizes = {}
    for card in cards:
        rows = card.appearance.get('row', 1)
        width = card.appearance.get('column', 1)
        rows = rows if type(rows) is int and rows > 0 else 1
        width = width if type(width) is int and width > 0 else 1
        sizes[card.id] = (rows, min(columns, width))

    # Reserve saved positions first so CSS auto-placement cannot fill intentional gaps.
    for device_id in sizes:
        position = saved_positions.get(device_id)
        if isinstance(position, (list, tuple)) and len(position) == 2 and all(type(n) is int for n in position):
            place(device_id, *position)

    # Place new cards, or cards whose old position no longer fits, in the first free spot.
    for device_id in sizes:
        row = 1
        while device_id not in layout:
            for column in range(1, columns + 1):
                if place(device_id, row, column):
                    break
            row += 1

    return layout


@ui.page("/devices")
def devices_page():
    header()
    columns = CARD_COLUMNS['value']  # Each cell is the size of a base temperature card.
    storage_key = 'ha_device_grid_positions'
    moving_id = None

    @ui.refreshable
    def render_device_grid():
        cards = {card.id: card for card in HA_DECK if card.visible}
        if not cards:
            ui.label('No visible Home Assistant devices.').classes('text-sm text-slate-400')
            return

        positions = app.storage.general.get(storage_key, {})
        layout = _device_grid_layout(cards.values(), positions, columns)
        active_id = moving_id if moving_id in layout else None

        async def select_card(device_id=None):
            nonlocal moving_id
            moving_id = device_id
            await render_device_grid.refresh()

        async def move_card(row, column):
            # Save coordinates only. Freeze the other positions to keep the holes where they were.
            updated = {**positions, **{key: list(slot[:2]) for key, slot in layout.items()}}
            updated[active_id] = [row, column]
            app.storage.general[storage_key] = updated
            ui.notify(f'Moved to row {row}, column {column}.', type='positive')
            await select_card()

        if active_id is not None:
            name = cards[active_id].display_name or active_id.replace('_', ' ').title()
            with ui.row().classes('w-full items-center justify-between gap-2'):
                ui.label(f'Moving {name}. Choose a highlighted cell.').classes('text-sm text-teal-200')
                ui.button('Cancel', on_click=select_card).props('flat dense no-caps color=teal-4')

        # Keep the saved grid coordinates for both the board and the compact list.
        base_width = CARD_WIDTH['value']
        with ui.element('div').classes('ha-device-board-shell w-full min-w-0 overflow-x-auto pb-2'):
            # Keep the card glow inside the scroll area's clipping boundary.
            with ui.element('div').classes(
                'ha-device-board grid w-max gap-4 p-5'
                + (' ha-device-board-editing' if active_id is not None else '')
            ).style(
                f'--ha-board-columns: {columns}; --ha-base-cell: {base_width};'
            ):
                for device_id, (row, column, row_span, column_span) in sorted(
                    layout.items(), key=lambda item: item[1][:2]
                ):
                    card = cards[device_id]
                    name = card.display_name or device_id.replace('_', ' ').title()
                    with ui.element('div').classes(
                        'ha-device-slot relative min-w-0 min-h-0'
                        + (' rounded-3xl ring-2 ring-teal-400' if device_id == active_id else '')
                    ).style(
                        f'grid-row: {row} / span {row_span}; grid-column: {column} / span {column_span};'
                    ):
                        card.build_card(fill_slot=True)
                        if active_id is None:
                            ui.button('', icon='open_with', on_click=lambda key=device_id: select_card(key)).props(
                                'flat dense no-caps size=sm color=teal-4 aria-label="Move card"'
                            ).classes('ha-device-move absolute right-3 top-3 z-10').tooltip(f'Move {name}')

                if active_id is not None:
                    # Only offer destinations that can hold the whole card without moving another one.
                    occupied = set().union(*(
                        _device_grid_cells(*slot) for key, slot in layout.items() if key != active_id
                    ))
                    current_row, current_column, row_span, column_span = layout[active_id]
                    last_row = max(row + height - 1 for row, _, height, _ in layout.values())
                    for row in range(1, last_row + 2):
                        for column in range(1, columns - column_span + 2):
                            # Selecting the original anchor would leave the card where it already is.
                            if (row, column) == (current_row, current_column):
                                continue
                            if occupied & _device_grid_cells(row, column, row_span, column_span):
                                continue
                            ui.button(
                                'Move here', icon='add', on_click=lambda r=row, c=column: move_card(r, c)
                            ).props(f'flat no-caps color=teal-4 aria-label="Place at row {row}, column {column}"').classes(
                                'z-10 rounded-2xl border border-dashed border-teal-400/70 bg-teal-950/60'
                            ).style(f'grid-row: {row}; grid-column: {column};').tooltip(f'Row {row}, column {column}')

    with ui.column().classes('dashboard-page w-full min-h-screen items-center p-8 pb-24 bg-slate-900 text-white'):
        ui.label('Connected Devices').classes('text-3xl font-bold')
        # The desktop width includes the 1.25rem glow gutter on each side.
        panel_width = f'calc({card_width(columns, columns - 1)} + 2.5rem)'
        with ui.column().classes('min-w-0 gap-4').style(f'width: min(100%, {panel_width});'):
            render_device_grid()

    navigation("Devices")


@ui.page("/storage")
def storage_page():
    header()
    filex_status = None
    changing_filex = False

    with ui.column().classes(
        'dashboard-page w-full items-center gap-3'
    ):
        with ui.row().classes('w-full items-center justify-between gap-2'):
            ui.label('Storage').classes('text-2xl font-semibold text-white')
            with ui.row().classes(
                'items-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-3 py-2'
            ):
                with ui.column().classes('gap-0'):
                    ui.label('FileX').classes('text-sm font-medium text-white')
                    status_label = ui.label('Checking status…').classes('text-xs text-slate-400')
                filex_toggle = ui.switch(value=None).props(
                    'dark dense color=teal-4 aria-label="FileX server power"'
                )

        with ui.card().classes(
            'w-full bg-slate-900 p-0 overflow-hidden'
        ):

            explorer = FILEMANAGER.render()
            stopped_message = ui.label('FileX is stopped.').classes('p-4 text-sm text-slate-400')
            stopped_message.set_visibility(False)

    async def refresh_filex_status(*, after_command=False):
        nonlocal filex_status
        active = await FILEMANAGER.read_service_status()
        if changing_filex and not after_command:
            return

        previous_status = filex_status
        filex_status = active
        filex_toggle.set_value(filex_status)
        filex_toggle.set_enabled(TERMINAL_CMD_ENABLE and filex_status is not None)
        status_label.set_text({True: 'Running', False: 'Stopped'}.get(filex_status, 'Status unavailable'))
        explorer.set_visibility(filex_status is not False)
        stopped_message.set_visibility(filex_status is False)
        if previous_status is False and filex_status is True:
            ui.navigate.reload()

    async def poll_filex():
        if not changing_filex:
            await refresh_filex_status()

    async def toggle_filex(event):
        nonlocal changing_filex
        if changing_filex or not TERMINAL_CMD_ENABLE or not isinstance(event.args, bool):
            return

        changing_filex = True
        filex_toggle.disable()
        status_label.set_text('Starting…' if event.args else 'Stopping…')
        try:
            success = await FILEMANAGER.enable_filex(event.args)
            await refresh_filex_status(after_command=True)
            if not success or filex_status is not event.args:
                ui.notify('Could not confirm the FileX change. Check the server logs.', type='negative')
        finally:
            changing_filex = False

    # Browser input sends a command, while status updates only move the indicator.
    filex_toggle.on('update:model-value', toggle_filex, [None])
    ui.timer(5, poll_filex)

    navigation("Storage")


@ui.page('/settings')
def settings_page():
    """
    Configurable settings page
    """
    header()
    with ui.column().classes('dashboard-page w-full min-h-screen items-center p-8 pb-24 bg-slate-900'):

        # Heading
        ui.label('Settings').classes('text-3xl font-bold text-white')

        with ui.element('div').classes(
            'grid w-full grid-cols-1 items-start gap-4 '
            'md:grid-cols-[minmax(15rem,1fr)_minmax(0,2.5fr)]'
        ).style(f'max-width: calc({card_width(5,4)} + 19rem);'):
            with ui.column().classes('order-2 w-full min-w-0 gap-2 md:order-1'):
                SystemState().render()

            with ui.column().classes('order-1 w-full min-w-0 gap-4 md:order-2'):
                with ui.expansion("Application settings", icon="settings", value=False).classes(
                    "w-full min-w-0 overflow-hidden rounded-[40px] "
                    "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
                ).props('dark header-class=section-banner :model-value=null'):
                    with ui.column().classes("w-full gap-2 p-4"):
                        SETTINGSMANAGER.setting_card()

                with ui.expansion("Update check", icon="system_update_alt", value=False).classes(
                    "w-full min-w-0 overflow-hidden rounded-[40px] "
                    "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
                ).props('dark header-class=section-banner :model-value=null'):
                    with ui.column().classes("w-full gap-2 p-4"):
                        SETTINGSMANAGER.update_card()

                SETTINGSMANAGER.power_card()

    navigation("Settings")


if __name__ in {"__main__", "__mp_main__"}:
    ui.run(
        title="Coffin Server", host="0.0.0.0", port=8080,
        viewport="width=device-width, initial-scale=1, viewport-fit=cover",
        proxy_headers=True, forwarded_allow_ips="127.0.0.1",
    )
