from imports import ui, time, webcolors
from config import (
    LOGGER, LAT, LON, WEATHER_CODES, weather_html, meteocon_image, CARD_WIDTH
    )
import openmeteo_requests
from retry_requests import retry
import requests_cache
import pandas as pd
from .alert_manager import Severity


class TempCard:
    
    def __init__(self, sensor_name:str, icon_color:str, sensor_id: str, add_notification):
        """
        Generates the temperature card for the perscribed item
        """
        # Notification handler
        self.add_notification = add_notification
        
        # Sensor info
        self.sensor_name = sensor_name
        self.sensor_id = sensor_id

        # Icon color
        self.icon_color = icon_color
        rgba_temp = webcolors.name_to_rgb(icon_color)
        self.icon_rgba = f"{rgba_temp.red},{rgba_temp.green},{rgba_temp.blue}"

        # Default start value
        self.sensor_value = "00.0"

        # Sensor status, timing validity
        self.is_valid = True


        # Sensor disable (for plotting)
        self.disabled = False

        # Invalid since timer
        self.validit_timeout_sec = 45       # Time before invalid
        self.invalid_timer_sec = 0          # Actual timer display
        self._last_displayed_time = None    # Storage device
        self.last_recieved_time = time.monotonic()
        

    def card(self):
        with ui.card().style(
            f'width: 100%; height: {CARD_WIDTH["value"]}; '
            f'min-width: {CARD_WIDTH["value"]}; box-sizing: border-box'
        ).classes(
            '@container bg-[#171717] text-white cursor-pointer '
            f'border-2 border-{self.icon_color}-500/50 rounded-[40px] p-6 '
            f'shadow-[0_0_20px_rgba({self.icon_rgba},0.25)] '
            'hover:border-transparent '
            'hover:shadow-none '
            'justify-between '
        ):
            # ).on('click', lambda: ui.navigate.to('/about')):

            # Sensor reading
            # self.temp_label = ui.label(str(self.sensor_value)).classes('self-center font-bold text-6xl')
            with ui.row().classes('w-full flex-nowrap justify-center items-baseline gap-1'):
                self.temp_label = ui.label(str(self.sensor_value)).classes(
                    # 'font-bold text-6xl'
                    'weather-temp'
                )

                ui.label('°F').classes('text-lg text-slate-400')
            
            ui.space()

            # Sensor name and state
            with ui.row().classes('w-full items-center justify-between flex-nowrap'):
                # Sensor Name
                ui.label(self.sensor_name.title()).style('white-space: nowrap; flex: 0 0 auto;').classes(f'text-med')
                
                # Status Options
                self.online_icon = ui.icon('check_circle').classes("text-green-500")
                self.offline_icon = ui.label("0s").style('white-space: nowrap; flex: 0 0 auto').classes('text-sm text-red-400 font-medium')

                # Disable offline icon
                self.offline_icon.visible = False
                self._last_displayed_time = None

                # This is for card rebuilding on page reload, ensures it remembers the previous state
                if not self.is_valid:
                    self.offline_icon.visible = True
                    self.online_icon.visible = False

                    if self.invalid_timer_sec < 60:
                        display_time = f'{self.invalid_timer_sec}s'
                    else:
                        display_time = f'{self.invalid_timer_sec//60}m'
                    
                    self.offline_icon.set_text(display_time)

    
    def update(self, temp:float):
        
        # Update temp value
        self.sensor_value = str(round(temp,1))

        # Override invalid timer (sensor reading indicates validity)
        self.invalid_timer_sec = 0

        # Register that the sensor is back
        if not self.is_valid:
            self.add_notification(severity=Severity.INFO, message=f"{self.sensor_name} restored")

        # Set sensor to valid 
        self.is_valid = True

        # Save new update time
        self.last_recieved_time = time.monotonic()

        if hasattr(self, 'temp_label'):

            # Reset status labels
            self.temp_label.set_text(self.sensor_value)
            self.online_icon.visible = True
            self.offline_icon.visible = False

        
    def enable_disable(self):
        """
        Meant to toggle the plot item, WIP
        """
        self.disabled = not self.disabled


    def _check_if_valid(self):
        """
        Call for asyncio function, checks the validity based on time since last item
        If invalid, increments timer
        """
        if not hasattr(self, 'offline_icon'):
            return
        
        # Time since last recieved
        elapsed = time.monotonic() - self.last_recieved_time
        
        # Check if invalid
        if elapsed >= self.validit_timeout_sec:
            # Notification logger, should run only once per failure
            if self.is_valid:
                self.add_notification(severity=Severity.WARNING, message=f"{self.sensor_name} invalid")

            self.is_valid = False

            # Increment, starting at invalid time
            self.invalid_timer_sec = int(elapsed)

            # Update status indicators
            self.online_icon.visible = False
            self.offline_icon.visible = True

            # Display seconds and then min
            if self.invalid_timer_sec < 60:
                display_time = f'{self.invalid_timer_sec}s'
            else:
                display_time = f'{self.invalid_timer_sec//60}m'

            # Update if the time is actually different
            if display_time != self._last_displayed_time:
                self.offline_icon.set_text(display_time)
                self._last_displayed_time = display_time
    
    @property
    def time_since_update(self):
        return abs(time.monotonic() - self.last_recieved_time)


