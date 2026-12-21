# Measured numbers

If a number isn't here, it doesn't go on the resume. Run commands from the repo folder.

- **N1** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/01_route_check.ipynb`
- **N2** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/02_air_data.ipynb`

- **T** = `./start.sh test` (runs the tests, then the second go or no-go test)
- **C** = `.venv/bin/python -m prototype.crashes`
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
| Routes checked against NetworkX (T) | 100 of 100 random trips have the same cost |
| First start on a clean copy, map data only (`./start.sh`) | 99 seconds |
