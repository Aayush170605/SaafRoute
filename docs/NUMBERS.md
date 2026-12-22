# Measured numbers

If a number isn't here, it doesn't go on the resume. Run commands from the repo folder.

- **N1** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_route_check.ipynb`
- **N2** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/02_air_data.ipynb`

- **T** = `.venv/bin/python -m prototype.gate` (the second go or no-go test)
- **S** = `./start.sh test`
- **L** = `NO_DOCKER=1 ./start.sh load`
- **B** = `go test -run xxx -bench . ./services/routing/...`
- **V** = `go test -v ./services/routing/search`
- **C** = `.venv/bin/python -m services.environment.crashes`
- **G** = `.venv/bin/python -m prototype.gps`

All times and all changes in air, crashes and noise below are **estimates**. Speeds haven't been checked on
real trips yet (CP-28).

## Phase 1, 21 December 2026

### Road map (N1)
| What | Value |
|---|---|
| Junctions | 32,352 |
| One-way road segments | 79,440 |
| Major, arterial, residential (one-way km) | 147, 651, 4,375 |
| Traffic signals mapped | 129 |

### First go or no-go test: the five trips (N1). Not passed
Needed to pass: 3 of 5.

| Test | Qualify |
|---|---|
| The plan's test, judged on PM2.5 | **0 of 5** |
| The plan's test, less time on major roads also counts | **2 of 5** |
| Same, but route 2 can't just run beside route 1 | **1 of 5** |
| Best of four searches, judged on PM2.5 | **1 of 5** |

| Trip | Fastest | Extra time | Shared | PM2.5 (A, B) | Beside route 1 |
|---|---|---|---|---|---|
| Galleria to MAHE | 15.2 min | 0% | 100% | 0%, 0% | 100% |
| Mall of Asia to Galleria | 7.6 min | +10% | 66% | +4%, +5% | 100% |
| Amazon to L&T | 16.5 min | +8% | 40% | +1%, +1% | 65% |
| Supermarket to Ryan | 11.3 min | 0% | 100% | 0%, 0% | 100% |
| MAHE to French Treaty | 15.0 min | +1% | 86% | -4%, -5% | 88% |

### The same question for 100 random trips of 3 to 12 km (N1, seed 42, best of four searches)
| Assumption | Has a separate route | Cleaner air | Cleaner air or less major road | Typical PM2.5 change | Cut of 5% or more |
|---|---|---|---|---|---|
| Start speeds (35, 25, 18) | 80% | 34% | 69% | -4% | 15% |
| Primary counts as arterial | 80% | 31% | 70% | -3% | 8% |
| Slow traffic (20, 18, 15) | 90% | 53% | 77% | -4% | 19% |

"Typical" is the middle value among trips that qualify on air.

### Air data at Hebbal (N2)
| What | Value |
|---|---|
| Usable PM2.5 hours, Jan 2024 to 16 Dec 2026 | 23,704 of 25,944 (91.4%) |
| Average PM2.5 at 5 pm and 8 pm | 24.7 and 35.1 ug/m3 |
| Hottest hour with no time conversion | 2 pm |
| Best match with OpenAQ | 0 hours shift, correlation 0.91 |
| Days with a stuck temperature sensor | 165 of 990 |

### Second go or no-go test: 16 trips between the plan's five places (T). Passed
Rules written before running it: `decisions.md`, D6. Needed: 60% in every traffic state.

| Traffic | Has a different route | **Qualifies** | Better on something, worse on nothing | PM2.5 | Fumes | Crashes | Noise |
|---|---|---|---|---|---|---|---|
| Quiet | 69% | **69%** | 62% | 25% | 62% | 69% | 62% |
| Usual | 69% | **69%** | 62% | 19% | 62% | 69% | 62% |
| Jammed | 94% | **94%** | 75% | 38% | 75% | 94% | 94% |

The last four columns show how many trips have a qualifying route that is at least 5% better on that one thing.

The same rules on other trips:

| Trips | Quiet | Usual | Jammed |
|---|---|---|---|
| Aayush's first five | 40% | 60% | 60% |
| 100 random trips, 3 to 12 km (seed 42) | 80% | 77% | 98% |

### Crash data (C)
| What | Value |
|---|---|
| Injury crashes placed on roads, 2016 to 2023 | 840 |
| Per km a year, one direction: major, arterial, residential | 0.855, 0.247, 0.017 |
| 2022 and 2023 crashes on the riskiest 10% of roads, learned from 2016 to 2021 | 53% of 359 |
| The same, knowing only the road type | 52% |

