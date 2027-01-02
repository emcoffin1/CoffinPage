import errno

from imports import Path, SMBus, time, asyncio, run
from config import LOGGER, i2c_available, WEATHER_INTERVAL, SENSOR_SETTINGS
from objects.app_objects import SENSOR_ALIASES, SENSORS, WEATHERCARD, STORAGEMANAGER, NOTIFICATIONMANAGER
from objects.alert_manager import Severity



def update_temperature(sensor_id: str, temperature: float):
    canonical_id = SENSOR_ALIASES.get(sensor_id.strip().casefold())
    card = SENSORS.get(canonical_id)
    if card is None:
        LOGGER.warning("Ignoring reading for unknown or disabled sensor %r", sensor_id)
        return False

    try:
        card.update(temperature)
        STORAGEMANAGER.add_sensor_readings(
            canonical_id,
            temperature
        )

    except Exception as e:
        LOGGER.warning(f"Failed to update {canonical_id} sensor: {e}")
        return False

    return True

def read_server_temperature():
    """Read raspberry pi cpu temp and return Fahrenheit"""
    try:
        temp_c = float(
            Path('/sys/class/thermal/thermal_zone0/temp').read_text()
        ) / 1000
        return round(temp_c * 9 / 5 + 32, 1)

    except (OSError, ValueError):
        LOGGER.exception("Unable to read server temp")
        return None

def read_bmp280_temp(I2C_bus, I2C_address) -> float:
    """Read the I2C temp, only works on Raspberry PI"""

    with SMBus(I2C_bus) as bus:
        chip_id = bus.read_byte_data(I2C_address, 0xD0)
        if chip_id != 0x58:
            raise OSError(f"Unexpected BMP280 chip id: {hex(chip_id)}")

        calibration = bus.read_i2c_block_data(
            I2C_address, 0x88, 6
        )

        dig_t1 = int.from_bytes(bytes(calibration[0:2]), 'little')
        dig_t2 = int.from_bytes(bytes(calibration[2:4]), 'little', signed=True)
        dig_t3 = int.from_bytes(bytes(calibration[4:6]), 'little', signed=True)

        # Configure sensor
        bus.write_byte_data(I2C_address, 0xF4, 0x27)

        time.sleep(0.01)

        # Read raw temp
        raw = bus.read_i2c_block_data(I2C_address, 0xFA, 3)
        adc_temps = (
            (raw[0] << 12) |
            (raw[1] << 4) |
            (raw[2] >> 4)
        )

        # Bosch temp compensation formula
        var1 = (
            (adc_temps / 16384.0 - dig_t1 / 1024.0)
            * dig_t2
        )
        var2 = (
            (adc_temps / 131072.0 - dig_t1 / 8192.0) ** 2
        ) * dig_t3

        temp_c = (var1 + var2) / 5120.0
        temp_f = temp_c * 9/5 + 32

        return round(temp_f, 1)


async def temperature_validity_loop():
    """
    Updates the timer object for every sensor every second
    """
    while True:
        try:
            for sensor in SENSORS.values():
                sensor._check_if_valid()

            WEATHERCARD.update_timer()

        except Exception:
            LOGGER.exception("Temp validity check failed")

        await asyncio.sleep(1)


# async def server_temperature_loop():
#     while True:
#         temperature = await run.io_bound(read_server_temperature)
        
#         if temperature is not None:
#             update_temperature("Server", temperature)
#         await asyncio.sleep(30)


# async def i2c_temperature_loop():
#     while True:
#         try:
#             temperature = await run.io_bound(read_bmp280_temp)

#             if temperature is not None:
#                 update_temperature('Bedroom', temperature)

#         except Exception:
#             LOGGER.exception("I2C temp loop failed")
#         await asyncio.sleep(30)

async def weather_update():
    while True:
        try:
            await run.io_bound(WEATHERCARD.pull_weather)
            STORAGEMANAGER.add_current_readings(WEATHERCARD.c_df)
            STORAGEMANAGER.add_daily_weather(WEATHERCARD.d_df.to_dict())
        except Exception:
            LOGGER.exception("Weather update failed")
            NOTIFICATIONMANAGER.add_notification(severity=Severity.WARNING, message='Failed to update the weather')

        
        await asyncio.sleep(WEATHER_INTERVAL["value"])


I2C_READERS = {
        "bmp280": read_bmp280_temp,
    }

async def read_local_temperature(id, source):
    """
    Global sensor reader function
    """
    sens_type = source["type"]
    # CPU Reader
    if sens_type == "cpu":
        return await run.io_bound(read_server_temperature)

    # I2C Reader
    if sens_type == "i2c":
        reader = I2C_READERS[source['driver']]
        bus = source["bus"]
        address = source["address"]

        if isinstance(address, str):
            address = int(address, 0)

        if not i2c_available(bus):
            raise FileNotFoundError(errno.ENOENT, "I2C bus unavailable", f"/dev/i2c-{bus}")

        return await run.io_bound(reader, bus, address)

    raise ValueError




async def local_temperature_loop():

    # Next poll is meant to ensure the first poll happens immediately, instead of 30 seconds later
    next_poll = {}
    i2c_failures = {}

    while True:
        # Iterate through each sensor
        for sensor in SENSOR_SETTINGS:
            source = sensor["source"]

            # Skip if disabled or a remote sensor
            if not sensor.get("enabled", True) or source['type'] == "remote":
                continue

            sensor_id = sensor["id"]

            # Check if it's time to assess this card
            now = time.monotonic()
            if now < next_poll.get(sensor_id, 0):
                continue

            interval = sensor.get('interval_seconds', 30)
            next_poll[sensor_id] = now + interval

            try:
                # Attempt to read the temp
                reading = await read_local_temperature(sensor_id, source)
                if reading is None:
                    continue
                reading += sensor.get("offset_f", 0)
            except OSError as error:
                if source["type"] != "i2c":
                    LOGGER.exception("Unable to read sensor %s", sensor_id)
                    continue

                if isinstance(error, PermissionError) or error.errno in (errno.EACCES, errno.EPERM):
                    failure = "permission denied"
                elif isinstance(error, FileNotFoundError) or error.errno in (errno.ENOENT, errno.ENXIO, errno.ENODEV):
                    failure = "bus or device unavailable"
                else:
                    failure = "communication failure"

                # Report the first failure and any change in category, then keep retrying.
                if i2c_failures.get(sensor_id) != failure:
                    LOGGER.warning(
                        "I2C sensor %s (bus %s, address %s): %s (%s); retrying every %s s",
                        sensor_id, source["bus"], source["address"], failure, error, interval,
                    )
                    i2c_failures[sensor_id] = failure
                continue
            except Exception:
                LOGGER.exception(f"Invalid sensor type: {sensor_id}, {source['type']}")
                continue

            if i2c_failures.pop(sensor_id, None) is not None:
                LOGGER.info("I2C sensor %s recovered", sensor_id)
                try:
                    NOTIFICATIONMANAGER.add_notification(
                        severity=Severity.SUCCESS, message=f"I2C sensor {sensor_id} recovered"
                    )
                except OSError:
                    LOGGER.exception("Unable to save recovery notification for %s", sensor_id)
            update_temperature(sensor_id, reading)

        await asyncio.sleep(1)            






