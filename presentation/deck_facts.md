# Deck facts: SaafRoute

Every fact that may go on a slide, with its source. Not in this list means not in the deck. Written on 23 December 2026.
"Estimated" must stay beside every number that is marked (estimated).

## Target user
- People who drive the same trip every day in North Bengaluru, between Hebbal and Yelahanka. (README, "The problem")
- Persona: **Ravi**, drives from Yelahanka to Manyata Tech Park, wants quiet first. He is made up. The name and his order come from our demo account
  (`deploy/keycloak/setup.py`, `tests/e2e/test_signed_in.py`). Never show him as a real person.
- Second demo person: **Asha**, wants fast first. Same trip, another recommendation. (`tests/e2e/test_signed_in.py`)

## Problem
- Maps choose by time. The noise and the air on the way are not shown. (README, "The problem")
- Three pains: hidden noise, hidden fumes, no real choice.

## Evidence
- 84.5 dB(A) by day at Hebbal Junction. (study: ijfmr.com/papers/2026/4/85964.pdf, in docs/DATA.md)
- The limit for a commercial area is 65 dB(A) by day, for a residential one 55. (dpcc.delhi.gov.in/dpcc/noise-standards, read on 23 Dec 2026)
- Residential streets measured 53 to 64 dB(A). (acoustics study of three sites, docs/DATA.md)
- 4.5 times more soot on major roads than on residential ones, measured while driving. (CSTEP and ILK Labs, docs/DATA.md)
- Google Maps offers the fastest route and a fuel-saving one. Its help page names no choice by noise or air.
  (support.google.com/maps/answer/11470237, read on 23 Dec 2026)

## Cost (estimated)
- Typical trip of 3 to 12 km in usual traffic: 34 minutes, 30 of them on roads of 70 dB(A) or more. (`presentation/commute_cost.py`, 400 random trips)
- **About 240 hours a year:** 30 min x 2 trips x 240 workdays. ASSUMPTION: 5 days x 48 weeks. Our own estimate, call it one.
- With the quietest route of each trip: 22 minutes instead of 30, about 175 hours. (same script)
- Not used: "168 hours a year lost in traffic" (TomTom). SaafRoute doesn't fix traffic, so it isn't our number to show.

## Before and after: Yelahanka to Manyata, usual traffic (all estimated, `presentation/commute_cost.py`)
| | Fastest | Quietest |
|---|---|---|
| Minutes | 34 | 40 |
| Minutes on noisy roads | 33 | 19 (43% less) |
| Exhaust fumes | | 25% less |
| Kilometres | 10.7 | 9.3 |
| Via | Bellary Road, Outer Ring Road | Yelahanka Road, Manyata Gate 4 Road |
- Say the price too: 6 minutes longer. PM2.5 hardly changes (4% less), so don't claim cleaner air in general.
- The pictures in docs/screenshots were taken in quiet traffic (15 and 18 min). Take new ones with an office-hour departure, so that they match.

