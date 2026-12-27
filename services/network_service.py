from imports import app, asyncio, ui, webcolors, run
from config import LOGGER, NETWORK_RESFRESH_RATE_S
from objects.app_objects import NETWORK_MANAGER, DEVICE_INFO
from objects import DeviceCard
from services import update_temperature
from api.esp_api import create_esp_router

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

        await asyncio.sleep(NETWORK_RESFRESH_RATE_S["value"])

@ui.refreshable
def device_cards(on_click, selected_device=None):
    # Display network devices
    if not DEVICE_INFO:
        ui.label('Loading network devices...').classes('text-white text-3xl')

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

    wired_ip = device['wired_ip'] if 'wired_ip' in device else None
    wired_mac = device['wired_mac'] if 'wired_mac' in device else None
    
    wireless_ip = device['wireless_ip'] if 'wireless_ip' in device else None
    wireless_mac = device['wireless_mac'] if 'wireless_mac' in device else None

    tail_ip = device['tail_ip'] if 'tail_ip' in device else None

    deco_conn = device['deco_connected'] if "deco_connected" in device else None
    tail_conn = device["tail_connected"] if 'tail_connected' in device else None

    up = device['up'] if 'up' in device else None
    down = device['down'] if 'down' in device else None

    color = 'slategray'
    r,g,b = webcolors.name_to_rgb(color)
            
    # Build card
    with ui.card().classes(
        'w-full bg-[#171717] text-white '
        f'border border-{color}-200 rounded-[30px] '
        f'shadow-[0_0_20px_rgba({r},{g},{b},0.25)] '
        'hover:shadow-none hover:border-transparent '
        'cursor-pointer p-5'
    ) as info_card:

        # Header
        with ui.row().classes('w-full items-center justify-between'):
            ui.label(name).classes('text-2xl font-semibold')

        ui.separator().classes('bg-gray-700')

        # Speed indicators
        with ui.grid(columns=2).classes('w-full gap-2'):
            for label, value, icon, icon_color in [
                ('UPLOAD', up, 'arrow-up', 'text-blue-400'),
                ('DOWNLOAD', down, 'arrow-down', 'text-emerald-400')
            ]:
                with ui.column().classes(
                    'bg-[#222222] rounded-xl p-3 gap-1'
                ):
                    with ui.row().classes('items-center gap-1'):
                        ui.icon(icon).classes(icon_color)
                        ui.label(label).classes(
                            'text-xs text-gray-400 font-semibold'
                        )

                    ui.label(f'{value} Mbps').classes(
                        'text-xl font-semibold'
                    )

        # Connection information
        ui.label('NETWORK CONNECTIONS').classes(
            'text-xs text-gray-400 font-semibold mt-2'
        )

        with ui.column().classes(
            'w-full bg-[#222222] rounded-xl p-3 gap-2'
        ):
            if wired_ip and wired_mac:
                with ui.row().classes('w-full items-center justify-between'):
                    ui.label('WIRED').classes('text-sm font-semibold')
                    ui.label('Connected' if deco_conn else 'Disconnected').classes(
                        'text-sm text-green-400' if deco_conn else 'text-red-400'
                    )
                ui.label(f'IP: {wired_ip}').classes('text-sm')
                ui.label(f'MAC: {wired_mac}').classes('text-sm')

            if wireless_ip and wireless_mac:
                ui.separator().classes('bg-gray-700')
                with ui.row().classes('w-full items-center justify-between'):
                    ui.label('WIRELESS').classes('text-sm font-semibold')
                    ui.label('Connected' if deco_conn else 'Disconnected').classes(
                        'text-sm text-green-400' if deco_conn else 'text-red-400'
                    )
                ui.label(f'IP: {wireless_ip}').classes('text-sm')
                ui.label(f'MAC: {wireless_mac}').classes('text-sm')

            if tail_ip:
                ui.separator().classes('bg-gray-700')
                with ui.row().classes('w-full items-center justify-between'):
                    ui.label('TAILSCALE').classes('text-sm font-semibold')
                    ui.label('Connected' if tail_conn else 'Disconnected').classes(
                        'text-sm text-green-400' if tail_conn else 'text-red-400'
                    )
                ui.label(f'IP: {tail_ip}').classes('text-sm')

    info_card.on("click", on_close)

