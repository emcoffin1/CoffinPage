from imports import json
from config import SETTINGS_PATH, git_command, LOGGER

class SettingsManager:
    """
    Meant to handle all settings within the settings page
     Current functionality:
     - Display and edit settings.json
     - Perform various git operations
    """
    def __init__(self):
        self.settings = self._load_settings()

    # ===========================================
    # SETTINGS.json MANAGEMENT
    # ===========================================

    def _save_settings(self, key, value):
         """
         Takes the key and value. Should only be called once per setting
         Should automatically be called on value change
         """
         self.settings[key] = value
         with open(SETTINGS_PATH, "w") as file:
              json.dump(self.settings, file, indent=4)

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

