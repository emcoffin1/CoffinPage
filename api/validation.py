from config import RETENTION_SECONDS
from imports import time

def parse_readings(payload:object):
    # Timestamp extraction
    timestamp = payload.get("timestamp", int(time.time()))
    timestamp = int(timestamp)

    # if abs(timestamp - int(time.time())) > RETENTION_SECONDS:
    #     raise ValueError("Timestamp must be within the current retention window")


    # Value extraction
    values = payload.get("readings")

    # If packet only contains one sensor, create your own values item
    if values is None and 'temperature_f' in payload:
        values = {
            payload.get("sensor", "Temperature"): payload['temperature_f']
        }


    parsed = []

    # Format the parsed so its (sensor, value) in the proper type
    for sensor, value in values.items():
        # Format the sensor name
        name = str(sensor).strip()

        # Try to make value a float
        try:
            temperature = float(value)
        except (TypeError, ValueError) as error:
            raise ValueError(f"{name} must be a number") from error

        if not 0.0 <= temperature <= 110:
            raise ValueError(
                f"{name} is outside of the supported range, investigate board"
            )

        parsed.append((name, temperature))

    return timestamp, parsed