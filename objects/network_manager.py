from math import ceil

from imports import httpx, os, time, ui, webcolors
import http.client, json
import pandas as pd
from .alert_manager import Severity
from config import (DECO_HOST, DECO_PASSWORD, DECO_USERNAME, 
                    DECO_REQUEST_TIMEOUT_SECONDS, LOGGER, TAILSCALE_API, 
                    PROJECT_ROOT, ASSET_ROOT, NETWORK_ICON_PX,
                    PIHOLE_CLIENT, PIHOLE_PSWD
                    )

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
    def __init__(self, add_notification):
        # Notice handler
        self.add_notifcation = add_notification

        self.host = DECO_HOST
        self.user = DECO_USERNAME
        
        self.pswd = DECO_PASSWORD
        self.verify_ssl = self._configure_deco()
        self.path = PROJECT_ROOT / "data" / "network_devices.pkl"
        self.success = True
        self._mesh_snapshot = (False, None)
                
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

        nodes = None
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
                timeout=DECO_REQUEST_TIMEOUT_SECONDS["value"]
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
                self.add_notifcation(severity=Severity.WARNING, message="Unable to load deco devices")

                
            try:
                nodes = [
                    {
                        "node_mac": node.macaddr,
                        "parent_mac": getattr(node, "parent_macaddr", None),
                        "node_ip": node.ipaddr,
                        "name": node.name or node.model or node.macaddr,
                        "node_model": node.model,
                        "node_role": node.role,
                        "node_status": node.status,
                        "hardware_version": getattr(node, "hardware_version", None),
                        "firmware_version": getattr(node, "firmware_version", None),
                        "internet_status": getattr(node, "internet_status", None),
                        "signal_2g": getattr(node, "signal_2g", None),
                        "signal_5g": getattr(node, "signal_5g", None),
                        "rx_rate_2g": getattr(node, "rx_rate_2g", None),
                        "tx_rate_2g": getattr(node, "tx_rate_2g", None),
                        "rx_rate_5g": getattr(node, "rx_rate_5g", None),
                        "tx_rate_5g": getattr(node, "tx_rate_5g", None),
                        "wired_ports": getattr(node, "wired_ports", None),
                    }
                    for node in self.router.get_mesh_nodes()
                    if node.macaddr
                ]

                LOGGER.info("Deco mesh nodes recorded")
                
            except Exception as e:
                self.success = False
                LOGGER.error(f"Unable to load deco mesh nodes; {e}")
                self.add_notifcation(severity=Severity.WARNING, message="Unable to load deco mesh nodes")

                
        except Exception as e:
            self.success = False
            LOGGER.error(f"Failed to connect to deco: {e}")
            self.add_notifcation(severity=Severity.ERROR, message="Failed to connect to deco")
            

            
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
        # Keep live topology separate from the saved client history.
        self._mesh_snapshot = (True, deco_nodes)
        tailscale_devices = self._read_tailscale()

        if deco_devices is not None and tailscale_devices is not None:
            devices = deco_devices + tailscale_devices

        else:
            return None
        LOGGER.info("Generated device list")
        
        # Update device items
        for device in devices:
            # Find existing device by name
            match = (self.devices["name"] == device["name"]) & ~self.devices["is_node"].eq(True)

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
        
        # console = Console()
        # table = Table()

        # for column in self.devices.columns:
        #     table.add_column(str(column))

        # for _, row in self.devices.iterrows():
        #     table.add_row(*[str(value) for value in row])

        # # console.print(table)

        return self._pull_rows()


    def _pull_rows(self):
        """
        Pulls each row from the device list and places in a list, only if not a node
        """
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

    def pull_nodes(self):
        """Return whether Deco was polled and the node list from its latest poll."""
        return self._mesh_snapshot

    

