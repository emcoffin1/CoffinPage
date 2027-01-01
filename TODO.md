## TODO List

### Overall Program
- Add warning/exception/fault popups and tracking per session
    - Think SkyOS CAS messages almost

### CAS Message System
- Popup on the nav tab, not a separate page
- Logs to a database
- uses ui.popup or ui.notify ??
- Cards for each item, time, fault, severity?



### Settings Page
#### **Functionality**
- Can edit the enviornmental variables 
    - Needs sudo protection, and admin protection
    - nano command(?)
    - Likely used for API key modification
        - Existance of additional API keys, or the changing of the names, needs to be handled on the code side, only the key itself should be editable.
- Some edits should contain macros:
    - Addition or removal of sensors
- Be able to restart the server and/or the webpage service

#### **HA Integration**
- Needs to read and edit the settings.json differently than the normal items
    - This means we need to add a second type of sttings
    - What should this look like:
        - Primary settings has an add button and a list of devices below        
        - List object, with a card for each device
        - Each card has an edit and a delete button
        - The edit button opens a dialog box that allows for the changing of individual code for how the device works

- HA Manager
    - Will integrate the HA backend to control devices