## What works end to end (demo-safe)
- Sign up, three questions, Start and Drop, up to four routes with tags and a reason. (10 of 10 end-to-end tests, 23 Dec 2026)
- Two people, same trip, different recommendations. (tests/e2e)
- Open in Google Maps, QR code, or email to yourself. (tests/e2e. Ten links checked by hand, docs/NUMBERS.md)
- Trip assistant and notice reader, English and Kannada. (docs/NUMBERS.md, "Closures and news")
- Approve a closure, and open pages get new routes by themselves. (tests/e2e/test_agents.py)
- `./start.sh` with Docker ran on 23 Dec: places, assistant and problems all answered. (Aayush's terminal)

## What does NOT work yet (keep out of the demo, may go under "Next")
- Kubernetes: chart, network rules and failure tests are written and checked, never run in a cluster. (README, "Scope for improvement")
- No public server. Google sign-in is built but has no keys. Emails stay in Mailpit without a mail account.
- The Google Maps link on a real iPhone is not confirmed.
- No live traffic, one air station, no recorded drives.

## Numbers (measured)
- 1,000 of 1,000 random trips: A* has the same cost as Dijkstra. (`go test -v ./services/routing/search`)
- p95 22 ms for a full search at 200 requests a second, 0 of 39,407 failed, same laptop. (docs/NUMBERS.md, "Routing speed")
- About 400 full searches a second at most, one copy, one laptop. (same)
- 27% less time on noisy roads, typical for the quietest route (estimated). It exists on 90% of trips. (notebooks/03_four_tags.ipynb)
- 18% less exhaust fumes, typical for the cleanest route (estimated), on 44% of trips. Only 2% less PM2.5. (same)
- 92% of trips get two or more routes at 20% extra time. (same)
- AI notice reader: 47 of 48 roads right, none wrong, 21 of 22 traps stopped, 70 hidden notices, run once. Say with it: 90 of the 100 notices are our own.
  (docs/NUMBERS.md, "Incident agent")
- Forecast 3 hours ahead: error 5.9 against 7.6 for "same as now", in ug/m3, June to December 2026. (docs/NUMBERS.md)
- 386 automated tests. (docs/NUMBERS.md, "Tests")
- 79,440 one-way road segments, 1,119 places, 1,860 campuses and layouts with their real gates. (docs/NUMBERS.md)
- People who tried it, apart from Aayush: NEEDS SOURCE
- What a user said about it: NEEDS SOURCE
- Time from an approval to new routes, with the real Kafka: NEEDS SOURCE (a rehearsal took about 2 s, so leave the number out)

## Workflow (in the order the code runs)
1. Start and Drop, picked or typed as a sentence. (web/src/Planner.tsx, services/agents/assistant.py)
2. Gateway checks the sign-in and counts requests. (services/gateway/api/api.go)
3. Find the door: nearest road, or the campus lanes to its real gate. (services/routing/graph/door.go)
4. Search: A* for fastest, shortest, quietest, cleanest. (services/routing/search, services/routing/routes/routes.go)
5. Put them in the person's order, with one reason each. (services/recommendation/tags.py, words.py)
6. Hand over to Google Maps with the fewest stops. (services/routing/routes/stops.go, web/src/Share.tsx)
- Beside it, the AI stage: notice -> language model fills a form -> fixed checks -> a person approves -> new road costs over Kafka.
  (services/agents/incident.py, services/environment/checks.py, incidents.py, costs.py)
- Fallback (dashed): environment, Kafka, Redis or PostgreSQL stops -> routing answers with the last road costs, and the page says how old they are.

## Stack (from go.mod, requirements.txt, package.json, compose.yaml)
- Interface: React 19, TypeScript 7, MapLibre
- Backend and APIs: Go 1.27, gRPC, Python 3.12, FastAPI, Keycloak
- AI and ML: LangGraph, Groq (gpt-oss-120b, Qwen 3.8 27B), XGBoost, MCP
- Data: PostgreSQL 18 with PostGIS, Redis, Kafka
- Tooling: Docker Compose, GitHub Actions, OpenTelemetry, Grafana, k6
- Helm and kind belong under "Next" until the cluster has run.

## Technical highlights
1. Our own route search in Go. Hard: four wishes within one time limit. Result: 1,000 of 1,000 against Dijkstra, p95 22 ms.
2. An AI that may only propose. Hard: hoaxes and planted orders. Result: 47 of 48 roads, 0 wrong, 21 of 22 traps stopped.
3. A link that keeps Google near our route. Hard: a link carries points, not a route. Result: 10 of 10 links showed the right trip. Google's way was within
   8% of our length on five, 15 to 22% longer on the other five.
- Open by design: a reason with both sides for every route, trips are never stored, estimates are called estimates, routes go on when a part stops.

## Brand
- Colours: web/src/palette.ts. Cream #FBF9CA, yellow #F2F098, sage #9CB687, moss #7B9268, ink #1B2016. Muted #515441 is the app's own mix of 76% ink and 24% cream.
- Roles: primary moss, accent yellow, background cream, surface sage, text ink, muted #515441.
- Contrast: ink on cream 15.4, muted on cream 7.2, ink on sage 7.5, ink on yellow 14.0. Moss on cream is 3.2, so shapes and large text only. Yellow on cream can't be
  read, so the accent is a yellow marker behind ink, as "chosen" is in the app. On the ink closing slide yellow is the text (14.0).
- Fonts: DM Sans and DM Mono (web/package.json), not installed on this Mac. So Aptos in PowerPoint.
- Logo: web/public/icon.svg