class WeatherCard:
    """
    WeatherCard is meant to function similarly to TempCard, but instead uses the Open-Meteo API to show the local weather info
    https://erikflowers.github.io/weather-icons/?utm_source=chatgpt.com is the location for the weather icons
    """
    def __init__(self, sensor_name, icon_color:str, add_notification):
        # Notice handler
        self.add_notification = add_notification

        cache_session = requests_cache.CachedSession('.cache', expire_after=300)
        retry_session = retry(cache_session, retries=5, backoff_factor=0.2)
        self.openmeteo = openmeteo_requests.Client(session=retry_session)

        # Card Info
        self.sensor_name = sensor_name
        self.icon_color = icon_color
        rgba_temp = webcolors.name_to_rgb(icon_color)
        self.icon_rgba = f"{rgba_temp.red},{rgba_temp.green},{rgba_temp.blue}"
        self.degF = "℉"
        self.default_list = ["Error", "wi-na", 'wi-na']
        self.card_exists = 0 # This is used to prevent the updater from running
        self.time_of_update = None  # Set after the first successful weather fetch.


        # API Info
        self.h_df = pd.DataFrame()  # Hourly
        self.d_df = pd.DataFrame()  # Daily
        self.c_df = {}  # Current

        self.url = "https://api.open-meteo.com/v1/forecast"
        self.params = {
            "latitude": LAT["value"],
            "longitude": LON["value"],
            "daily": [
                "temperature_2m_max", "temperature_2m_min", "weather_code", "sunrise", "sunset"
            ],
            "hourly": [
                "temperature_2m", "precipitation_probability", "uv_index", "weather_code", "shortwave_radiation", "wet_bulb_temperature_2m"
            ],
            "current": [
                "temperature_2m", "relative_humidity_2m", "precipitation", "weather_code", "apparent_temperature", "is_day", "wind_speed_10m", "wind_direction_10m"
            ],
            "wind_speed_unit": "kn",
            "temperature_unit": "fahrenheit",
            "precipitation_unit": "inch",
            "timezone": "auto",
            "forecast_days": 7,
            "forecast_hours": 24
        }

        
    def pull_weather(self):
        responses = self.openmeteo.weather_api(self.url, params=self.params)
        if not responses:
            raise ValueError("Open-Meteo returned no forecast")
        
        response = responses[0]
        if any(part is None for part in (response.Current(), response.Hourly(), response.Daily())):
            raise ValueError("Open-Meteo returned an incomplete forecast")

        # Current weather 
        current = response.Current()
        local_tz = response.Timezone().decode("utf-8")
        self.c_df["time"] = pd.to_datetime(
            current.Time(),
            unit="s",
            utc=True
        ).tz_convert(local_tz)
        

        self.c_df["temperature"] = current.Variables(0).Value()
        self.c_df["humidity"] = current.Variables(1).Value()
        self.c_df["precipitation"] = current.Variables(2).Value()
        self.c_df["weather_code"] = WEATHER_CODES.get(current.Variables(3).Value(), "Unknown")
        self.c_df["apparent_temp"] = current.Variables(4).Value()
        self.c_df['is_day'] = current.Variables(5).Value()
        self.c_df['wind_speed'] = current.Variables(6).Value()
        self.c_df['wind_direction'] = current.Variables(7).Value()

        # Hourly Weather
        hourly = response.Hourly()
        self.h_df["time"] = pd.date_range(
                start = pd.to_datetime(hourly.Time(), unit = "s", utc = True).tz_convert(local_tz),
                end =  pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True).tz_convert(local_tz),
                freq = pd.Timedelta(seconds = hourly.Interval()),
                inclusive = "left"
            )
        

        self.h_df["temperature"] = hourly.Variables(0).ValuesAsNumpy()
        self.h_df["precipitation"] = hourly.Variables(1).ValuesAsNumpy()
        self.h_df["uv_index"] = hourly.Variables(2).ValuesAsNumpy()
        self.h_df["weather_code"] = [
            WEATHER_CODES.get(int(code), "Unknown")
            for code in hourly.Variables(3).ValuesAsNumpy()
        ]
        self.h_df['shortwave_rad'] = hourly.Variables(4).ValuesAsNumpy()
        self.h_df['web_bulb_temp'] = hourly.Variables(5).ValuesAsNumpy()

        # Daily
        daily = response.Daily()
        self.d_df["time"] = pd.date_range(
                start = pd.to_datetime(daily.Time(), unit="s", utc=True).tz_convert(local_tz),
                end = pd.to_datetime(daily.TimeEnd(), unit="s", utc=True).tz_convert(local_tz),
                freq = pd.Timedelta(seconds=daily.Interval()),
                inclusive="left"
            )
    

        self.d_df["temperature_max"] = daily.Variables(0).ValuesAsNumpy()
        self.d_df["temperature_min"] = daily.Variables(1).ValuesAsNumpy()

        self.d_df["weather_code"] = [
            WEATHER_CODES.get(int(code), "Unknown")
            for code in daily.Variables(2).ValuesAsNumpy()
        ]
        d_sunrise = daily.Variables(3).ValuesInt64AsNumpy()
        self.d_df["sunrise"] = pd.to_datetime(d_sunrise, unit="s", utc=True).tz_convert(local_tz)
        d_sunset = daily.Variables(4).ValuesInt64AsNumpy() 
        self.d_df['sunset'] = pd.to_datetime(d_sunset, unit="s", utc=True).tz_convert(local_tz)
        

        # Reformat Daily dataframe, delete the current day, already addressed in current
        self.d_df["display_time"] = self.d_df["time"].dt.strftime("%a")
        
        # Reformat hourly dataframe, keep current hour, technically unkown otherwise
        self.h_df['display_time'] = self.h_df['time'].dt.strftime("%-I%p")
        # Signal the page to rebuild once the forecast is ready to display.
        self.time_of_update = time.monotonic()
        return True


    def card(self):
        """
        Will be used to make the card and refresh. Refresh will occur only every 15ish minutes
        and will be a full data rebuild, update method would be a copy and paste with just set_text()

        CURRENT GOAL:
            - Determine how to prevent the card from expanding to be too large
            - Determine a cleaner layout option for the numbers
            - Do the math to force the hourly cards to have the same minimum width
        """
        if not self.c_df:
            ui.label("Weather data still loading...")
            return


        with ui.card().classes(
            f'w-full @container min-h-[{CARD_WIDTH["value"]}] bg-[#171717] '
            ''
            'text-white cursor-pointer items-center justify-between '
            f'border-2 border-{self.icon_color}-500/50 rounded-[40px] p-2 '
            f'shadow-[0_0_20px_rgba({self.icon_rgba},0.25)] '
            'hover:border-transparent hover:shadow-none '
        ) as self.weather_card:

            # Header
            with ui.row().classes(
                'section-banner w-full items-center justify-between gap-3 rounded-[28px]'
            ):
                with ui.row().classes('items-center gap-3'):
                    ui.icon('cloud').classes('text-xl')
                    ui.label('Weather').classes('text-2xl font-bold')
                self.updated_at = ui.label(text="-").classes('text-xs text-slate-400')
                                    

            # Grid
            with ui.element('div').classes('weather-grid'):    

                # Split into 4(?) cards
                with ui.card().classes(
                    'weather-panel'
                    ):
                    
                    # Current Condition Image (1st column)                
                    with ui.row().classes(
                        'w-full h-full items-center justify-center gap-0 flex-wrap'
                    ):

                        
                        # 1 for day 2 for night
                        is_day = 1 if bool(self.c_df['is_day']) else 2
                        
                        icon = meteocon_image(self.c_df['weather_code'][is_day])
                        ui.image(icon).classes('weather-icon')

                        with ui.column().classes('flex-nowrap justify-center items-center'):
                            # Temp Label
                            self.cur_temp = ui.label(text=f"{self.c_df['temperature']:.0f}F").classes(
                                'weather-temp text-white'
                                )
                            
                            # Feels like temp
                            self.cur_feels = ui.label(text=f'Feels Like {self.c_df["apparent_temp"]:.0f}{self.degF}').classes(
                                'weather-subtext text-slate-400'
                            )
                                                                    

                with ui.card().classes('weather-panel'):
                    # 2nd column, current extra conditions
                    with ui.element('div').classes(
                        'grid grid-cols-2 w-full h-full gap-4 p-4'
                        ):
                        
                        # highlow
                        with ui.row().classes('w-full justify-center items-center flex-nowrap'):
                            text_hl = f"{int(self.d_df['temperature_max'][0])}/{int(self.d_df['temperature_min'][0])}"
                            self.high_low = ui.label(text=text_hl).classes('weather-metric-value ')
                                                    
                        # humidity
                        with ui.row().classes(f'w-full justify-center items-center flex-nowrap'):
                            ui.html('<i class="wi wi-humidity"></i>').classes('weather-metric-icons')
                            self.cur_humidity = ui.label(text=f'{self.c_df["humidity"]}%').classes('weather-metric-value')

                        # preci
                        with ui.row().classes(f'w-full justify-center items-center flex-nowrap'):
                            ui.html('<i class="wi wi-rain"></i>').classes('weather-metric-icons')
                            self.cur_precipitation = ui.label(text=f'{self.c_df['precipitation']}%').classes('weather-metric-value')
                            
                        # wind
                        with ui.row().classes(f'w-full justify-center items-center flex-nowrap'):
                            wind = round(self.c_df['wind_speed'],1)
                            wind_dir = int(self.c_df['wind_direction'])
                            self.wind_direction = ui.html(f'<i class="wi wi-wind from-{wind_dir}-deg"></i>').classes('weather-metric-icons')
                            self.wind_speed = ui.label(text=f'{wind}kts').classes('weather-metric-value')
                            

                with ui.card().classes('weather-panel'):
                    # 3rd column, split into hourly and daily weathers
                    # Top row, hourly
                    with ui.row().classes(
                        'w-full min-w-0 justify-center items-center flex-wrap'
                        ) as self.hourly_cards:
                        
                        # Make cards for 6 hours
                        sunrise = self.d_df["sunrise"].iloc[0]
                        sunset = self.d_df["sunset"].iloc[0]
                        next_sunrise = self.d_df['sunrise'].iloc[1]
                        for i in range(6):
                            with ui.element('div').classes(
                                'flex flex-col flex-1 min-w-[60px] max-w-[60px] '
                                'items-center justify-between p-2 '
                                'bg-[#202020] text-white rounded-lg border border-slate-700'
                            ):
                                if i == 0:
                                    time = "Now"
                                else:
                                    time = self.h_df['display_time'].iloc[i]
                                # Time
                                ui.label(text=time).classes('forecast-text leading-none')

                                # Weather Code
                                this_time = self.h_df['time'].iloc[i]
                                is_day = 3 if (
                                    sunrise <= this_time <= sunset 
                                    or this_time >= next_sunrise
                                    ) else 4
                                icon = weather_html(self.h_df['weather_code'].iloc[i][is_day], "2rem")
                                ui.html(icon).classes('my-2 px-1 leading-none')

                                # Temp
                                ui.label(text=f"{self.h_df['temperature'].iloc[i]:.0f}{self.degF}").classes('forecast-text leading-none')


                with ui.card().classes('weather-panel'):
                    # Bottom row, daily
                    with ui.row().classes(
                        'w-full min-w-0 justify-center items-center flex-wrap'
                        ) as self.daily_cards:
                        # Make cards for 3 days
                        
                        for i in range(1,7):
                            with ui.element('div').classes(
                                'flex flex-col flex-1 min-w-[60px] max-w-[60px] '
                                'items-center justify-between p-2 '
                                'bg-[#242424] text-white rounded-lg border border-slate-700'
                            ):
                                # Time
                                ui.label(text=self.d_df['display_time'].iloc[i]).classes('forecast-text leading-none')

                                # Weather Code
                                this_time = self.h_df['time'].iloc[i]
                                is_day = 3 if (
                                    sunrise <= this_time <= sunset 
                                    or this_time >= next_sunrise
                                    ) else 4
                                icon = weather_html(self.d_df['weather_code'].iloc[i][is_day], "2rem")
                                ui.html(icon).classes('my-2 px-1 leading-none')

                                # Temp
                                ui.label(text=f"{self.d_df['temperature_max'].iloc[i]:.0f}{self.degF}").classes('forecast-text leading-none')


            self.card_exists = True
                    

    def update_timer(self):
        if self.card_exists:
            elapsed_time = time.monotonic() - self.time_of_update
            
            if elapsed_time < 60:
                display_time = f"Last Updated: {int(elapsed_time)}s"
            else:
                display_time = f"Last Updated: {int(elapsed_time // 60)}m"
            self.updated_at.set_text((display_time))


