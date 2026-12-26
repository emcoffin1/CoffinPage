## TODO List

### Overall Program
- Add warning/exception/fault popups and tracking per session
    - Think SkyOS CAS messages almost


### Settings Page
- Create it
- Create the settings.json to import into config.py
    - allows for editing variabels
- Refactor config.py to read the json instead of initializing variables

#### **Functionality**
- Single page
- Can edit the settings.json variables
    - These are hard edits
    - Potentially provide some variables a dropdown configuration of allowable values
        - This would be a hardcode in config.py, and could only be edited by the code creator
- Can edit the enviornmental variables 
    - Needs sudo protection, and admin protection
    - nano command(?)
    - Likely used for API key modification
        - Existance of additional API keys, or the changing of the names, needs to be handled on the code side, only the key itself should be editable.
- Check for git updates and pull/refresh automatically
    - have an override settings command, this will pull the git's settings
        - First perform a check to see if they're different
            - ```git diff --quiet origin/main -- settings.json```
            - ```echo $?```
            - exit codes:
                - 0 = identical
                - 1 = differ
        - Ask if you'd like to save your local settings, if yes:
            - ```git update-index --skip-worktree settings.json```
            - ```git update-index --no-skip-worktree settings.json```
            - Note: the removal needs to occur, recommend making it a part of the completion of the pull

            - Then, ask if you want to push the local settings to the main repo            
                ```
                git add settings.json
                git commit -m "message"
                git push
                ```
- Some edits should contain macros:
    - Addition or removal of sensors
- Be able to restart the server and/or the webpage service