class DeviceCard:
    live_shadow1 = 'filter: drop-shadow(0 0 4px lime);' # For images
    live_shadow2 = 'filter: drop-shadow(0 0 6px lime) drop-shadow(0 0 8px lime);' # For icons
    dead_shadow = 'filter: none;'
                        
    def __init__(self, device_info: dict):
        self.name = device_info["name"]
        self.dev_i = self._remove_nan(device_info=device_info)
    
        
    def card(self, on_click):
        color = 'slategray'
        r,g,b = webcolors.name_to_rgb(color)
        with ui.card().classes(
            'w-full p-6 '
            'bg-[#171717] text-white '
            f'border-1 border-{color}-200 rounded-[40px] '
            f'shadow-[0_0_20px_rgba({r},{g},{b},0.25)] '
            'hover:shadow-none '
            'hover:border-transparent '       
            'cursor-pointer '         
        ) as card:

            #  Main card header
            with ui.column().classes(
                'w-full justify-between items-center'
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


        # Init collapsed
        card.on('click', lambda:on_click(self.dev_i))
        return card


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
        device = self.dev_i
        # Check that atleast one connection is available
        lan_active = device.get("deco_connected", False) and (
            device.get("wired_up") or device.get("wireless_ip")
            )

        # See if tailscale is the only connection, and if it is then see if it's actually active
        tail_active = device.get("tail_connected", False) and device.get("tail_ip")
        
        return bool(lan_active or tail_active)
        

    def _remove_nan(self, device_info:dict) -> dict:
        device_info_no_nan = {
                    key: value
                    for key, value in device_info.items()
                    if pd.notna(value)
                }
        return device_info_no_nan


class PiHoleManager:
    def __init__(self, add_notification):
        self.add_notice = add_notification
        self.stats = None
        self.blocking_enabled = None
        self._blocking_deadline = None
        self._sid = None
        self._refresh_failed = False

    async def _authenticate(self):
        response = await PIHOLE_CLIENT.post("/auth", json={"password": PIHOLE_PSWD})
        response.raise_for_status()
        session = response.json()["session"]
        if not session["valid"] or not session["sid"]:
            raise ValueError("Pi-hole did not return a valid session")
        self._sid = session["sid"]

    async def _get(self, path):
        if PIHOLE_PSWD and not self._sid:
            await self._authenticate()
        headers = {"X-FTL-SID": self._sid} if self._sid else {}
        response = await PIHOLE_CLIENT.get(path, headers=headers)
        if response.status_code == 401 and self._sid:
            self._sid = None
            await self._authenticate()
            response = await PIHOLE_CLIENT.get(path, headers={"X-FTL-SID": self._sid})
        response.raise_for_status()
        return response.json()

    async def current_stats(self):
        data = (await self._get("/stats/summary"))["queries"]
        return int(data["blocked"]), float(data["percent_blocked"])

    async def blocking_status(self):
        data = await self._get("/dns/blocking")
        status = data["blocking"]
        timer = data.get("timer")
        deadline = time.monotonic() + float(timer) if status == "disabled" and timer is not None else None
        return {"enabled": True, "disabled": False}.get(status), deadline

    async def refresh(self):
        """Refresh the shared snapshot used by every Network page."""
        try:
            stats = await self.current_stats()
            blocking_enabled, deadline = await self.blocking_status()
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as error:
            LOGGER.warning("Pi-hole refresh failed: %s", error)
            if not self._refresh_failed:
                self.add_notice(severity=Severity.ERROR, message="Could not refresh Pi-hole")
            self._refresh_failed = True
            self.stats = self.blocking_enabled = self._blocking_deadline = None
            return

        if blocking_enabled is False and self.blocking_enabled is not False:
            self.add_notice(severity=Severity.INFO, message="Pi-hole is not blocking")
        self.stats = stats
        self.blocking_enabled = blocking_enabled
        self._blocking_deadline = deadline
        self._refresh_failed = False

    @property
    def blocking_seconds_remaining(self):
        if self._blocking_deadline is not None:
            return max(0, ceil(self._blocking_deadline - time.monotonic()))
