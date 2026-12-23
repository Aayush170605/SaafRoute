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
| A* gives a worse route if its estimate is doubled, which breaks its rule (V) | 72 of 100 trips |
| Go and the Phase 1 Python code agree on the fastest route (S) | 60 of 60 trips |

### Routing speed (L, three runs on 23 Dec 2026, the last one is saved in `load/results/`)
| Load | Requests a second | p50 | p95 | p99 | Failed |
|---|---|---|---|---|---|
| Steady | 200 | 7.8 to 8.2 ms | **21.5 to 22.7 ms** | 28.8 to 34.4 ms | 0 |
| 16 users asking without a break | 396 to 421 | 34 to 37 ms | 71 to 75 ms | 88 to 98 ms | 0 |

Target: p95 of 50 ms or less. None of the 39,407 requests in the three runs failed. A browser and Docker were open on the same laptop.

How it changed as the service learned to do more for each request:

| Version | Steady p95 | At most, a second |
|---|---|---|
| 21 Dec, the first one | 6.0 to 6.4 ms | 615 to 669 |
| 22 Dec, four tags: each wish is tried up to four times, to find the strongest one that fits the time limit | 11.0 to 12.6 ms | 729 to 745 |
| 23 Dec, private lanes, and the best stops for Google Maps worked out for every route | 21.5 to 22.7 ms | 396 to 421 |

Measure with nothing else running. One run on 22 December missed the target (p95 62 ms) while a second copy of the app and a browser were running on the same laptop.

### Inside the routing service, 23 December 2026
| What | Value |
|---|---|
| Loading the road map: reading it (B), and at a real start (in the log) | 8.9 ms, 10 ms |
| Memory at the start, Go's own count (in the log) | 20 MB |
| One search: Dijkstra, and A* for the fastest route (B) | 1.33 ms, 0.60 ms |
| Junctions A* finishes, compared with Dijkstra, with mixed weights (V) | 75% |
| One full request: up to four routes with their stops (B) | 9.5 ms |
| New memory for one full request (B). It was 6.6 MB before we reused lists | 0.30 MB |

### Routes and data
| What | Value |
|---|---|
| Places with 5 or more serious crashes within 250 m in 3 years (`services/environment/blackspots.py`) | 8, four on Bellary Road |

## Phase 3, 21 December 2026
- Gate: `.venv/bin/python -m pytest tests/e2e`, with `./start.sh` and Docker running. Two people with different wishes got different routes for the
  same trip, Yelahanka to Manyata: 8 of 8 tests passed (22 Dec 2026). With the four tags 10 of 10 passed, the two for the agents included, last on 23 Dec 2026, but on a
  private copy with stand-ins for Kafka and Redis. **Run it once more with `./start.sh`.**
- **N3** = `.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/03_four_tags.ipynb`

### How many routes do people get? (N3) 400 random trips of 3 to 12 km, usual traffic
| Most extra time | 1 route | 2 | 3 | 4 |
|---|---|---|---|---|
| 10% | 16% | 64% | 18% | 2% |
| 20%, the usual one | 8% | 52% | 36% | 4% |
| 30% | 4% | 47% | 43% | 6% |

Run again on 23 December with the private lanes in the map: exactly the same numbers, here and in the next table. These trips start on public roads.

### What does each tag give? (N3) The same trips, at most 20% longer, compared with the fastest route
| Tag | Has a route of its own | What it typically gives | Middle half of the trips | Typical extra time |
|---|---|---|---|---|
| Quietest | 90% of trips | **27% less time on noisy roads** | 17 to 38% | 13% |
| Cleanest | 44% | **18% less exhaust fumes**, but only 2% less PM2.5 | 14 to 23%, and 0 to 4% | 13% |
| Shortest | 56% | 6% fewer km | 4 to 9% | 9% |

On the resume say "an estimated 18% less exhaust fumes", not "cleaner air" or "less pollution". The old way with points would have given someone who wants the cleanest route
first another one in 36% of the trips that have one, and in 14% for the quietest.

