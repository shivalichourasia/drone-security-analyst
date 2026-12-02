"""Builds the demo day: ~25 simulated keyframes (text 'VLM' description + telemetry) for one property."""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import List

from .models import Frame, Telemetry

DAY = "2026-12-02"
# approximate property coordinates (metres) of each zone
XY = {"main gate": (100, 5), "garage": (150, 40), "driveway": (100, 60), "north fence": (100, 190),
      "back gate": (100, 195), "storage shed": (170, 170), "back door": (60, 150), "parking lot": (40, 60),
      "front door": (100, 30), "backyard": (80, 140)}

# (time, drone-camera location, description, altitude, battery %)
SCRIPT = [
    ("00:01", "main gate", "Person loitering near main gate", 18, 98),
    ("00:02", "main gate", "Person loitering near main gate, looking toward the house", 18, 97),
    ("00:04", "main gate", "Person loitering near main gate", 18, 96),
    ("00:06", "north fence", "Person walking along north fence", 22, 95),
    ("00:09", "main gate", "Main gate clear, no person visible", 20, 94),
    ("06:45", "garage", "Empty driveway, garage door closed", 20, 100),
    ("08:15", "main gate", "Blue Ford F150 enters through main gate", 25, 100),
    ("08:17", "garage", "Blue Ford F150 parked at garage", 25, 99),
    ("09:40", "main gate", "Blue Ford F150 exits through main gate", 25, 97),
    ("10:05", "main gate", "White van stops at main gate; delivery person carrying parcel to front door", 25, 95),
    ("11:58", "main gate", "Blue Ford F150 entering through main gate", 25, 100),
    ("12:00", "garage", "Blue Ford F150 spotted at garage", 25, 99),
    ("14:20", "main gate", "Red Toyota Camry enters main gate", 25, 96),
    ("14:22", "parking lot", "Red Toyota Camry parked at parking lot", 25, 95),
    ("15:00", "north fence", "Dog wandering near north fence", 72, 94),
    ("16:30", "driveway", "Worker trimming hedges near driveway", 25, 92),
    ("18:30", "driveway", "Two people walking along driveway", 25, 90),
    ("21:45", "main gate", "Main gate clear, no activity", 20, 18),
    ("23:10", "back gate", "Grey Nissan SUV parked near back gate", 20, 97),
    ("23:25", "north fence", "Person climbing north fence carrying crowbar", 22, 94),
    ("23:40", "storage shed", "Person entering storage shed; smoke rising near storage shed", 20, 92),
]


def build_demo_scenario() -> List[Frame]:
    frames = []
    for i, (hhmm, loc, desc, alt, batt) in enumerate(SCRIPT, start=1):
        x, y = XY[loc]
        ts = datetime.fromisoformat(f"{DAY}T{hhmm}:00")
        frames.append(Frame(i, ts, desc, Telemetry(loc, x, y, alt, batt, 4.0)))
    return frames


def build_stress_scenario(n: int, seed: int = 7) -> List[Frame]:
    """n random frames spread over several days - used by the scalability test."""
    rnd = random.Random(seed)
    descs = ["Blue Ford F150 enters through main gate", "Person walking along driveway",
             "Red sedan parked at parking lot", "Empty driveway", "Dog near north fence",
             "Person loitering near main gate", "White van parked at garage", "Two people walking along driveway"]
    zones = list(XY)
    base = datetime.fromisoformat(f"{DAY}T00:00:00")
    out = []
    for i in range(n):
        ts = base + timedelta(seconds=30 * i)
        z = rnd.choice(zones)
        x, y = XY[z]
        out.append(Frame(i + 1, ts, rnd.choice(descs), Telemetry(z, x, y, 25, 100 - (i % 80), 3.0)))
    return out


def write_demo_json(path: str | Path) -> None:
    Path(path).write_text(json.dumps([f.to_dict() for f in build_demo_scenario()], indent=2))
