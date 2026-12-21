from imports import os, time, ui
import http.client, json
import pandas as pd
from uuid import uuid1
from config import (DECO_HOST, DECO_PASSWORD, DECO_USERNAME, 
                    DECO_REQUEST_TIMEOUT_SECONDS, LOGGER, TAILSCALE_API, 
                    PROJECT_ROOT, ASSET_ROOT, NETWORK_ICON_PX
                    )

import sys

try:
    from tplinkrouterc6u import TPLinkDecoClient
except ImportError:  # The dashboard still works when Deco support is unused.
    TPLinkDecoClient = None

from pprint import pprint

from rich.console import Console
from rich.table import Table
        

class NetworkManager:
    """
    What do we want this to do?
    - Monitor network status
    - Monitor devices connected to the network
    - Determine same name devices and combine the connection info
    -- tailscale, deco wireless, deco wired
    - If new device is added, allow for configuration of device name
    """
    def __init__(self):
        self.host = DECO_HOST
        self.user = DECO_USERNAME
        self.pswd = DECO_PASSWORD
        self.verify_ssl = self._configure_deco()
        self.path = PROJECT_ROOT / "data" / "network_devices.pkl"
        self.success = True
                
        self._generate_dataframe()

    def _generate_dataframe(self):
        if self.path.exists():
            self.devices = pd.read_pickle(self.path)
        else:
            self.devices = pd.DataFrame(columns=[
                "id",
                "name",
                "is_node",
                "wired_ip",
                "wired_mac",
                "wireless_ip",
                "wireless_mac",
                "tail_ip",
                "tail_node_id",
                "recorded_at",
                "up",
                "down",
                "tail_connected",
                "deco_connected",
                "node_ip",
                "node_mac",
                "node_status",
                "node_role",
                "node_model"
            ])


    def save_dataframe(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.devices.to_pickle(self.path)


    def _configure_deco(self):
        if not self.host or not self.pswd:
            # No host or password
            return None

        if not self.host.startswith(("http://", "https://")):
            self.host = f"http://{self.host}"

        verify_ssl = os.environ.get("DECO_VERIFY_SSL", "true").lower() not in {
            "0", "false", "no"
        }
        return verify_ssl

    def _read_deco_devices(self):
        """
        Reads the devices on the deco network
        """
        checked_at = int(time.time() * 1000)

        nodes = []
        devices = []
                

        if self.verify_ssl is None or TPLinkDecoClient is None:
            return devices, nodes

            
        try:
            # Try connecting to the deco object
            self.router = TPLinkDecoClient(
                self.host,
                self.pswd,
                self.user,
                verify_ssl=self.verify_ssl,
                timeout=DECO_REQUEST_TIMEOUT_SECONDS
            )

            self.router.authorize()

            LOGGER.info("Deco connection initiated")

                
            try: 
                status = self.router.get_status()
                
                # Create the device items
                device_list_deco = status.devices
                
                # Store name, ip, mac, type, up, down, recorded_at
                for device in device_list_deco:
                    suffix = "wired" if device.type.value == "wired" else "wireless"
                    
                    devices.append({
                        "name": device.hostname,
                        f"{suffix}_ip": str(device._ipaddr),
                        f"{suffix}_mac": str(device._macaddr),
                        "up": device.up_speed,
                        "down": device.down_speed,
                        "recorded_at": checked_at,
                        "deco_connected": True,
                        "is_node": False
                    })

                LOGGER.info(f"Deco devices recorded")
                
            except Exception as e:
                self.success = False
                LOGGER.error(f"Unable to load deco devices: {e}")

                
            try:
                # Pull the node items
                node_list_deco = self.router.get_mesh_nodes()
                
                # Create and add the node objects
                for node in node_list_deco:
                    nodes.append(
                        {
                            "node_ip":str(node._ipaddr),
                            "node_mac":str(node._macaddr),
                            "node_model":node.model,
                            "node_role":node.role,
                            "node_status":node.status,
                            "name":node.name,
                            "is_node": True
                            
                        }
                    )

                LOGGER.info("Deco mesh nodes recorded")
                
            except Exception as e:
                self.success = False
                LOGGER.error(f"Unable to load deco mesh nodes; {e}")

                
        except Exception as e:
            self.success = False
            LOGGER.error(f"Failed to connect to deco: {e}")

            
        return devices, nodes

    def _read_tailscale(self):
        conn = http.client.HTTPSConnection("api.tailscale.com")
        headers = {
            "Authorization": f"Bearer {TAILSCALE_API}"
        }

        conn.request(
            "GET",
            "/api/v2/tailnet/-/devices?fields=nodeId,hostname,name,addresses,clientConnectivity,connectedToControl",
            headers=headers,
        )

        response = conn.getresponse()
        data = json.loads(response.read().decode("utf-8"))
                
        # print(json.dumps(data, indent=4))
        devices = []

        for device in data.get("devices", []):
            name = device.get("name").split(".")[0]
            
            # _local_ip_list = device.get("clientConnectivity", {}).get("endpoints", [])
            # local_ip = next((item for item in _local_ip_list if item.startswith("192.168")), None).split(":")[0]

            node = device.get("nodeId", "")

            ip_addr = device.get("addresses", "")[0]
            
            devices.append({
                "name": name,
                # "ip_local": local_ip, # probably won't use this, would require a bigger change to the save function
                "tail_node_id": node,
                "tail_ip": ip_addr,
                "tail_connected": device.get("connectedToControl", False),
                "is_node": False

            })

        conn.close()
       
        return devices


    def update_devices(self):
        # Set all devices to disconnected
        self.devices['tail_connected'] = False
        self.devices["deco_connected"] = False

        # Call deco devices and tailscale devices
        deco_devices, deco_nodes = self._read_deco_devices()
        tailscale_devices = self._read_tailscale()

        if deco_devices is not None and tailscale_devices is not None and deco_nodes is not None:
            devices = deco_devices + tailscale_devices + deco_nodes

        else:
            return None
        LOGGER.info("Generated device list")
        
        # Update device items
        for device in devices:
            # Find existing device by name
            match = self.devices["name"] == device["name"]

            if match.any():
                # Update existing
                for key, value in device.items():
                    if value is not None:
                        self.devices.loc[match,key] = value

            else:
                # Add new device
                device['id'] = len(self.devices)
                device['connected'] = True

                self.devices = pd.concat(
                    [self.devices, pd.DataFrame([device])],
                    ignore_index=True
                )

        self.save_dataframe()
        LOGGER.info("Saved network device to pickle")
        
        # print(self.devices.to_markdown(index=False))
        
        console = Console()
        table = Table()

        for column in self.devices.columns:
            table.add_column(str(column))

        for _, row in self.devices.iterrows():
            table.add_row(*[str(value) for value in row])

        # console.print(table)

        return self._pull_rows()


    def _pull_rows(self):
        rows = [
            row.to_dict()
            for _, row in self.devices.iterrows()
            if not row['is_node'] and 
            (
                pd.notna(row['wired_ip']) or 
                pd.notna(row['wireless_ip']) or 
                pd.notna(row['tail_ip'])
            )
        ]
        
        return rows

    

class DeviceCard:
    live_shadow1 = 'filter: drop-shadow(0 0 4px lime);' # For images
    live_shadow2 = 'filter: drop-shadow(0 0 6px lime) drop-shadow(0 0 8px lime);' # For icons
    dead_shadow = 'filter: none;'
                        
    def __init__(self, device_info: dict):
        self.name = device_info["name"]
        self.dev_i = self._remove_nan(device_info=device_info)
    
        
    def card(self):
        
        with ui.card().classes(
            'w-full max-w-5xl '
            'bg-[#171717] text-white '
            'border-1 border-white rounded-[40px] '
            'shadow-none p-6'
        ):

            #  Main card header
            with ui.column().classes(
                'w-full justify-between items-center cursor-pointer'
            ) as header:

                ui.label(self.dev_i['name']).classes(
                    'w-full text-l text-center'
                )

                with ui.row().classes(
                    'w-full justify-evenly items-center'
                ):

                    a, b, c = self._conn_status()

                    # Wifi
                    shadow = self.live_shadow2 if a else self.dead_shadow  
                    self.wifi_img = ui.icon('wifi').style(
                        f'font-size: {NETWORK_ICON_PX}px; ' \
                        f'{shadow}'
                    )
                    self.wifi_img.visible = "wireless_ip" in self.dev_i

                    # Ethernet
                    shadow = self.live_shadow2 if b else self.dead_shadow  
                    self.wired_img = ui.icon('desktop_windows').style(
                        f'font-size: {NETWORK_ICON_PX}px;' \
                        f'{shadow}'
                    )
                    self.wired_img.visible = "wired_ip" in self.dev_i

                    # Tailscale
                    shadow = self.live_shadow1 if c else self.dead_shadow  
                    self.tail_img = ui.image(ASSET_ROOT / "tailscale.png").classes(
                        f'w-[{NETWORK_ICON_PX}px] h-[{NETWORK_ICON_PX}px] object-contain'
                    ). style(f'{shadow}')
                    self.tail_img.visible = 'tail_ip' in self.dev_i


            with ui.column().classes(
                'w-full gap-4 pt-6'
            ) as details:

                ui.element('div').classes(
                    'w-full h-px bg-white/30'
                )
                self.detail_labels = {}
                for label, value in self.dev_i.items():
                    with ui.row().classes(
                        'w-full items-center gap-4'
                    ):
                        
                        ui.label(f"{label}:").classes(
                            'text-m font-bold'
                        )
                        self.detail_labels[label] = ui.label(str(value)).classes(
                            'text-m font-bold'
                        )




            # Init collapsed
            details.visible = False

            def toggle_details():
                details.visible = not details.visible

            header.on('click', toggle_details)


    def update_card(self, device_info):
        
        self.dev_i = self._remove_nan(device_info=device_info)
        a, b, c = self._conn_status()

        shadow = self.live_shadow2 if a else self.dead_shadow  
        self.wifi_img.style(
            f'font-size: {NETWORK_ICON_PX}px; ' \
            f'{shadow}'
        )
        self.wifi_img.visible = "wireless_ip" in self.dev_i

        # Ethernet
        shadow = self.live_shadow2 if b else self.dead_shadow  
        self.wired_img.style(
            f'font-size: {NETWORK_ICON_PX}px;' \
            f'{shadow}'
        )
        self.wired_img.visible = "wired_ip" in self.dev_i

        # Tailscale
        shadow = self.live_shadow1 if c else self.dead_shadow  
        self.tail_img.style(shadow)
        self.tail_img.visible = 'tail_ip' in self.dev_i


        # Update the text
        # Need to change to handle new and removed items
        for label, value in self.dev_i.items():
            if label in self.detail_labels:
                self.detail_labels[label].set_text(str(value))



        

    def _conn_status(self):
        """
        Determine which icon needs to have a drop shadow
        """
        wired_status = self.dev_i["deco_connected"]
        tail_status = self.dev_i["tail_connected"]

        # wire, wireless, tailscale
        a = b = c = 0

        if 'wireless_ip' in self.dev_i and wired_status:
            a = 1
        if 'wired_ip' in self.dev_i and wired_status:
            b = 1
        if 'tail_ip' in self.dev_i and tail_status:
            c = 1

        return a, b, c

    @property
    def is_visible(self):
        # Check that atleast one connection is available
        make_visible1 = any(
            self.dev_i.get(key) is not None
            for key in ("wireless_ip", "wired_ip", "tail_ip")
        )

        # See if tailscale is the only connection, and if it is then see if it's actually active
        make_visible2 = True
        if all(self.dev_i.get(key) is None for key in ("wireless_ip", "wired_ip")) and "tail_ip" in self.dev_i:
            if not self.dev_i['tail_connected']:
                make_visible2 = False

        return make_visible1 and make_visible2
        

    def _remove_nan(self, device_info:dict) -> dict:
        device_info_no_nan = {
                    key: value
                    for key, value in device_info.items()
                    if pd.notna(value)
                }
        return device_info_no_nan
