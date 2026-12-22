import logging
import os
import time
import json
from smbus2 import SMBus
from nicegui import ui, run, background_tasks, app
import webcolors
from pathlib import Path
from fastapi import APIRouter
