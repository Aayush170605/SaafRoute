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
| `.venv/bin/python -m pytest tests/e2e` | Tests the whole system with a real sign-in, while `./start.sh` runs |
| `./start.sh load` | Measures the routing service with k6 (`brew install k6`) |

With Docker open you get everything: accounts, saved priorities, problem reports and email. `./start.sh` prints three
demo accounts, or you can sign up with an email address and a password. Emails are caught at http://localhost:8126, so
none are really sent until you add a mail account to `.env`. Without Docker you can still plan
trips as a guest.

## How it works

| Part | Language | Job |
|---|---|---|
| `services/gateway` | Go | The only part a browser talks to. Checks sign-in tokens, limits requests, passes them on |
| `services/routing` | Go | Holds the road map in memory and finds up to five routes with A*, over gRPC |
| `services/environment` | Python, FastAPI | Every hour, turns air, crash and noise data into a numbered set of road costs. Also places, best time to leave and problem reports |
| `services/recommendation` | Python, FastAPI | Keeps each person's priorities, scores the routes for them and explains the choice |
| `web` | React, TypeScript, MapLibre | The map page |
| `prototype` | Python | The Phase 1 test that asked: do different routes exist here? |

Ready-made parts: Keycloak (sign-in), PostgreSQL with PostGIS, Redis and, for development, Mailpit.

The routing service keeps working if the environment service, PostgreSQL or Redis stops. It uses the last costs it has,
and the page says when they are old.

Times, air and noise on each road are estimates. [docs/DATA.md](docs/DATA.md) lists every data source and
its problems, and [docs/NUMBERS.md](docs/NUMBERS.md) lists every measured number.

Map data (c) OpenStreetMap contributors.
