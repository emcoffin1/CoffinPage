from imports import sqlite3, threading, datetime, timezone, timedelta, date, json, time, csv
from config import DATA_ROOT, BATCH_SIZE, LOGGER, local_time
from .alert_manager import Severity


class TempStorageManager:
    """
    Meant to save the sensor and weather readings
    Needs to:
    1. Save each reading
    2. Recude the number of savings required
    3. Initialize .db
    3.1. 7 day rolling window
    3.2. 3 tables
    3.2.1. Standard sensor readings
    3.2.2. Current weather readings 
    3.2.3. Daily weather readings
    """
    def __init__(self, add_notification):
        # Notification manager
        self.add_notification = add_notification

        self.queue = []
        self.lock = threading.Lock()

        DATA_ROOT.mkdir(parents=True, exist_ok=True)

        self.tables = [
            "sensor_readings",
            "weather_readings",
            "daily_readings"
        ]

        self._initialize_database()


    def _initialize_database(self):
        """
        Initializes the tables and their indexes (if they don't exist)
        """

        conn = sqlite3.connect(DATA_ROOT / "temperature.db") 
        # Change the SQL settings
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")

        # Sensor table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                sensor_name TEXT NOT NULL,
                temperature REAL NOT NULL
            ) 
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_sensor_timestamp
            ON sensor_readings(timestamp)
        """)

        # Current weather table
        # temp, humidity, precip, apparent temp, wind speed, uv index
        conn.execute("""
            CREATE TABLE IF NOT EXISTS weather_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_weather_timestamp
            ON weather_readings(timestamp)
        """)

        # Hourly weather table
        # temp_max, temp_min, sunrise, sunset
        conn.execute("""
            CREATE TABLE IF NOT EXISTS daily_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                data TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_daily_timestamp
            ON daily_readings(timestamp)
        """)

        conn.commit()
        conn.close()
            



    def add_sensor_readings(self, sensor_name, temperature):
        """
        Handles sensor readings only
        """

        reading = (
            'sensor',
            self._timestamp(),
            sensor_name,
            float(temperature)
        )

        self._add_to_queue(reading)


    def add_current_readings(self, data):
        """
        Handles the current weather reading logging
        """
        reading = (
            'weather',
            self._timestamp(),
            json.dumps(data, default=str)
        )

        self._add_to_queue(reading)

    def add_daily_weather(self, data):
        """
        Handles the daily weather reading, will be used for general predictions
        Determine if need to add day check here or in the upload section
        """
        reading = (
            'daily',
            self._timestamp(),
            json.dumps(data, default=str)
        )

        self._add_to_queue(reading)

    # ================================
    # QUEUE MANAGEMENT
    # ================================

    def _add_to_queue(self, reading):

        with self.lock:
            self.queue.append(reading)
            should_flush = len(self.queue) >= BATCH_SIZE["value"]

        if should_flush:
            self.flush()

    # ================================
    # DATABASE MANAGEMENT
    # ================================

    def flush(self):
        with self.lock:
            if not self.queue:
                return
            readings = self.queue.copy()

            try:
                conn = sqlite3.connect(
                    DATA_ROOT / "temperature.db",
                    timeout=30
                )

                conn.execute("PRAGMA synchronous=FULL")

                for reading in readings:
                    if reading[0] == "sensor":
                        conn.execute("""
                            INSERT INTO sensor_readings
                            (timestamp, sensor_name, temperature)
                            VALUES (?, ?, ?)
                        """, reading[1:])

                    elif reading[0] == "weather":
                        conn.execute("""
                            INSERT INTO weather_readings
                            (timestamp, data)
                            VALUES (?, ?)
                        """, reading[1:])

                    elif reading[0] == "daily":
                        conn.execute("""
                            INSERT INTO daily_readings
                            (timestamp, data)
                            VALUES (?, ?)
                        """, reading[1:])

                self._run_time_checks(conn)

                conn.commit()
                conn.close()


                # Clear after successful transaction
                del self.queue[:len(readings)]

            except Exception:
                self.add_notification(severity=Severity.ERROR, message="Failed to flush the sensor readings")

    # ===========================================
    # DATA RETENTION
    # ===========================================

    def _run_time_checks(self, conn):
        """
        Goal, manage weather a save needs to occur
        When is a save going to occur?
        - On Monday morning every week, meaning a 7 day period is Mon-Sun
        What will a save include?
        - Save in the format "saved/{year}_{month}_{day}/{table}"
        - Where tables is one of: current, hourly, daily (total of 3 files)
        - And where day is the first day of the week (or first set of data)
        Then 'delete' the tables (clear them)
        """

        # First determine the current DATE in ISO 8601
        current_date = local_time()

        # Then determine the most recent monday (including if it's today)
        # This is done in case the server is down all day monday, when it comes
        # back online Tuesday, it still runs the save loop
        current_monday = current_date.replace(
            hour=0, minute=0, second=0, microsecond=0
        ) - timedelta(days=current_date.weekday())

        # Then get the retention day prior DATE    
        previous_monday = current_monday - timedelta(days=7)

        # File info
        folder_name = previous_monday.strftime("%Y_%m_%d")
        save_path = DATA_ROOT / "saved" / folder_name
        
        # Check if the save already exists, if it does, do nothing
        # This should be changed eventually to a check on each file
        if save_path.exists():
            return 

        # Archive at local Monday midnight, then compare against UTC timestamps in SQLite.
        cutoff = current_monday.astimezone(timezone.utc).isoformat()
                

        # Otherwise execute the save sequence
        self._save_old_readings(conn=conn, directory=save_path, cutoff_date=cutoff)

        # Then the delete sequence
        self._delete_old_readings(conn=conn, cutoff_date=cutoff)


    def _delete_old_readings(self, conn, cutoff_date):
        """
        Needs to:
        Delete all values that are BEFORE the CURRENT date (which should be everything we just saved)
        """

        for table in self.tables:
            conn.execute(
                f"DELETE FROM {table} WHERE timestamp < ?", (cutoff_date,)
            )
        
    def _save_old_readings(self, conn, directory, cutoff_date):
        """
        Needs to:
        Create directory
        Split tables from the base database
        Save files as csv
        """

        # Make directory
        directory.mkdir(parents=True, exist_ok=True)

        
        for table in self.tables:
            
            cursor = conn.execute(f"SELECT * FROM {table} WHERE timestamp < ?", (cutoff_date,))
            filename = directory / f"{table}.csv"

            with open(filename, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)

                # Write column names
                writer.writerow(
                    [column[0] for column in cursor.description]
                )
                # Write table contents
                writer.writerows(cursor.fetchall())

        LOGGER.info(f"Saved temperature logs to {directory}")
        self.add_notification(severity=Severity.INFO, message="Saved new sensor reading file")


    # ===========================================
    # HELPERS
    # ===========================================

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()
