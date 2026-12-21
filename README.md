# SaafRoute
A personalised route planner for North Bengaluru that weighs travel time, air quality, crash risk and noise.

Status: in development.

## Run it

You need Python 3.12, Go 1.27 and Node.js 22 (tested on a Mac). The first start takes a few minutes, later ones
a few seconds.

```bash
./start.sh
```

This opens a map of North Bengaluru, from Hebbal to Yelahanka, that compares different routes for a trip.
For live air readings, add a free [OpenAQ](https://explore.openaq.org/register) key to `.env`.

| Command | What it does |
|---|---|
| `./start.sh` | Starts everything and opens the map. Control+C stops it |
| `./start.sh test` | Runs the Go, Python and web tests |
| `./start.sh load` | Measures the routing service with k6 (`brew install k6`) |

If Docker is open, `./start.sh` also starts PostgreSQL and Redis. Without Docker it uses files instead.

## How it works

| Part | Language | Job |
|---|---|---|
| `services/routing` | Go | Holds the road map in memory and finds up to five routes with A*, over gRPC |
| `services/environment` | Python | Every hour, turns air, crash and noise data into a numbered set of road costs |
| `services/recommendation` | Python, FastAPI | The web API. Explains each route in a sentence |
| `web` | React, TypeScript, MapLibre | The map page |
| `prototype` | Python | Phase 1. Prepares the map data, and checks the Go service gets the same answers |

The routing service keeps working if the environment service, PostgreSQL or Redis stops. It uses the last costs it has,
and the page says when they are old.

Times, air and noise on each road are estimates. [docs/DATA.md](docs/DATA.md) lists every data source and
its problems, and [docs/NUMBERS.md](docs/NUMBERS.md) lists every measured number.

Map data (c) OpenStreetMap contributors.