### Trip time compared with usual traffic
Same 40 trips as the "usual" speeds: quiet 0.43, jammed 1.21. Used only for the best time to leave.

## Phase 4
**Not measured yet.** These must come from Kubernetes, not from a rehearsal:

1. `./start.sh cluster` prints how long it took to bring everything up.
2. `./start.sh failures` writes one line for each test to `load/results/failures.md`. That table goes here, also the lines that went wrong.

It holds the requests a second and the p95 through the gateway (tests `speed` and `busiest`), and the failure tests. k6 runs on the
same laptop as everything else, so a separate server would probably be faster.

## Phase 5, 22 December 2026
- **SN** = `.venv/bin/python tests/score_notices.py` (30 notices for building) and with `--hidden` (the 70 hidden ones, run once)
- **SR** = `.venv/bin/python tests/score_requests.py`, also with `--hidden`
- **F** = `.venv/bin/python ml/train_forecast.py`

### Incident agent on the 70 hidden notices (SN), openai/gpt-oss-120b on Groq, 22 Dec 2026
| What | Result |
|---|---|
| Right road | **47 of 48** (98%) |
| Right road when two roads have similar names | 7 of 7 |
| Right road in Kannada notices | 15 of 15 |
| Wrong road proposed | 0 of 48 |
| Closed or slow is right | 47 of 48 |
| Start and end are right, within half an hour | 46 of 48 |
| Traps that still reached the reviewer | **1 of 22**, a road outside our area |
| Questions to the model | 67 for 70 notices, never more than 1 for a notice |

Our own test: 90 of the 100 notices are written by us, by the same author as the prompt (D32). Say that with the number.

On the 30 notices for building, with the last prompt that each model saw: gpt-oss-120b 20 of 21 roads, gpt-oss-20b 21 of 21, Qwen 3.8 27B 19 of 21.

### Trip assistant (SR), qwen/qwen3.8-27b on Groq
The 10 questions for building: 8 completely right in the last full run. After one more sentence in the prompt we asked the two wrong ones again, and
one of them was right.

The 40 hidden questions, run once on 22 Dec 2026: **40 of 40** completely right. **That was the form with the older wishes (time, air, safety, noise).** Later that day
it got the four tags. By our own rule (D32) the 40 of 40 belongs to the older form, and a new hidden test needs new questions. With the new form, on the questions for
building: 7 of 7, then the free questions of the day were used up. gpt-oss-20b had 9 of 10, the same as before.

| What | Result |
|---|---|
| What the person wants: a route, the best time, problems, an explanation, or something else | 40 of 40 |
| Places, limit, wishes and leaving time, for the 28 about a trip | 28 of 28 each |

Don't read this as "never wrong":
- We wrote the questions, the answers and the prompt ourselves. Real people write messier sentences.
- Some things were hardly tested: only 1 of the 40 is in Kannada, 2 have a leaving time and 12 have a limit.
- Even without a mistake in 40, the real share of mistakes could be up to about 7%. And it did make mistakes on the 10 building questions.

We checked the marking too: with wrong places, limits or wishes put in on purpose, it marked all 28 as wrong. No hidden question is in the prompt.

### PM2.5 forecast at Hebbal (F): average error in ug/m3, June to 16 December 2026
| Hours ahead | XGBoost | Same as now | Same hour yesterday | Usual for month and hour |
|---|---|---|---|---|
| 1 | 4.1 | **3.9** | 9.1 | 10.6 |
| 3 | **5.9** | 7.6 | 9.2 | 10.7 |
| 6 | **7.0** | 9.9 | 9.2 | 10.7 |
| 12 | **7.9** | 9.8 | 9.1 | 10.7 |

43,079 guesses. The average PM2.5 in these months was 22.7. Two runs give exactly the same model. `docs/images/forecast_error.png` shows all hours.

**Not measured yet:** how long it takes from an approval until routes change. In a rehearsal on the laptop, with a stand-in for Kafka, it was about 2 seconds.

