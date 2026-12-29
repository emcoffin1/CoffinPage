import re

from imports import app, asyncio, ui, webcolors, run
from config import LOGGER, NETWORK_RESFRESH_RATE_S, pacific_time
from objects.app_objects import NETWORK_MANAGER, DEVICE_INFO, NOTIFICATIONMANAGER
from objects import DeviceCard, Severity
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
            NOTIFICATIONMANAGER.add_notification(severity=Severity.ERROR, message="Network refresh failed")
            LOGGER.exception("Network refresh failed")

        mesh_nodes.refresh()
        await asyncio.sleep(NETWORK_RESFRESH_RATE_S["value"])


def _mesh_diagram(nodes_by_id):
    diagram = [
        'flowchart LR',
        'classDef main fill:#123b38,stroke:#2dd4bf,color:#f0fdfa,stroke-width:2px',
        'classDef satellite fill:#172334,stroke:#475569,color:#e2e8f0',
        'classDef offline fill:#281d27,stroke:#be6477,color:#fecdd3',
        'linkStyle default stroke:#629992,stroke-width:1.5px',
    ]
    id_by_mac = {node['node_mac']: node_id for node_id, node in nodes_by_id.items()}

    for node_id, node in nodes_by_id.items():
        # Use plain display text so router names cannot introduce Mermaid syntax.
        name = ' '.join(re.sub(r"[^\w .()'/+-]", ' ', node['name']).split()) or 'Deco'
        is_main = node['node_role'] == 'master'
        style = 'main' if is_main else 'satellite'
        icon = 'router' if is_main else 'wifi_tethering'
        if (node['node_status'] or '').lower() in ('disconnected', 'offline'):
            style = 'offline'
            icon = 'wifi_off'
        diagram.append(f'''{node_id}("<span class='material-icons'>{icon}</span>{name}"):::{style}''')

    for node_id, node in nodes_by_id.items():
        parent_id = id_by_mac.get(node['parent_mac'])
        if parent_id and parent_id != node_id:
            diagram.append(f'{parent_id} --- {node_id}')

    return '\n'.join(diagram)


@ui.refreshable
def mesh_nodes(selection):
    with ui.column().classes(
        'w-full gap-0 overflow-hidden rounded-[40px] border-2 border-teal-500/40 '
        'bg-slate-900 text-white shadow-lg'
    ):
        with ui.row().classes('section-banner w-full items-center gap-3'):
            ui.icon('hub').classes('text-xl')
            ui.label('Mesh overview').classes('text-2xl font-bold')
        _render_mesh_body(selection)


def _render_mesh_body(selection):
    checked, nodes = NETWORK_MANAGER.pull_nodes()
    with ui.column().classes('w-full gap-2 p-3'):
        if not nodes:
            if not checked:
                message = 'Loading mesh nodes…'
            elif nodes is None:
                message = 'Deco mesh status unavailable.'
            else:
                message = 'No mesh nodes reported.'
            ui.label(message).classes('text-sm text-slate-400')
            return

        nodes_by_id = {f'deco{index}': node for index, node in enumerate(nodes)}
        nodes_by_mac = {node['node_mac']: node for node in nodes}
        if selection['mac'] not in nodes_by_mac:
            selection['mac'] = None

        def show_details(mac):
            selection['mac'] = mac
            details.clear()
            if mac in nodes_by_mac:
                with details:
                    _mesh_node_details(nodes_by_mac[mac], nodes_by_mac)

        def select_node(event):
            node = nodes_by_id.get(event.node_id)
            if node:
                mac = node['node_mac']
                show_details(None if selection['mac'] == mac else mac)

        with ui.element('div').classes(
            'w-full max-h-44 overflow-auto rounded-xl border border-slate-800 bg-[#101722] p-1'
        ).style('background-image: radial-gradient(#253343 1px, transparent 1px); background-size: 14px 14px;'):
            ui.mermaid(
                _mesh_diagram(nodes_by_id),
                config={
                    'securityLevel': 'strict',  # NiceGUI attaches its own click handler.
                    'theme': 'base',
                    'htmlLabels': True,
                    'themeVariables': {'darkMode': True, 'fontFamily': 'system-ui', 'fontSize': '13px'},
                    'themeCSS': '.nodeLabel .material-icons { font-size: 17px; vertical-align: middle; margin-right: 6px; }',
                    'flowchart': {
                        'useMaxWidth': False, 'curve': 'basis', 'diagramPadding': 8,
                        'nodeSpacing': 14, 'rankSpacing': 32, 'padding': 8,
                    },
                },
                on_node_click=select_node,
            ).classes('mx-auto w-fit')
        details = ui.column().classes('w-full gap-0')
        show_details(selection['mac'])


def _mesh_node_details(node, nodes_by_mac):
    status = node['node_status'] or 'Unknown'
    status_color = {
        'connected': 'bg-emerald-500/10 text-emerald-300',
        'disconnected': 'bg-red-500/10 text-red-300',
    }.get(status.lower(), 'bg-slate-700 text-slate-200')
    parent_mac = node['parent_mac']
    parent_name = nodes_by_mac.get(parent_mac, {}).get('name', parent_mac)
    role = {'master': 'Main Deco', 'slave': 'Satellite'}.get(node['node_role'], node['node_role'])
    fields = [
        ('Model', node['node_model']), ('Role', role),
        ('Uplink node', parent_name), ('IP address', node['node_ip']),
        ('MAC address', node['node_mac']), ('Internet', node['internet_status']),
        ('Hardware', node['hardware_version']), ('Firmware', node['firmware_version']),
        ('Wired ports', node['wired_ports']),
    ]
    for band, suffix in (('2.4 GHz', '2g'), ('5 GHz', '5g')):
        signal = node[f'signal_{suffix}']
        rx_rate = node[f'rx_rate_{suffix}']
        tx_rate = node[f'tx_rate_{suffix}']
        metrics = []
        if signal is not None:
            metrics.append(f'{signal} dBm')
        if rx_rate is not None:
            metrics.append(f'RX {rx_rate}')
        if tx_rate is not None:
            metrics.append(f'TX {tx_rate}')
        if metrics:
            fields.append((f'{band} backhaul', ' · '.join(metrics)))

    with ui.card().classes('w-full gap-3 rounded-2xl border border-slate-700 bg-[#171717] p-4'):
        with ui.row().classes('w-full items-center justify-between gap-2'):
            ui.label(node['name']).classes('min-w-0 break-words text-lg font-semibold text-white')
            ui.label(status.title()).classes(f'rounded-full px-2.5 py-1 text-xs {status_color}')
        with ui.element('div').classes('grid w-full grid-cols-2 gap-x-4 gap-y-3 border-t border-slate-800 pt-3'):
            for label, value in fields:
                if value not in (None, ''):
                    with ui.column().classes('min-w-0 gap-0'):
                        ui.label(label).classes('text-xs text-slate-400')
                        ui.label(value).classes('break-words text-sm text-slate-100')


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

