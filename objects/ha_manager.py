"""

Designed to interface with the Home Assistant rest API in order to control HA devices

"""
from nicegui.binding import BindableProperty

from config import card_width, LOGGER, HA_CLIENT, HA_DEVICES, local_time
from imports import asyncio, datetime, httpx, timedelta, ui, webcolors
from .alert_manager import Severity

class HomeAssistantCard:
    """
    This is intented an an individual HA device object, so it will only handle
    the functions possible for the respective device
    """

    _power_on = BindableProperty()

    def __init__(self, device_settings, add_notification):
        # used for notification control
        self.add_notification = add_notification

        # Generate card info
        self.id = device_settings["id"]
        self.device_id = device_settings["device"]
        self.display_name = device_settings["display_name"]
        self.enabled = device_settings["enabled"]
        self.visible = device_settings["visible"]
        self.device_type = device_settings["configuration"]
        self.appearance = device_settings["appearance"]

        # Track the last schedule event separately from the live switch state.
        self._power_on = None
        self._power_lock = asyncio.Lock()
        self._last_schedule_event = None
        self._schedule_events = {}
        self._hard_disable_minute = None
        if self.device_type == "switch":
            try:
                self._schedule_events = self._build_schedule(device_settings)
            except (TypeError, ValueError):
                LOGGER.error("Invalid HA schedule for %s", self.device_id)


    # ===========================================
    # CARD FUNCTIONS
    # ===========================================

    def build_card(self, *, fill_slot=False):
        """
        Render a device card with the same base dimensions as a temperature card.
        """

        # Configuration variables
        rows, columns = self.appearance.get("row", 1), self.appearance.get("column", 1)
        width = "100%" if fill_slot else card_width(columns, columns - 1)
        height = "100%" if fill_slot else card_width(rows, rows - 1)
        icon = self.appearance.get("icon") or "devices"
        is_switch = self.device_type == "switch"

        # The accent represents the configured enabled flag until live HA state is wired in.
        color = (
            self.appearance.get("color_enabled") or "green"
            if self.enabled
            else self.appearance.get("color_disabled") or self.appearance.get("color-disabled") or "slate"
        )
        accent = self._appearance_color(color)
        background = self._appearance_color(self.appearance.get("background_color"), fallback="#171717")

        # The board can supply its own dimensions when the available width changes.
        with ui.card().classes(
            "ha-device-card min-h-0 min-w-0 overflow-hidden text-white"
            + (" ha-device-enabled" if self.enabled else "")
        ).style(
            f"width: {width}; height: {height}; "
            "max-width: 100%; max-height: 100%; box-sizing: border-box; "
            f"--ha-card-accent: {accent}; --ha-card-background: {background};"
        ) as card:
            with ui.element("div").classes("ha-device-content"):
                with ui.element("div").classes("ha-device-mark"):
                    ui.icon(icon)

                with ui.element("div").classes("ha-device-details"):
                    with ui.row().classes("ha-device-name min-w-0 max-w-full flex-nowrap items-center gap-1"):
                        ui.label(self.display_name).classes("ha-device-label min-w-0 font-semibold").tooltip(self.display_name)
                        if not self.enabled:
                            ui.icon("block").classes("shrink-0 text-xs text-slate-400").tooltip("Disabled in settings")

                    if is_switch:
                        self.toggle = ui.switch(value=False).props("dark dense color=teal-4").classes("ha-device-control shrink-0")
                        self.toggle.on("update:model-value", self.toggle_device, [None])
                        self.toggle.props["aria-label"] = f"Power toggle for {self.display_name}"
                        self.toggle.bind_value_from(self, "_power_on", backward=bool)

                        # Update the initial state
                        toggle = self.toggle
                        ui.timer(0, lambda: self.update_initial_state(toggle), once=True)

        return card


    # ===========================================
    # DEVICE FUNCTIONS
    # ===========================================

    async def toggle_device(self, event):
        """
        SWITCH ONLY
        forces a specific state of the switch: "on" or "off"
        """
        toggle = event.sender
        new_state = "on" if event.args else "off"
        schedule_event = self._latest_schedule_event(local_time())

        async with self._power_lock:
            changed = await self._set_power(new_state)
            if (
                changed
                and self._is_new_schedule_event(schedule_event)
                and schedule_event[1] != self._hard_disable_minute
            ):
                # An override can cover a normal event that just became due.
                self._last_schedule_event = schedule_event
            if self._power_on is not None:
                toggle.set_value(self._power_on)

    async def _set_power(self, new_state):
        """Send the same command for manual clicks and scheduled changes."""
        try:
            response = await HA_CLIENT.post(
                f"/api/services/switch/turn_{new_state}",
                json={"entity_id": self.device_id}
            )
            response.raise_for_status()
        except httpx.HTTPError as error:
            LOGGER.error("HA state change failed for %s: %s", self.device_id, error)
            return False
        state = await self._current_state()
        if state in ("on", "off"):
            self._power_on = state == "on"
            if state != new_state:
                LOGGER.warning("HA device %s reported %s after turn_%s", self.device_id, state, new_state)
                return False
        return True

    async def update_initial_state(self, toggle):
        async with self._power_lock:
            state = await self._current_state()
            if state in ("on", "off"):
                self._power_on = state == "on"
                toggle.set_value(self._power_on)

    # ===========================================
    # DEVICE SCHEDULE
    # ===========================================

    @staticmethod
    def _schedule_minute(value):
        value = str(value).strip()
        if value in ("2400", "24:00"):
            return 0
        parsed = datetime.strptime(value, "%H:%M" if ":" in value else "%H%M")
        return parsed.hour * 60 + parsed.minute

    def _build_schedule(self, device_settings):
        windows = [
            (self._schedule_minute(start), self._schedule_minute(end))
            for start, end in device_settings.get("enabled_during", [])
        ]

        def enabled_at(minute):
            # Wrapping the minutes lets a window start before midnight and end after it.
            return any((minute - start) % 1440 < (end - start) % 1440 for start, end in windows)

        events = {}
        for minute in {minute for window in windows for minute in window}:
            enabled = enabled_at(minute)
            if enabled != enabled_at(minute - 1):
                events[minute] = "on" if enabled else "off"

        # The hard cutoff wins when both rules fall on the same minute.
        hard_disable = device_settings.get("hard_disable")
        if hard_disable not in (None, ""):
            self._hard_disable_minute = self._schedule_minute(hard_disable)
            events[self._hard_disable_minute] = "off"
        return events

    def _latest_schedule_event(self, now):
        if not self._schedule_events:
            return

        today = now.date()
        minute_now = now.hour * 60 + now.minute
        # Find the last event even if startup or a delayed timer missed its exact minute.
        minute = max((minute for minute in self._schedule_events if minute <= minute_now), default=None)
        if minute is None:
            today -= timedelta(days=1)
            minute = max(self._schedule_events)
        return today, minute

    def _is_new_schedule_event(self, event):
        return event is not None and (self._last_schedule_event is None or event > self._last_schedule_event)

    async def apply_schedule(self, now):
        event = self._latest_schedule_event(now)
        async with self._power_lock:
            if not self._is_new_schedule_event(event):
                return
            _, minute = event
            if await self._set_power(self._schedule_events[minute]):
                self._last_schedule_event = event

    # ===========================================
    # HELPER FUNCTIONS
    # ===========================================

    @staticmethod
    def _appearance_color(color, fallback="#94a3b8"):
        """Resolve the app's accent names, CSS color names, or hex colors."""
        if not isinstance(color, str):
            return fallback
        color = color.strip().lower()
        accents = {"amber": "#fbbf24", "green": "#4ade80", "slate": "#94a3b8", "teal": "#2dd4bf"}
        if color in accents:
            return accents[color]
        try:
            return webcolors.normalize_hex(color) if color.startswith("#") else webcolors.name_to_hex(color)
        except ValueError:
            return fallback

    async def _current_state(self):
        """Read the current power state without changing the card settings."""
        try:
            response = await HA_CLIENT.get(f"/api/states/{self.device_id}")
            response.raise_for_status()
            return response.json()["state"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            LOGGER.error("Unable to read HA device %s: %s", self.device_id, error)
            return None
        

    # MOVE TO GLOBAL FUNCTIONS
    # @property
    # async def ha_connected(self):
    #     """
    #     Performs a check if the HA api is properly enabled
    #     """
    #     response = await self.client.get("/api")
    #     code = response.status_code
    #     if code == "200":
    #         return True
    #     else:
    #         LOGGER.error("Home Assistant API not connecting.")
    #         self.add_notification(severity=Severity.ERROR, message="Home Assistant connection not established")
    #         return False

    # async def get_entities(self):
    # """
    # Get's all entities
    # """
    #     response = await self.client.get("/api/states")
    #     if response.status_code != 200:
    #         return {}

    #     return {
    #         item["entity_id"]: item for item in response.json()
    #     }


