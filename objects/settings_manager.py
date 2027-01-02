import re
from enum import StrEnum
from tempfile import TemporaryDirectory
from threading import Lock

from imports import json, ui, run, partial, Path
from config import SETTINGS_PATH, git_command, LOGGER, terminal_command, TERMINAL_CMD_ENABLE
from .alert_manager import Severity
from .ha_manager import HomeAssistantCard


class DeviceType(StrEnum):
    SWITCH = "switch"

    def template(self, name: str) -> dict:
        """Combine the shared device fields with the options for this type."""
        display_name = name.strip()
        device_id = re.sub(r"[^a-z0-9]+", "_", display_name.lower()).strip("_")
        if not device_id:
            raise ValueError("Enter a device name with at least one letter or number.")

        return {
            "id": device_id,
            "type": "HA_item",
            "device": f"{self.value}.{device_id}",
            "display_name": display_name,
            "enabled": False,
            "visible": True,
            "configuration": self.value,
            "appearance": {
                "icon": "power",
                "row": 1,
                "column": 1,
                "color_enabled": "amber",
                "color-disabled": "slate",
                "background_color": "#171717",
            },
            **self._type_fields(),
        }

    def _type_fields(self) -> dict:
        match self:
            case DeviceType.SWITCH:
                return {"enabled_during": [], "hard_disable": "2400"}
            case _:
                raise NotImplementedError(f"No device template for {self.value}")


