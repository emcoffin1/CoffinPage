from imports import sqlite3, threading, datetime, timezone, timedelta, date, json, time, csv
from config import DATA_ROOT, RETENTION_DAYS, FLUSH_INTERVALS, BATCH_SIZE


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
    def __init__(self):
        self.queue = []
        self.lock = threading.Lock()

        DATA_ROOT.parent.mkdir(parents=True, exist_ok=True)

        self.tables = [
            "sensor_readings",
            "weather_readings",
            "daily_readings"
        ]


    def _initialize_database(self):
        """
        Initializes the tables and their indexes (if they don't exist)
        """

        with sqlite3.connect(DATA_ROOT) as conn:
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
                CREATE INDEX IF NOT EXISTS idx_hourly_timestamp
                ON hourly_readings(timestamp)
            """)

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
            json.dumps(data)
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
            json.dumps(data)
        )

        self._add_to_queue(reading)

    # ================================
    # QUEUE MANAGEMENT
    # ================================

    def _add_to_queue(self, reading):

        with self.lock:
            self.queue.append(reading)
            should_flush = len(self.queue) >= self.batch_size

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
                with sqlite3.connect(
                    DATA_ROOT,
                    timeout=30
                ) as conn:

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

                    self._delete_old_readings(conn)

                # Clear after successful transaction
                del self.queue[:len(readings)]

            except Exception:
                raise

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
        current_date = datetime.now()
                
        # If the current DAY isnt sunday, do nothing
        current_day = current_date.strftime("%a")
        if  current_day != "Mon":
            return

        # Then get the 7 day prior DATE
        one_week_ago = current_date - timedelta(days=7)
        one_week_ago_formatted = one_week_ago.strftime("%Y_%m_%d")

        # Check if the save already exists, if it does, do nothing
        save_path = DATA_ROOT / "saved" / f"{one_week_ago_formatted}"
        if save_path.exists():
            return 

        # Cutoff date is the CURRENT day at midnight, delete everything BEFORE that
        cutoff = datetime.combine(
            current_date,
            datetime.min.time()
        ).isoformat()
                

        # Otherwise execute the save sequence
        self._save_old_readings(conn=conn, directory=save_path)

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

            with open(filename, "w", newline="") as file:
                writer = csv.writer(file)

                # Write column names
                writer.writerow(
                    [column[0] for column in cursor.description]
                )
                # Write table contents
                writer.writerows(cursor.fetchall())


            
        

    # ===========================================
    # HELPERS
    # ===========================================

    #staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()