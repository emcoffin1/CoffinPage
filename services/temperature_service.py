from imports import Path, SMBus, time, asyncio, run
from config import LOGGER, i2c_available, I2C_ADDRESS, I2C_BUS, WEATHER_INTERVAL, I2C_TRIED_FLAG
from objects.app_objects import SENSORS, WEATHERCARD, STORAGEMANAGER
import config



def update_temperature(sensor_name: str, temperature: float):
    for sensor in SENSORS:
        if sensor.sensor_name == sensor_name:
            sensor.update(temperature)
            STORAGEMANAGER.add_sensor_readings(
                sensor_name,
                temperature
            )
            return True

    LOGGER.warning(f"Recieved temp for unkown sensor: {sensor_name}")

    return False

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

def read_i2c_temp(I2C_bus, I2C_address) -> float:
    """Read the I2C temp, only works on Raspberry PI"""

    if not i2c_available():
        LOGGER.info("I2C bus %d unavailable; Bedroom sensor disabled", I2C_bus)
        return None

    try:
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

    except PermissionError:
        if not config.I2C_TRIED_FLAG:

            LOGGER.warning(
                'No permission to access I2C bus %d; Bedroom sensor disabled',
                I2C_BUS
            )
            config.I2C_TRIED_FLAG = True
    
    except OSError:
        LOGGER.exception("Unable to read Bedroom sensor")
        return None


async def temperature_validity_loop():
    while True:
        try:
            for sensor in SENSORS:
                sensor._check_if_valid()

            WEATHERCARD.update_timer()

        except Exception:
            LOGGER.exception("Temp validity check failed")

        await asyncio.sleep(1)


async def server_temperature_loop():
    while True:
        temperature = await run.io_bound(read_server_temperature)
        
        if temperature is not None:
            update_temperature("Server", temperature)
        await asyncio.sleep(30)


async def i2c_temperature_loop():
    while True:
        try:
            temperature = await run.io_bound(read_i2c_temp)

            if temperature is not None:
                update_temperature('Bedroom', temperature)

        except Exception:
            LOGGER.exception("I2C temp loop failed")
        await asyncio.sleep(30)

async def weather_update():
    while True:
        try:
            await run.io_bound(WEATHERCARD.pull_weather)
            STORAGEMANAGER.add_current_readings(WEATHERCARD.c_df)
            STORAGEMANAGER.add_daily_weather(WEATHERCARD.d_df.to_dict())
        except Exception:
            LOGGER.exception("Weather update failed")
        
        await asyncio.sleep(WEATHER_INTERVAL)

        