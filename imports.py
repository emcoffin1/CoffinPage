import logging
import os
import time
import json
import csv
import asyncio
import sqlite3
import threading
import subprocess
import httpx
import psutil
from uuid import uuid4
from enum import IntEnum
from smbus2 import SMBus
from functools import partial
from nicegui import ui, run, background_tasks, app
import webcolors
from pathlib import Path
from fastapi import APIRouter
from datetime import datetime, timezone, timedelta, date
from zoneinfo import ZoneInfo