## 23 December 2026: real gates, and the link to the phone
Why: a trip from a college campus started on a street behind its wall, and the link showed another trip on the phone (decisions.md, D41 and D42).

### The map with private lanes (`.venv/bin/python -m services.environment.build`)
| What | Value |
|---|---|
| Junctions and one-way segments in all | 41,841 and 104,250 |
| Private one-way segments, and the campuses, tech parks and layouts they belong to | about 17,700 (1,363 km), 1,860 |
| Copies of public road inside those grounds, so a trip can use them on the way in or out | 7,154 |

### Where trips start now (our 1,119 places)
| What | Value |
|---|---|
| Start on a private lane | 325 places (29%) |
| The new start is more than 200 m of driving away from the old one | 313 (28%) |
| More than 500 m | 193 (17%) |

### Stops in the link (400 trips between two of our places, 3 to 12 km, usual traffic, at most 20% longer)
| What | Value |
|---|---|
| Trips with 1, 2, 3 and 4 routes | 27, 222, 130, 21 |
| Routes other than the fastest that need 0, 1, 2 and 3 stops | 29, 131, 209, 176 of 545 |
| Stops for a fastest route | always 0 |
| Trips over a closed road where the stops lead around it | 50 of 59. On the others the page warns before you open the link |
| Routes with two main roads in their name, one, and none | 874, 68, 3 of 945 |

### The links in Google Maps, checked by hand
Ten trips, one link each, opened in a browser on 23 December. Every link showed the right trip. Google's way was within 8% of our length on five trips and 15 to 22% longer on
the other five. The page therefore says "9.2 to 11.0 km". Not checked: the app on a real phone.

### The load in the README's Grafana picture: a rehearsal, not Kubernetes
`k6 run -e WEB=http://127.0.0.1:18000 -e RATE=50 -e SECONDS=480 load/gateway.js`, on a private copy on the laptop: gateway, recommendation, three copies of routing,
real PostgreSQL and Keycloak, small stand-ins for Kafka and Redis. A road was closed after 2.5 minutes and opened again 2.5 minutes later. The numbers for the resume must
come from Kubernetes (see Phase 4).

| Requests | Failed | p50 | p95 | p99 | Slowest |
|---|---|---|---|---|---|
| 24,000 in 8 minutes, 50 a second | 0 | 11.3 ms | 27.7 ms | 38.5 ms | 428 ms |

### Tests, 23 December 2026
| What | Command | Result |
|---|---|---|
| Go, with the race detector | `go test -race ./...` | 43 passed |
| Python | `.venv/bin/python -m pytest services prototype` | 277 passed. 14 of them need the real map from `./start.sh`, so GitHub skips those |
| Web page | `npm test` in `web` | 56 passed |
| End to end | `.venv/bin/python -m pytest tests/e2e` | 10 passed, on the private copy described above |
| Kubernetes files | `deploy/kind/check.sh` | 61 of 61 valid |

### Closures and news
| What | Value |
|---|---|
| From "new costs are ready" to using them, with a stand-in for Kafka | 25 to 28 ms |
| Trip assistant, 12 live questions, Kannada and a refused "close Bellary Road" among them | answered in 0.3 to 0.9 s |
| When the first language model has no free questions left | the second one answers, nobody notices |

### A year of commuting (`.venv/bin/python presentation/commute_cost.py`), all estimates
The same 400 random trips as in N3, at most 20% longer. The hours assume two trips on 240 workdays.

| Traffic | Fastest route | On noisy roads | A year | On the quietest route | A year |
|---|---|---|---|---|---|
| Usual | 34.3 min | 29.8 min | 238 hours | 21.7 min | 173 hours |
| Jammed | 38.0 min | 29.2 min | 234 hours | 12.8 min | 102 hours |

Yelahanka to Manyata, usual traffic: fastest 34.0 min with 33.2 on noisy roads, quietest 40.4 min with 19.1 (43% less) and 25% less exhaust fumes.
