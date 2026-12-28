from imports import json, ui, run, partial
from config import SETTINGS_PATH, git_command, LOGGER

class SettingsManager:
    """
    Meant to handle all settings within the settings page
     Current functionality:
     - Display and edit settings.json
     - Perform various git operations
    """
    def __init__(self, settings, add_notification):
        self.settings = settings

        # Notification manager 
        self.add_notification = add_notification

    # ===========================================
    # CARD BUILDER
    # ===========================================

    def setting_card(self):
        fields = {}
        for key, setting in self.settings.items():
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
        async def update_check():
            button.disable()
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
                button.enable()

            
        with ui.column().classes("w-full gap-0"):
            with ui.row().classes("w-full justify-end gap-2"):
                button = ui.button(
                    "Check for updates", icon="refresh", on_click=update_check
                ).props("unelevated no-caps color=teal-8").classes(
                    "w-full sm:w-auto rounded-xl px-4"
                )
            update_result_section = ui.column().classes("w-full min-w-0 gap-0")

    # ===========================================
    # SETTINGS.json MANAGEMENT
    # ===========================================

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
        for key, setting in updated.items():
            self.settings[key]["value"] = setting["value"]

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
        fetch = self._fetch_check()
        if fetch == 0:
            print("Pulling settings")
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
        """
        System update, pulls from git
        Then performs a check to update the card as well
        """
        before = git_command('rev-parse', "HEAD")
        if before.returncode != 0:
            return before, False

        result = git_command("pull", "--ff-only", "origin", "main")
        if result.returncode != 0:
            return result, False

        after = git_command("rev-parse", "HEAD")
        return after, before.stdout.strip() != after.stdout.strip()
         
        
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
