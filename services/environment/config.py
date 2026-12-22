"""Every fixed number this service uses, with where it came from.

"Start value" means a guess that real trips should correct later (CP-28).
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = Path(os.environ.get("DATA_DIR") or ROOT / "data" / "raw")     # downloads and built files. Never in Git.

# OpenStreetMap's main server is often full, so try a mirror too. Both serve the same data.
OSM_SERVERS = ["https://overpass-api.de/api", "https://maps.mail.ru/osm/tools/overpass/api"]

# Map area: west, south, east, north (docs/decisions.md, D1)
BOX = (77.54, 13.02, 77.66, 13.15)
METRES = 32643                       # UTM zone 43N, so distances come out in metres

# OpenStreetMap tag -> road type (plan, section 3.4). "_link" roads are ramps.
ROAD_TYPE = {
    "motorway": "major", "trunk": "major", "primary": "major",
    "secondary": "arterial", "tertiary": "arterial",
    "residential": "residential", "living_street": "residential",
    "unclassified": "residential", "road": "residential",
}

# --- Air: CSTEP and ILK Labs mobile survey, Bengaluru, May 2019 to March 2020, Table 1 ---
# Each number is the survey's average for that road type divided by its residential average.
PM_A = {"major": 43 / 28, "arterial": 36 / 28, "residential": 1.0}          # PM2.5
PM_B = {"major": 90 / 53, "arterial": 77 / 53, "residential": 1.0}          # PM2.5, second campaign
SOOT = {"major": 57.1 / 12.8, "arterial": 25.8 / 12.8, "residential": 1.0}  # black carbon
ULTRAFINE = {"major": 111_500 / 41_400, "arterial": 64_800 / 41_400, "residential": 1.0}
# A road this close to a major road gets the major road's air and noise (D4).
BESIDE_METRES = 50

# --- Speed, km/h. See docs/decisions.md, D6 and D8 ---
START_SPEED = {"major": 35, "arterial": 25, "residential": 18}   # start values from the plan
QUIET_SPEED = {"major": 50, "arterial": 35, "residential": 25}   # CSTEP's survey car; arterial is between
TOMTOM_AVERAGE = 16.6                                            # Bengaluru 2025, all day
TOMTOM_RUSH = 13.9                                               # Bengaluru 2025, rush hour
SIGNAL_MINUTES = 10 / 60                                         # start value

# How long the average trip takes compared with usual traffic. Measured on 40 random trips with the speeds above.
TRIP_TIME = {"quiet": 0.43, "usual": 1.0, "jammed": 1.21}

# --- Noise ---
# Measured by day: 84.5 dB(A) at Hebbal Junction (2026), 52.6 to 64.4 at three residential sites.
# So major and arterial roads count as noisy (70 or more), residential roads don't. Arterial is our guess.
NOISY = {"major": True, "arterial": True, "residential": False}