class SettingsManager:
    """
    Meant to handle all settings within the settings page
     Current functionality:
     - Display and edit settings.json
     - Perform various git operations
    """
    def __init__(self, settings, add_notification, *, ha_deck):
        self.settings = settings
        self.ha_deck = ha_deck
        self._git_lock = Lock()

        # Notification manager 
        self.add_notification = add_notification

    # ===========================================
    # CARD BUILDER
    # ===========================================

    def setting_card(self):
        fields = {}
        for key, setting in self.settings.items():
            if setting.get("type") == "list":
                self.item_list_display(setting["devices"], description=setting["desc"])
                continue

            options = setting['opt']
            
            
            with ui.element("div").classes(
                "grid w-full grid-cols-1 gap-3 px-2 py-3 "
                "border-b border-slate-800 last:border-b-0 "
                "sm:grid-cols-[minmax(0,1fr)_9rem] sm:items-center"
            ):
                with ui.column().classes("min-w-0 gap-1"):
                    ui.label(key.replace("_", " ").title()).classes(
                        "text-base font-medium text-slate-100"
                    )
                    ui.label(setting["desc"]).classes(
                        "text-sm text-slate-400 leading-snug"
                    )

                if options:
                    field = ui.select(options=options, value=setting["value"])

                else:
                    field = ui.number(value=setting['value'])

                field.props(
                        "outlined dense dark bg-color=grey-9 color=teal-4"
                    ).classes("w-full")

                fields[key] = field

        ui.button("SAVE", on_click=lambda: self._save_form(fields)).classes('w-full rounded-[40px]')


    def update_card(self):
        """
        Card to contain all controls over the check for update functionality
        """
        check_label = "Check for updates"
        checking_label = "Checking for updates…"

        async def update_check():
            button.disable()
            button.set_text(checking_label)
            button.props('loading aria-busy="true"')
            try:
                system_result, settings_result = await run.io_bound(
                    self._get_update_status
                )

                statuses = {
                    0: ("No changes", "bg-emerald-500/10 text-emerald-300"),
                    1: ("Changes available", "bg-amber-500/10 text-amber-300"),
                }

                update_result_section.clear()
                with update_result_section, ui.element("div").classes(
                    "mt-3 grid w-full grid-cols-1 gap-2 sm:grid-cols-2"
                ):
                    for label, result, pull, push in (
                        ("System", system_result, self.update_confirmation, None),
                        ("Settings", settings_result, self.pull_settings_confirmation, self.push_settings_confirmation),
                    ):
                        text, color = statuses.get(
                            result, ("Check failed", "bg-red-500/10 text-red-300")
                        )
                        with ui.column().classes(
                            "w-full gap-3 rounded-xl border border-slate-800 "
                            "bg-slate-900/50 px-3 py-2"
                        ):
                            with ui.row().classes("w-full items-center justify-between gap-2"):
                                ui.label(label).classes("text-sm font-medium text-slate-100")
                                ui.label(text).classes(
                                    f"rounded-full px-2.5 py-1 text-xs font-medium {color}"
                                )
                            with ui.row().classes("w-full justify-end gap-2"):
                                ui.button("Pull", icon="download", on_click=partial(pull, update_check)).props(
                                    "outline dense no-caps color=teal-4"
                                ).classes("rounded-lg px-3")
                                if label == "Settings":
                                    ui.button("Push", icon="upload", on_click=partial(push, update_check)).props(
                                        "outline dense no-caps color=teal-4"
                                    ).classes("rounded-lg px-3")

            finally:
                button.props(remove="loading aria-busy")
                button.set_text(check_label)
                button.enable()

            
        with ui.column().classes("w-full gap-0"):
            with ui.row().classes("w-full justify-end gap-2"):
                button = ui.button(
                    check_label, icon="refresh", on_click=update_check
                ).props("unelevated no-caps color=teal-8").classes(
                    "w-full sm:w-auto rounded-xl px-4"
                )
                with button.add_slot("loading"):
                    ui.spinner(size="1em").classes("mr-2")
                    ui.label(checking_label)
            update_result_section = ui.column().classes("w-full min-w-0 gap-0")


    def power_card(self):
        with ui.expansion("Server power", icon="power_settings_new", value=False).classes(
            "w-full min-w-0 overflow-hidden rounded-[40px] "
            "border-2 border-teal-500/40 bg-slate-900 text-white shadow-lg"
        ).props("dark header-class=section-banner :model-value=null"):
            with ui.element("div").classes("grid w-full grid-cols-1 gap-3 p-4 sm:grid-cols-2"):
                for label, icon, color, description, handler in (
                    ("Restart", "restart_alt", "amber-4", "Briefly takes the dashboard offline.", self.restart_server),
                    ("Shut down", "power_settings_new", "red-4", "Stays offline until powered on.", self.shutdown_server),
                ):
                    with ui.column().classes(
                        "w-full gap-2 rounded-2xl border border-slate-700 bg-slate-800/50 p-3"
                    ):
                        ui.label(description).classes("text-sm text-slate-300")
                        ui.button(label, icon=icon, on_click=handler).props(
                            f"outline no-caps color={color}"
                        ).classes("w-full rounded-xl")


    @ui.refreshable_method
    def item_list_display(self, device_list, *, description=""):
        """Show Home Assistant devices in a two-column grid."""
        with ui.expansion("HA Devices", value=True).props(
            'dark dense default-opened expand-icon-toggle header-class="px-0" :model-value=null'
        ).classes("w-full border-t border-slate-800") as section:
            with section.add_slot("header"):
                with ui.item_section():
                    ui.label("HA Devices").classes("text-base font-medium text-slate-100")
                    if description:
                        ui.label(description).classes("text-sm text-slate-400")
                with ui.item_section().props("side"):
                    ui.button(icon="add", on_click=self._new_ha_item_prompt).props(
                        'flat round dense color=teal-4 aria-label="Add device"'
                    ).tooltip("Add device")

            with ui.element("div").classes(
                "mb-3 grid w-full grid-cols-2 gap-2 rounded-2xl border "
                "border-slate-700 bg-slate-900/40 p-2"
            ):
                if not device_list:
                    ui.label("No devices configured").classes("col-span-2 px-2 py-1 text-sm text-slate-400")

                for device in device_list:
                    name = device["id"].replace("_", " ").title()
                    with ui.row().classes(
                        "w-full min-w-0 flex-nowrap items-center gap-1 rounded-xl "
                        "border border-slate-700/70 bg-slate-800/50 py-1 pl-2 pr-1 sm:pl-3"
                    ):
                        ui.label(name).classes("min-w-0 flex-1 truncate text-sm text-slate-100")
                        ui.button(
                            icon="edit",
                            on_click=lambda device=device: self.open_device_edit(device, original_id=device["id"]),
                        ).props(
                            'flat round dense size=sm color=teal-4 aria-label="Edit device"'
                        ).classes("shrink-0").tooltip("Edit device")
                        ui.button(icon="close", on_click=lambda device_id=device['id']: self._delete_ha_device(device_id)).props(
                            'flat round dense size=sm color=grey-5 aria-label="Remove device"'
                        ).classes("shrink-0").tooltip("Remove device")


    def _delete_ha_device(self, device_id):
        """
        Uses the device ID to delete the device
        """
        # Access the items we need
        ha_settings = self.settings["HOME_ASSISTANT_DEVICES"]
        devices = ha_settings["devices"]

        # Isolate the items we want to keep
        keep = [device for device in devices if device['id'] != device_id]

        # Ensure the size isn't the same, we're supposed to be deleting things
        if len(keep) >= len(devices):
            LOGGER.error(f"Failed to delete device: {device_id}. Device ID isn't found")
            self.add_notification(severity=Severity.ERROR, message="Cannot delete HA device, ID not found")
            raise ValueError("Device not found")

        # Now generate the new settings item
        updated_settings = {
            **self.settings,
            "HOME_ASSISTANT_DEVICES": {**ha_settings, "devices": keep}
        } 

        # Replace the file only after the full JSON has been written successfully.
        with TemporaryDirectory(dir=SETTINGS_PATH.parent) as directory:
            temporary_path = Path(directory) / SETTINGS_PATH.name
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump(updated_settings, file, indent=4, allow_nan=False)
            temporary_path.replace(SETTINGS_PATH)

        # Now update the devices list
        devices[:] = keep
        self.ha_deck[:] = [card for card in self.ha_deck if card.id != device_id]
        self.item_list_display.refresh()

    def _new_ha_item_prompt(self):
        field_props = "outlined dense dark bg-color=grey-9 color=teal-4 hide-bottom-space"
        with ui.dialog() as editor, ui.card().classes(
            "gap-4 rounded-2xl border border-slate-700 bg-slate-900 p-5 text-white"
        ).style("width: min(28rem, 90vw);"):
            ui.label("New HA Item").classes("text-lg font-bold text-slate-100")

            name = ui.input(label="Name").props(field_props).classes("w-full")
            dev_type = ui.select(
                options=[device_type.value for device_type in DeviceType],
                value=DeviceType.SWITCH.value,
                label="Type",
            ).props(field_props).classes("w-full")

            def create_draft():
                try:
                    device = DeviceType(dev_type.value).template(name.value or "")
                except ValueError as error:
                    ui.notify(str(error), type="warning")
                    return

                editor.close()
                self.open_device_edit(device)

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=editor.close).props("flat no-caps")
                ui.button("Create draft", on_click=create_draft).props("unelevated no-caps color=teal-8")

        editor.open()



    def open_device_edit(self, device, *, original_id=None):
        """
        Opens a dialog box to edit the device json item
        """

        with ui.dialog() as editor, ui.card().classes(
            "rounded-2xl bg-slate-900 text-white"
        ).style(
            "display: grid; grid-template-rows: auto minmax(0, 1fr) auto; "
            "width: min(36rem, 90vw); height: min(38rem, 85dvh); "
            "resize: both; overflow: auto; "
            "min-width: min(20rem, 90vw); max-width: 90vw; "
            "min-height: min(24rem, 85dvh); max-height: 85dvh;"
        ):
            ui.label("Edit HA Device").classes("text-lg text-white font-bold")

            device_text = ui.textarea(
                label="Device configuration",
                value=json.dumps(device, indent=4),
            ).props("outlined dark hide-bottom-space").classes("ha-device-editor-input w-full")

            def save_device():
                try:
                    # Read the current editor text so changes to the draft are saved too.
                    updated_device = json.loads(device_text.value)
                    self._save_ha_device(updated_device, original_id=original_id)
                except json.JSONDecodeError:
                    ui.notify("Device configuration must be valid JSON.", type="warning")
                    return
                except ValueError as error:
                    ui.notify(str(error), type="warning")
                    return
                except OSError:
                    LOGGER.exception("Could not save HA device")
                    ui.notify("Could not save HA device.", type="negative")
                    return

                # Only close the editor and refresh the list once the save succeeds.
                editor.close()
                self.item_list_display.refresh()
                ui.notify("Device saved", type="positive")

            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=editor.close).props("flat no-caps")
                ui.button("Save", on_click=save_device).props("unelevated no-caps color=teal-8")

        editor.open()


    # ===========================================
    # SETTINGS.json MANAGEMENT
    # ===========================================

    def _save_ha_device(self, updated_device, *, original_id=None):
        """Append a new device or replace an existing device by its original ID."""
        # Validate the editable JSON before changing the saved settings.
        if not isinstance(updated_device, dict):
            raise ValueError("Device configuration must be a JSON object.")
        device_id = updated_device.get("id")
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError("Device configuration must include a nonempty ID.")

        ha_settings = self.settings["HOME_ASSISTANT_DEVICES"]
        devices = ha_settings["devices"]
        index = None
        if original_id is not None:
            # Use the original ID so an edit can rename the device in place.
            index = next((i for i, device in enumerate(devices) if device["id"] == original_id), None)
            if index is None:
                raise ValueError("The original device is no longer in the list.")
        if any(device["id"] == device_id for i, device in enumerate(devices) if i != index):
            raise ValueError("Another device already uses that ID.")

        # Build the card before saving so a missing field cannot leave the deck out of sync.
        try:
            card = HomeAssistantCard(updated_device, self.add_notification)
        except KeyError as error:
            raise ValueError(f"Device configuration must include {error.args[0]}.") from error

        # Build a copy so a failed write leaves the live settings intact.
        updated_devices = devices.copy()
        if index is None:
            updated_devices.append(updated_device)
        else:
            updated_devices[index] = updated_device
        updated_settings = {**self.settings, "HOME_ASSISTANT_DEVICES": {**ha_settings, "devices": updated_devices}}

        # Replace the file only after the full JSON has been written successfully.
        with TemporaryDirectory(dir=SETTINGS_PATH.parent) as directory:
            temporary_path = Path(directory) / SETTINGS_PATH.name
            with temporary_path.open("w", encoding="utf-8") as file:
                json.dump(updated_settings, file, indent=4, allow_nan=False)
            temporary_path.replace(SETTINGS_PATH)

        # Keep the same list object so the settings grid can refresh from it.
        devices[:] = updated_devices
        if index is None:
            self.ha_deck.append(card)
        else:
            self.ha_deck[index] = card

    def _save_form(self, fields):
        """
        Save the current settings form
        """
        updated = {key: setting.copy() for key, setting in self.settings.items()}
        for key, field in fields.items():
            value = field.value

            if value is None or (isinstance(value, str) and not value.strip()):
                continue

            updated[key]['value'] = value

        try:
            with open(SETTINGS_PATH, "w") as file:
                json.dump(updated, file, indent=4)
        except OSError:
            LOGGER.exception("Could not save settings")
            ui.notify("Could not save settings", type="negative")
            return

        # Keep existing dictionaries 
        for key in fields:
            self.settings[key]["value"] = updated[key]["value"]

        LOGGER.info("Settings saved")
        ui.notify(message="Settings saved!", type="positive")
            

    def _load_settings(self):
         """
         Returns the currently saved settings.json
         """
         with open(SETTINGS_PATH, "r") as file:
              return json.load(file)


    # ===========================================
    # GIT DIFF HELPERS
    # ===========================================

    def check_git_for_update(self):
        """
        Checks git (minus the settings) for a difference
        Run when a 'check for updates' command is given
        Returns an int: 0: same, 1: is different, 2: error
        """
        if self._fetch_check() == 2:
                    return 2
        
        try:
            diff = git_command(
                "diff",
                "--quiet",
                "origin/main",
                "--",
                ".",
                "':(exclude)settings.json"
            )

            return diff.returncode
        
        except Exception:
            LOGGER.exception(f"Global diff check failed: {Exception}")
            return 2
            

    def _check_setting_dif_git_local(self) -> int:
        """
        Assess if there is a difference between the local and the git settings
        Returns an int:  0 = same, 1 = diff, 2 = Error
        """
    
        if self._fetch_check() == 2:
            return 2

        try: 
            diff = git_command(
                "diff",
                "--quiet",
                "origin/main",
                "--",
                "settings.json"
            ) 

            return int(diff.returncode)
        except Exception:
            LOGGER.exception(f"Settings diff check failed: {Exception}")
            return 2


    def _fetch_check(self):
        """
        Helper command for a common call
        """
        fetch = git_command("fetch", "origin")
        if fetch.returncode != 0:
            LOGGER.error(f"Error performing a git fetch: {fetch.stderr}")
            return 2
        else:
            return 0


    def _get_update_status(self):
        try:
            if self._fetch_check() != 0:
                return 2,2

            system = git_command(
            "diff", "--quiet", "origin/main",
            "--", ".", ":(exclude)settings.json",
            )
            settings = git_command(
                "diff", "--quiet", "origin/main",
                "--", "settings.json",
            )
            return system.returncode, settings.returncode
        except OSError:
            LOGGER.exception("Could not check for updates")
            return 2,2


    # ===========================================
    # PUSH PULL FUNCTIONS
    # ===========================================

    def settings_push(self):
        """
        Pushes the new saved settings
        """
        with self._git_lock:
            commit = git_command("commit", "--only", "-m", "Update settings (system initialized)", "--", "settings.json")
            if commit.returncode != 0:
                return commit

            return git_command("push", "origin", "main")

    async def push_settings_confirmation(self, refresh):
        """
        Prompts for settings update (push)
        """
        with ui.dialog().props("persistent") as dialog, ui.card():
            ui.label("Confirm Settings Update").classes("text-xl font-bold")
            ui.label("This will update the settings on the GIT repo, and will have no effect on local settings.\nThis is recommended if you've updated your local settings already, and would like them to be persistent.\nWould you like to proceed?")    

            with ui.row().classes('w-full justify-end'):
                ui.button("Cancel", on_click=lambda: dialog.submit(False))
                ui.button("Confirm", on_click=lambda: dialog.submit(True))

        if await dialog:
            results = await run.io_bound(self.settings_push)
            
            if results.returncode == 0:
                ui.notify("Settings pushed", type='positive')
            
            else:
                LOGGER.warning("Settings push failed: %s", results.stderr or results.stdout)
                ui.notify("Settings push failed. Check the logs", type='negative')

            await refresh()
       

    def settings_pull(self):
        """
        Pulls new settings from git
        """
        with self._git_lock:
            fetch = git_command("fetch", "origin")
            if fetch.returncode != 0:
                return fetch
            return git_command('restore', "--source=origin/main", "--worktree", "--", 'settings.json')


    async def pull_settings_confirmation(self, refresh):
        """
        Prompts for settings update (pull)
        """
        with ui.dialog().props("persistent") as dialog, ui.card():
            ui.label("Confirm Settings Update").classes("text-xl font-bold")
            ui.label("This will update the settings on the local repo, pulling from the system mandated settings.\nThis will wipe your local settings.\nWould you like to proceed?")    

            with ui.row().classes('w-full justify-end'):
                ui.button("Cancel", on_click=lambda: dialog.submit(False))
                ui.button("Confirm", on_click=lambda: dialog.submit(True))

        
        if await dialog:
            results = await run.io_bound(self.settings_pull)
            
            if results.returncode == 0:
                ui.notify("Settings pulled", type='positive')
            
            else:
                LOGGER.warning("Settings pull failed: %s", results.stderr or results.stdout)
                ui.notify("Settings pull failed. Check the logs", type='negative')
                
            await refresh()
        
    def update_pull(self):
        """Fast-forward the application without replacing the local settings file."""
        with self._git_lock:
            before = git_command("rev-parse", "HEAD")
            if before.returncode != 0:
                return before, False
            fetch = git_command("fetch", "origin", "main")
            if fetch.returncode != 0:
                return fetch, False
            target = git_command("rev-parse", "refs/remotes/origin/main")
            if target.returncode != 0:
                return target, False

            result = self._merge_system_update(before.stdout.strip(), target.stdout.strip())
            if result.returncode != 0:
                return result, False
            after = git_command("rev-parse", "HEAD")
            return after, before.stdout.strip() != after.stdout.strip()

    def _merge_system_update(self, before, target):
        already_current = git_command("merge-base", "--is-ancestor", target, before)
        if already_current.returncode == 0:
            return git_command("merge", "--ff-only", target)
        if already_current.returncode != 1:
            return already_current

        settings = ("--", "settings.json")
        changed = git_command("diff", "--quiet", before, target, *settings)
        if changed.returncode == 0:
            return git_command("merge", "--ff-only", target)
        if changed.returncode != 1:
            return changed

        staged = git_command("diff", "--cached", "--quiet", before, *settings)
        if staged.returncode not in (0, 1):
            return staged
        original_index = before
        if staged.returncode == 1:
            snapshot = git_command("write-tree")
            if snapshot.returncode != 0:
                return snapshot
            original_index = snapshot.stdout.strip()

        # Match the incoming settings entry in Git's index only. Git can then
        # fast-forward the other paths without checking out settings.json.
        prepared = git_command("restore", f"--source={target}", "--staged", *settings)
        if prepared.returncode != 0:
            return prepared

        merge = restored = None
        try:
            merge = git_command("merge", "--ff-only", target)
        finally:
            if staged.returncode == 1 or merge is None or merge.returncode != 0:
                restored = git_command("restore", f"--source={original_index}", "--staged", *settings)
                if restored.returncode != 0:
                    LOGGER.error("Could not restore the settings index entry: %s", restored.stderr)

        return restored if restored is not None and restored.returncode != 0 else merge
         
        
    async def update_confirmation(self, refresh):
        """
        Prompts a confirmation to pull the update
        """
        with ui.dialog().props("persistent") as dialog, ui.card():
            ui.label("Confirm Update").classes("text-xl font-bold")
            ui.label("This will update the application, and force a full reset, the pi will remain on.\nWould you like to proceed?")    

            with ui.row().classes('w-full justify-end'):
                ui.button("Cancel", on_click=lambda: dialog.submit(False))
                ui.button("Confirm", on_click=lambda: dialog.submit(True))

       
        if await dialog:
            results, changed = await run.io_bound(self.update_pull)
            
            
            if results.returncode != 0:
                LOGGER.warning("Update pull failed: %s", results.stderr or results.stdout)
                ui.notify("Update pull failed. Check the logs", type='negative')

            elif changed:
                ui.notify("Update pulled", type='positive')

            else:
                ui.notify("Already up to date")

            await refresh()

    async def restart_server(self):
        with ui.dialog().props("persistent") as dialog, ui.card():
            ui.label("Restart Server?").classes("text-xl font-bold")
            ui.label("The dashboard will be briefly unavailable while it restarts.")

            with ui.row().classes('w-full justify-end'):
                ui.button("Cancel", on_click=lambda: dialog.submit(False))
                ui.button("Confirm", on_click=lambda: dialog.submit(True))

        if not await dialog:
            return

        if not TERMINAL_CMD_ENABLE:
            ui.notify(f"Mock mode: commanded restart")
            return
        # Run the restart command if user confirms
        await run.io_bound(
            terminal_command, "sudo", "-n", "--", "/usr/bin/systemctl", "reboot"
        )

    async def shutdown_server(self):
        with ui.dialog().props("persistent") as dialog, ui.card():
            ui.label("Shutdown Server?").classes("text-xl font-bold")
            ui.label("The server will require a re-plug.")

            with ui.row().classes('w-full justify-end'):
                ui.button("Cancel", on_click=lambda: dialog.submit(False))
                ui.button("Confirm", on_click=lambda: dialog.submit(True))

        if not await dialog:
            return



        if not TERMINAL_CMD_ENABLE:
            ui.notify(f"Mock mode: commanded shutdown")
            return 
        # Run the restart command if user confirms
        await run.io_bound(
            terminal_command, "sudo", "-n", "--", "/usr/bin/systemctl", "poweroff"
        )