### Speeds
| What | Value |
|---|---|
| "Usual" speeds that match TomTom's 16.6 km/h average (`./start.sh fresh`) | 20.8, 14.9, 10.7 km/h |
| Usable GPS drives so far (G) | 4, from 4.8 to 27.0 km/h |

### Prototype
| What | Value |
|---|---|
| Routes checked against NetworkX (S) | 100 of 100 random trips have the same cost |
| First start on a clean copy, map data only (`./start.sh`) | 99 seconds |

## Phase 2, 21 December 2026
Measured on an Apple Silicon laptop, with k6 running on the same laptop.

### Are the routes right?
| What | Value |
|---|---|
| A* has the same cost as Dijkstra, random trips and random weights (V) | **1,000 of 1,000** |
| Dijkstra has the same cost as Bellman-Ford, a slower and simpler method (V) | 300 of 300 |
| A* gives a worse route if its estimate is doubled, which breaks its rule (V) | 74 of 100 trips |
| Go and the Phase 1 Python code agree on the fastest route (S) | 60 of 60 trips |

### Routing speed (L, three runs, the last one is saved in `load/results/`)
| Load | Requests a second | p50 | p95 | p99 | Failed |
|---|---|---|---|---|---|
| Steady | 200 | 2.6 to 2.7 ms | **6.0 to 6.4 ms** | 7.6 to 7.7 ms | 0 |
| 16 users asking without a break | 615 to 669 | 21 to 22 ms | 45 to 49 ms | 59 to 69 ms | 0 |

Target: p95 of 50 ms or less. One earlier run missed it at the steady load (p95 62 ms, 198 a second), while a second copy
of the app and a browser were running on the same laptop. So measure with nothing else running.

### Inside the routing service
| What | Value |
|---|---|
| Loading the road map: reading it (B), and at a real start (in the log) | 2.2 ms, 4 to 8 ms |
| Memory: Go's own count at start (in the log), and the whole program after some use (`ps`) | 11 MB, 40 MB |
| One search: Dijkstra, and A* for the fastest route (B) | 1.17 ms, 0.51 ms |
| Junctions A* finishes, compared with Dijkstra, with mixed weights (V) | 79% |
| One full request, several searches (B) | 3.2 ms |
| Memory used by one request, before and after reusing lists (B) | 6.6 MB, 0.18 MB |

### Routes and data
| What | Value |
|---|---|
| Trips between the plan's five places with a clearly different route: quiet, usual, jammed | 13, 13 and 18 of 20 |
| Places with 5 or more serious crashes within 250 m in 3 years (`services/environment/blackspots.py`) | 8, four on Bellary Road |

## Phase 3, 21 December 2026
- Gate: `.venv/bin/python -m pytest tests/e2e`, with `./start.sh` and Docker running: 8 of 8 passed (22 Dec 2026). Two people with
  different priorities got different routes for the same trip, Yelahanka to Manyata.
- **N3** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/03_scoring.ipynb`

### Recommendations (N3): 100 random trips, all 24 rankings, usual traffic
| What | Value |
|---|---|
| The recommended route is the fastest one | 38% |
| "No clear difference" | 38% |
| Trips where different priorities can give different routes | 76% |

### If our start values are a little wrong (N3)
| Changed | Recommendations that change |
|---|---|
| Weight of the first priority, 0.45 or 0.60 instead of 0.52 | 5%, 7% |
| Fully happy with 0% or 10% extra time instead of 5% | 9%, 10% |
| Unhappy at 25% or 40% more instead of 30% | 2%, 3% |
| Fully happy with 20% or 40% less instead of 30% | 9%, 9% |
| "Close" means within 0.03 or 0.08 instead of 0.05 | 7%, 10% |

So no single number decides much. The last one matters most for how often we say "no clear difference": 25% to 54%.

### Trip time compared with usual traffic
Same 40 trips as the "usual" speeds: quiet 0.43, jammed 1.21. Used only for the best time to leave.

## Phase 4
**Not measured yet.** These must come from Kubernetes, not from a rehearsal:

1. `./start.sh cluster` prints how long it took to bring everything up.
2. `./start.sh failures` writes one line for each test to `load/results/failures.md`. That table goes here, also the lines that went wrong.

It holds the requests a second and the p95 through the gateway (tests `speed` and `busiest`), and the failure tests. k6 runs on the
same laptop as everything else, so a separate server would probably be faster.
