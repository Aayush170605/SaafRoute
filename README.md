<p align="center">
  <img src="web/public/icon.svg" width="76" alt="SaafRoute logo">
</p>

<h1 align="center">SaafRoute</h1>

<p align="center">
  <b>Every map knows the fastest way. SaafRoute knows what matters to you.</b><br>
  The fastest, shortest, quietest and cleanest way across North Bengaluru, with yours on top and the reason in one sentence.
</p>

<p align="center">
  <img alt="Go 1.27" src="https://img.shields.io/badge/Go-1.27-7B9268">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-7B9268">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-7B9268">
  <img alt="TypeScript 7" src="https://img.shields.io/badge/TypeScript-7-7B9268">
  <img alt="PostgreSQL 18 with PostGIS" src="https://img.shields.io/badge/PostgreSQL-18%20%2B%20PostGIS-7B9268">
  <img alt="Kafka 4" src="https://img.shields.io/badge/Kafka-4-7B9268">
  <img alt="Kubernetes Helm chart" src="https://img.shields.io/badge/Kubernetes-Helm%20chart-7B9268">
  <br>
  <img alt="386 tests passing" src="https://img.shields.io/badge/tests-386%20passing-9CB687">
  <img alt="A* equals Dijkstra on 1,000 of 1,000 trips" src="https://img.shields.io/badge/A*%20%3D%20Dijkstra-1%2C000%20of%201%2C000%20trips-9CB687">
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-9CB687">
</p>

<p align="center">
  <img src="docs/screenshots/demo.gif" width="100%" alt="A tour of SaafRoute: random letters turn into the welcome text, a person puts four words in order, gets four routes, and a second person gets another recommendation for the same trip">
</p>

<table>
  <tr>
    <td align="center" width="20%"><b>1,000 of 1,000</b><br><sub>random trips where our A* matches Dijkstra exactly</sub></td>
    <td align="center" width="20%"><b>22 ms</b><br><sub>p95 for a full search of up to four routes, at 200 requests a second</sub></td>
    <td align="center" width="20%"><b>27% less</b><br><sub>time on noisy roads, typical for the quietest route (estimated)</sub></td>
    <td align="center" width="20%"><b>47 of 48</b><br><sub>roads found by the AI notice reader in a hidden test, none wrong</sub></td>
    <td align="center" width="20%"><b>386</b><br><sub>automated tests in Go, Python and TypeScript, down to real sign-ins</sub></td>
  </tr>
</table>

*Saaf* (साफ़) is Hindi for clean.

---

## Contents

- [The problem](#the-problem)
- [The idea: your order, no secret score](#the-idea-your-order-no-secret-score)
- [What SaafRoute does](#what-saafroute-does)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Tech stack](#tech-stack)
- [Architecture](#architecture)
- [The data: what is real, what we built, what we estimate](#the-data-what-is-real-what-we-built-what-we-estimate)
- [The four tags, explained](#the-four-tags-explained)
- [From our map to your phone](#from-our-map-to-your-phone)
- [The AI: it reads, rules check, a person decides](#the-ai-it-reads-rules-check-a-person-decides)
- [Engineering highlights](#engineering-highlights)
- [Testing and quality](#testing-and-quality)
- [Observability](#observability)
- [Privacy and security](#privacy-and-security)
- [API reference](#api-reference)
- [Repository layout](#repository-layout)
- [Credits](#credits)
- [Scope for improvement](#scope-for-improvement)

---

## The problem

Ask any map for a route and it answers one question: what is fastest? For a drive that you make twice a day,
that is only half of the question.

The other half has been measured here. Hebbal Junction reaches 84.5 dB(A) by day, while residential streets measure 53
to 64. A survey that drove Bengaluru's roads with air sensors found about 4.5 times more soot on major roads than on
residential ones. None of this shows when two routes are compared by minutes alone.

And where apps do offer a "better" route, they rarely say what makes it better. A score of 87 can't be checked, and it
weighs things the way its makers like, not the way you do.

## The idea: your order, no secret score

- **You put four words in your order.** Fastest, shortest, quietest, cleanest. The route with your first word is
  recommended, and the others follow in your order. Two people get different recommendations for the same trip, and
  both can see why.
- **A tag has to be earned.** "Quietest" needs at least 5% less time on noisy roads than the fastest route, "Shortest"
  at least 2% fewer kilometres. If no route manages that within your limit, the fastest route keeps the tag and the
  page says so.
- **The reason is one sentence, with both sides.** For example: *"3 min longer than the fastest and 1.5 km shorter, with about 43% less
  time on noisy roads and 28% less exhaust fumes (estimated)."*
- **You set the price.** At most 10%, 20% or 30% longer than the fastest route.
- **Estimates are called estimates:** on the page, in the email, and in
  [their own section](#the-data-what-is-real-what-we-built-what-we-estimate) of this README, each with its source.

## What SaafRoute does

| Part | What you get |
|---|---|
| **Planner** | Choose Start and Drop from known places, by search (1,119 places, forgiving about spelling) or by tapping the map. Up to four routes with minutes, kilometres, tags and a reason. Each route says which main roads it takes, and all its numbers are one tap away. Nothing is filled in for you, and picking the other end's place turns the trip around. |
| **A map that explains itself** | "Start" and "Drop" flags with the names of the places, every route named on its line with its minutes, arrows in the direction of the trip, and labels that move aside so that nothing covers anything. |
| **Real gates** | A trip from a campus, tech park or gated layout starts inside it and leaves through its real gate, not from the nearest street behind the wall. The map knows 1,860 such places. |
| **On your phone** | Open the route in Google Maps, scan its QR code, or email it to yourself. SaafRoute picks the fewest stops that keep Google near your route, and tells you how many kilometres Google should show. |
| **Air** | The newest PM2.5 reading from the Hebbal station with its time, and the best hour to leave in the next 12 hours, from our own forecast. |
| **Road problems** | Signed-in people report a closed or slow road by tapping it. Approved problems change everyone's routes within seconds and end by themselves. A page that is open finds the new routes on its own. |
| **Notice reader** | An AI agent reads a traffic notice in English or Kannada, finds the road, and puts a proposal in front of a reviewer. |
| **Trip assistant** | *"Jakkur to Hebbal, clean air, at most 10% longer"* becomes a filled-in trip, in English or Kannada. If one language model is busy, a second one takes over. |
| **For AI apps** | An MCP server with four read-only tools, so assistants such as Claude can plan trips here. |
| **Your account** | Email and password, or Google if you switch it on. Three short questions, and your order is saved. |
| **Platform** | Five services of our own, news over Kafka, one command to start it all, a Helm chart for Kubernetes, and a trace of every request in Grafana. |

---

## Screenshots

<table>
  <tr>
    <td width="78%"><img src="docs/screenshots/planner.jpg" alt="Four routes for one trip on the map, the quietest one recommended with its reason"></td>
    <td width="22%"><img src="docs/screenshots/phone-routes.jpg" alt="The same trip on a phone"></td>
  </tr>
  <tr>
    <td><b>One trip, four routes.</b> The recommended one is dark, with arrows. The others are one tap away.</td>
    <td><b>The same on a phone.</b> The panel moves to the bottom.</td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/welcome.jpg" alt="Welcome page"></td>
    <td width="50%"><img src="docs/screenshots/questions.jpg" alt="Putting the four tags in order"></td>
  </tr>
  <tr>
    <td><b>Welcome.</b> A page of random letters that turns into what SaafRoute is, why it exists and what makes it different.</td>
    <td><b>Three questions.</b> Your name if you like, your order of the four tags, and how much longer a route may take.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/places.jpg" alt="The search box opens into a list of known places"></td>
    <td width="50%"><img src="docs/screenshots/numbers.jpg" alt="A route with its QR code and all its numbers"></td>
  </tr>
  <tr>
    <td><b>Start and Drop.</b> One tap on a known place, a search, or a point on the map.</td>
    <td><b>On to the phone.</b> The QR code, what Google Maps will show, and every number behind the reason.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/assistant.jpg" alt="The trip assistant"></td>
    <td width="50%"><img src="docs/screenshots/review.jpg" alt="A reviewer checks a proposal of the notice reader"></td>
  </tr>
  <tr>
    <td><b>Trip assistant.</b> It shows how it understood you, so a mistake is easy to see.</td>
    <td><b>Review.</b> The notice, the road that the agent found, and one decision. Approving needs a held button.</td>
  </tr>
</table>

<sub>Maps in the pictures: OpenFreeMap, © OpenMapTiles, data from OpenStreetMap.</sub>

### Under the hood

<p align="center"><img src="docs/screenshots/grafana.jpg" width="100%" alt="Grafana dashboard with 50 requests a second, none failed, shared evenly by three copies of routing"></p>

**Grafana during a load test.** 50 route searches a second through the front door, shared by three copies of routing on one laptop. A road closes
and opens again halfway: the cost version steps up twice, and no request fails.

<p align="center"><img src="docs/screenshots/trace.jpg" width="100%" alt="One request, step by step: gateway, recommendation and routing with their times"></p>

**One request, step by step.** From the sign-in check to the stops for the map link, with the time that each step took.

---

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) running, Go 1.27, Node.js 22 and Python 3.12. It is
tested on a Mac, where the last three come with `brew install go node python@3.12`.

```bash
git clone https://github.com/Aayush170605/SaafRoute.git
```
```bash
cd SaafRoute
```
```bash
./start.sh
```

That is all. `start.sh` installs what is missing, downloads the road map, builds the services and the page, starts everything and
opens your browser. The first start takes a few minutes, later ones a few seconds. Control+C stops it.

### Open it

| What | Address | Sign in with |
|---|---|---|
| SaafRoute | http://localhost:8000 | Your own account with any email address and password. It stays on your computer |
| The same, as a demo | http://localhost:8000 | `ravi@example.com`, `asha@example.com` or `reviewer@example.com`. Password: `local-only-demo` |
| Emails | http://localhost:8126 | Nothing. Every email lands here until you add a mail account |
| Grafana | http://localhost:3300 | Nothing |
| The database, read-only | http://localhost:8000/database | `admin` and `local-only`, or your own `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env` |
| Accounts, in Keycloak | http://localhost:8180 | The same login as for the database |

**Switch on live air and the AI:** put two free keys in `.env`, then start again. Everything else works without them.

| Key | For | Free from |
|---|---|---|
| `OPENAQ_API_KEY` | Live PM2.5 and the 12-hour forecast | [OpenAQ](https://explore.openaq.org/register) |
| `GROQ_API_KEY` | The notice reader and the trip assistant | [Groq](https://console.groq.com/keys) |

<details>
<summary>All settings in <code>.env</code></summary>

`start.sh` makes `.env` from [.env.example](.env.example) and never prints a key.

| Variable | Default | Purpose |
|---|---|---|
| `OPENAQ_API_KEY` | empty | Live air readings |
| `GROQ_API_KEY` | empty | The language models |
| `MODEL_PROVIDER` | `groq` | `ollama` uses a model on your own computer, without a key |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | `admin`, `local-only` | Your login for the database page and for Keycloak |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | empty | Adds "Sign in with Google" |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | empty | A real mail account. New people must then confirm their address |
</details>

<details>
<summary>More commands</summary>

| Command | What it does |
|---|---|
| `./start.sh test` | Runs the Go, Python and web tests side by side |
| `./start.sh load` | Measures the routing service with k6 (`brew install k6`) |
| `./start.sh fresh` | Builds the map again, then starts |
| `.venv/bin/python -m pytest tests/e2e` | Tests the whole system with real sign-ins, while `./start.sh` runs |
| `NO_DOCKER=1 ./start.sh` | Runs without Docker: plan trips as a guest, with nothing saved |
| `./start.sh cluster` | Runs everything in a small Kubernetes on your computer (`brew install kind helm`, 8 GB for Docker) |
| `./start.sh failures` | Breaks parts of that cluster on purpose while k6 asks for routes, and writes down what happens |
| `./start.sh cluster stop` | Removes the cluster |
</details>

---

## Tech stack

| Layer | Technology | Why |
|---|---|---|
| Route search | Go 1.27, our own Dijkstra and A*, gRPC | The whole road map fits in memory as plain arrays, so a search takes under a millisecond |
| Gateway | Go standard library, golang-jwt, Redis | One small door: sign-in checks, limits and request numbers in one place |
| Data and people | Python 3.12, FastAPI, pandas, GeoPandas, OSMnx | The best tools for maps and tables, with typed requests |
| Database | PostgreSQL 18 with PostGIS 3.6 | "Which road is nearest to this point?" is one query. Each service has its own schema and user |
| News between services | Kafka 4.4 (KRaft, one broker) | New road costs reach every copy of routing without a restart, and a service that was away catches up |
| Cache and counters | Redis 8.4 | The newest road costs, and the request limits |
| Sign-in | Keycloak 26 with PKCE, in our own look | Passwords never touch our code |
| AI | LangGraph, Groq (gpt-oss-120b, Qwen 3.8 27B), MCP | Saved progress after every step, open models, answers that must fit a fixed form |
| Forecast | XGBoost | One small model that beats three simple guesses, trained in seconds |
| Web | React 19, TypeScript 7, MapLibre GL, Vite | A real vector map in our own colours, no UI library |
| Watching | OpenTelemetry, Prometheus, Grafana, Jaeger | One number follows a request through every service |
| Quality | Go test with the race detector, pytest, Vitest, ruff, k6, GitHub Actions | Every push runs the tests on a real PostgreSQL and a real Kafka |
| Delivery | Docker Compose, Helm, kind | One command starts everything on a laptop, a second one puts it into Kubernetes |

---

## Architecture

```mermaid
flowchart TB
  B["Browser<br/>React, MapLibre"] --> G
  M["AI apps<br/>over MCP"] --> G
  KC["Keycloak<br/>sign-in"] -.->|public keys| G
  G["<b>gateway</b><br/>Go<br/>who is asking, how often"]
  G -->|trips, preferences| R["<b>recommendation</b><br/>Python<br/>your order, the reasons"]
  G -->|places, problems, best time| E["<b>environment</b><br/>Python<br/>air, noise, crashes, costs"]
  G -->|questions, notices| A["<b>agents</b><br/>Python<br/>assistant, notice reader"]
  R -->|gRPC| X["<b>routing</b><br/>Go, one copy or many<br/>road map in memory, A*"]
  A -->|may only propose| E
  A -->|text in, a form out| L["Groq<br/>language models"]
  O["OpenAQ<br/>Open-Meteo"] -->|live air, weather| E
  E -->|road costs| C[("Redis")]
  E -->|news| K{{"Kafka"}}
  C --> X
  K --> X
  R & E & A --> D[("PostgreSQL<br/>PostGIS")]
  classDef ours fill:#9CB687,stroke:#1B2016,color:#1B2016
  classDef other fill:#FBF9CA,stroke:#7B9268,color:#1B2016
  class G,R,X,E,A ours
  class B,M,K,D,C,KC,L,O other
```

| Service | Language | Owns |
|---|---|---|
| **gateway** | Go | The only part a browser can reach. Checks who is asking, counts requests, passes them on |
| **routing** | Go | The road map in memory. Finds up to four routes for a trip |
| **recommendation** | Python | Each person's order. Sorts the routes, writes the reasons, sends the email |
| **environment** | Python | Everything about roads: air, noise, crashes, problems, places and the forecast. Turns them into road costs |
| **agents** | Python | The notice reader, the trip assistant and the MCP server |

- **Formulas live in one place.** Python turns data into numbers for each road, and Go only adds them up. Changing a formula never
  touches the search.
- **Routing depends on nothing while it runs.** With the database, Kafka, Redis and the environment service all stopped, it still answers
  with the last road costs it has, and the page says how old they are.
- **Routing knows nothing about people, and recommendation knows nothing about roads.** Routing gives each route its tags. Only
  recommendation knows whose order it is.

### How a trip becomes four routes

```mermaid
flowchart LR
  P["Start and Drop"] --> D["Find the door:<br/>nearest road, or<br/>the campus lanes"]
  D --> F["Fastest route<br/>A*"]
  F --> W["Shortest, quietest, cleanest<br/>searched side by side"]
  W -->|"longer than the limit?<br/>try a weaker wish"| W
  W --> T["Give each tag<br/>to one route"]
  T --> S["Choose stops<br/>for the phone"]
  S --> O["Your order,<br/>one reason each"]
  classDef step fill:#9CB687,stroke:#1B2016,color:#1B2016
  class P,D,F,W,T,S,O step
```

### How one air reading reaches every route

```mermaid
sequenceDiagram
  participant O as OpenAQ
  participant E as environment
  participant P as PostgreSQL
  participant K as Kafka
  participant R as Redis
  participant X as routing, every copy
  O->>E: newest PM2.5 at Hebbal
  E->>P: the reading and its message, saved in one step
  E->>K: air.readings
  K->>E: new costs for every road, version 143
  E->>R: the costs
  E->>K: roads.costs, "143 is ready"
  K->>X: 143 is ready
  X->>R: load it beside the old one, check it
  X->>X: switch in one step, no request waits
```

An approved closure takes the same way, so routes change for everybody within seconds.

### Design

- **Four colours only:** `#7B9268`, `#9CB687`, `#F2F098` and `#FBF9CA`, with one very dark shade for words. A test fails if any other
  colour appears on the page, on the map or on the sign-in page.
- **Three kinds of buttons, by what they do.** You hold a button for what must not happen by mistake, such as sending an
  email. Letters turn into words on all others. A search opens for Start and Drop.
- **For every kind of user:** keyboard, screen reader, less movement if the system asks for it, and the panel moves to the
  bottom on a phone.

---

## The data: what is real, what we built, what we estimate

A route planner is only as honest as its numbers. So here is every one of them, in three groups. [docs/DATA.md](docs/DATA.md) has the
details of every source, and [docs/NUMBERS.md](docs/NUMBERS.md) lists every measured number with the command that produced it.

### 1. Real: measured by others, and checked by us

| Data | Source | How much | What we use it for |
|---|---|---|---|
| **Roads** | [OpenStreetMap](https://www.openstreetmap.org/copyright), through OSMnx | 32,352 junctions, 79,440 one-way segments, 129 traffic signals | Routes, distances, road types |
| **Private lanes and gates** | OpenStreetMap | about 17,700 segments in 1,860 campuses, tech parks, layouts and other private grounds | Starting and ending a trip at the real gate |
| **Places** | OpenStreetMap | 1,119 names | Search |
| **Air right now** | [OpenAQ](https://openaq.org), Hebbal station of the Karnataka State Pollution Control Board | Every hour | PM2.5 on the page and in the road costs |
| **Air since 2024** | [CPCB archive](https://github.com/Vonter/india-cpcb-aqi) | 23,704 usable hourly readings at Hebbal | The forecast, and the usual air by month and hour |
| **Air by road type** | [CSTEP and ILK Labs](https://cstep.in/wp-content/uploads/2025/07/CSTEP_RR_mobile_monitoring_final.pdf), measured while driving through Bengaluru | PM2.5, soot and ultrafine particles on three road types | How much the air differs between roads |
| **Crashes** | [Karnataka State Police](https://github.com/bhavitha-jayaprakash/Geospatial-Machine-Learning-Model-for-Karnataka-Road-Accident-Severity-2016-2023) reports, 2016 to 2023 | 301,761 reports, of which 840 injury crashes lie on our roads | Crash numbers for each route |
| **Traffic speed** | [TomTom Traffic Index 2025](https://www.tomtom.com/traffic-index/city/bengaluru) | City average 16.6 km/h, 13.9 in the rush hour | Setting our speeds |
| **Noise** | Two published studies: [Hebbal Junction](https://www.ijfmr.com/papers/2026/4/85964.pdf) and [three residential sites](https://czasopisma.pan.pl//Content/123483/PDF/aoa.2022.141644.pdf) | 84.5 dB(A), and 53 to 64 | Which road types count as noisy |
| **Weather** | [Open-Meteo](https://open-meteo.com) | Every hour since 2024 | The forecast |

**Every source had to pass a check first.** Some of what those checks found:

- **A clock that lied.** The air archive labels its times as UTC, but they are Indian time. Two separate tests show it: the hottest hour
  falls at 2 pm only if the times are left alone, and the readings line up with OpenAQ best without any shift (correlation 0.91). Trusting
  the label would have moved the evening rush to the middle of the night.
- **A thermometer that stopped.** Hebbal's has shown 19.9 °C day and night since June 2026, so the forecast takes its weather from Open-Meteo.
- **Crash counts that hold up.** Yearly counts for each police station match the official totals: 141 and 141 for Hebbal in 2019. One
  point that was reused for crashes on many roads is dropped.
- **Three sources that didn't pass, and aren't used:** a bus timetable where every bus drives 22 km/h all day, near-miss alerts from
  a single bus, and a black spot list whose coordinates rise in equal steps.

### 2. Built by us from that data

| What | How | Result |
|---|---|---|
| **The routing map** | Roads, lanes, gates and shapes packed into one file of plain numbers | 5.2 MB, loaded in 10 ms |
| **Road costs** | Minutes, PM2.5, soot, ultrafine particles, crashes and noise for every segment, in quiet, usual and jammed traffic | A new numbered version every hour, and within seconds of an approved closure |
| **Campus gates** | Lanes joined to the public road where they really meet it. A car may use them only to start or end a trip there, never as a shortcut | 1,860 places |
| **Usual air** | Hebbal's readings averaged by month and hour | 288 averages, from 63 to 93 readings each |
| **The PM2.5 forecast** | One XGBoost model for 1 to 12 hours ahead, trained on January 2024 to May 2026 | Tested on 43,079 later guesses |
| **Black spots** | Five or more serious crashes within 250 m in three years, the road ministry's definition, applied to the police reports | 8 places, four of them on Bellary Road |
| **Test sets for the AI** | 100 traffic notices and 50 questions, written and labelled by us before the first prompt. 10 notices retell real events, with links | 30 for building, 70 hidden. 10 and 40 for the questions |

### 3. Estimated by us, and how

Nobody measures noise and air on every street, so these numbers are worked out. Each one starts from a measurement.

| Estimate | How we get it | Starts from |
|---|---|---|
| **Minutes on a road** | Length ÷ speed for its type, plus 10 seconds at a signal. Usual speeds are 20.8, 14.9 and 10.7 km/h for major, arterial and residential roads, scaled so that the average trip matches the measured city average | OpenStreetMap, TomTom |
| **PM2.5 on a road** | Reading at Hebbal × the survey's factor for the road type × minutes | OpenAQ, CSTEP |
| **Exhaust fumes** | Minutes × the survey's factors for soot and ultrafine particles | CSTEP |
| **Noise** | Minutes on roads of 70 dB(A) or more: major and arterial roads. For arterial roads this is our assumption | The two noise studies |
| **Crash risk** | Crashes per km for the road type, corrected for how many crashes each police station puts on a map, then adjusted for the road itself | Police reports |
| **Traffic by hour** | Quiet, usual or jammed, from a table by hour and weekday that we chose | TomTom's morning and evening rush |
| **PM2.5 in the next hours** | The forecast above | CPCB, OpenAQ, Open-Meteo |

**How we keep estimates honest:**

- **Two published factors, and always the worse one.** For PM2.5 and for fumes we compute both and claim only what both agree on.
- **No claim under 5%.** A smaller difference could be chance, so it isn't mentioned.
- **PM2.5 and fumes are never blended into one number on the page.** You always see both.
- **Crash numbers are shown, but never choose a route.**
- **Old data says so.** After three hours without a new reading the page marks the air as older data.

---

## The four tags, explained

Every road has a cost, and A* finds the cheapest way. For a wish such as "quietest", the cost of a road is

```
cost = (1 − w) × minutes / T  +  w × noisy minutes / N
```

where `T` and `N` are the totals of the fastest route, and `w` is the strength of the wish. It starts at full strength. If that route takes
longer than your limit allows, the gap is halved up to three times to find the strongest wish that still fits.

| Tag | Looks for the least | Must beat the fastest route by |
|---|---|---|
| **Fastest** | Minutes at that hour | It is the baseline |
| **Shortest** | Kilometres | 2% |
| **Quietest** | Minutes on noisy roads | 5% |
| **Cleanest** | PM2.5 and exhaust fumes, counted equally. A route with 5% more PM2.5 can never win | 5% |

Each tag is on exactly one route. Two routes that share more than 80% of their roads are shown as one.

| Road type | OpenStreetMap | PM2.5 factor, two campaigns | Soot | Ultrafine particles | Noisy |
|---|---|---|---|---|---|
| Major | motorway, trunk, primary | 1.54 and 1.70 | 4.5 | 2.7 | yes |
| Arterial | secondary, tertiary | 1.29 and 1.45 | 2.0 | 1.6 | yes |
| Residential | residential, living street, unclassified | 1 | 1 | 1 | no |

### What each tag gives

400 random trips of 3 to 12 km in usual traffic, at most 20% longer than the fastest route. All gains are estimates.

| Tag | Has a route of its own | What it typically gives |
|---|---|---|
| **Quietest** | on 90% of trips | **27% less time on noisy roads** |
| **Cleanest** | on 44% of trips | **18% less exhaust fumes** and 2% less PM2.5 |
| **Shortest** | on 56% of trips | **6% fewer kilometres** |

92% of the trips get at least two different routes, and 40% get three or four.

**Proved before it was built.** Before the first service existed, a test asked whether truly different routes exist here at all. Its rules were
written down before it ran: at least 60% of trips between five known places must have a route that is under 30% longer, mostly on other
roads and clearly better at something. The result was 69% in quiet, 69% in usual and 94% in jammed traffic
([decisions.md, D6](docs/decisions.md)).

---

## From our map to your phone

Google Maps guides better than we ever could, so SaafRoute hands the trip over. The catch: a link to Google Maps can't carry a route. It
can only name points, and Google drives its own fastest way from one to the next.

So SaafRoute thinks like the app that will read the link:

1. It simulates a map app that prefers bigger roads, as Google does.
2. It tries places where your route leaves the fastest one, and drives each option with that simulated app.
3. It keeps the fewest stops, at most three, that save most of what you chose the route for. A fastest route needs none.
4. If we know that a road is closed and Google may not have heard yet, the stops lead around it. Where no stop can do that, the
   page warns you before you open the link.
5. The page says how many kilometres Google should show, for example "9.2 to 11.0 km", so you can see at a glance that it is the same trip.

Checked by hand on 23 December 2026: we opened the links of ten different trips, and every one showed the right trip, half of them within 8% of our own length.

We only open Google Maps by link. Its routes are never drawn, copied or stored here.

---

## The AI: it reads, rules check, a person decides

> *"ಜಕ್ಕೂರು ಮುಖ್ಯ ರಸ್ತೆ closed from 10 am for pipeline work"* becomes a proposal that a reviewer can approve in one press, and
> every route avoids the road seconds later. **The model never touches a road.**

```mermaid
sequenceDiagram
  actor V as Reviewer
  participant A as Notice reader
  participant L as Language model
  participant E as environment
  participant X as routing
  V->>A: pastes a traffic notice
  A->>A: rules first: no code in it, names something on our map
  A->>L: read this, fill in this form
  L-->>A: road, closed or slow, from when to when
  A->>E: find this road near that place
  A->>E: propose
  E->>E: fixed checks: road, length, times
  E-->>V: the notice, the road on the map, one decision
  V->>E: holds "Approve"
  E->>X: new road costs, through Kafka
  X-->>V: open pages get new routes by themselves
```

| Guarantee | How it is built |
|---|---|
| **The model can't act** | It fills in a form with fixed fields and gets no tools, no keys and no way to approve anything. Ordinary code does the rest. |
| **A stranger can't give it orders** | Text that holds code never reaches the model. A notice that asks for something, or carries a ready-made answer, stops there. |
| **A closed road needs a person** | Only a reviewer can close one. A slow road also counts for one hour if two different people report it. |
| **The same rules check everybody, reviewers too** | The road exists, the point lies on it, at most 1.5 km each way, over within 24 hours, at most 20 closed roads at a time. |
| **Every problem ends by itself** | A forgotten closure can't stay. A reviewer can also end it early. |
| **The agent has one small door** | Its own port with four calls: three to look, one to propose. Approving isn't behind it. |
| **It survives a crash** | LangGraph saves its progress in PostgreSQL after every step. A test kills it halfway: the next one asks the model nothing again and proposes exactly once. |
| **The assistant can't invent** | It turns your sentence into a trip form, and our code writes the answer from the routes that were really found. |

**Measured, on tests that the prompts never saw:**

| Test, run once | Result |
|---|---|
| 70 hidden notices: the right road | **47 of 48** |
| The right road when two have similar names | 7 of 7 |
| The right road in Kannada | 15 of 15 |
| A wrong road proposed | **0** |
| Traps stopped before the reviewer: hoaxes, other cities, planted answers | 21 of 22 |
| Questions to the model for 70 notices | 67 |
| 40 hidden questions to the trip assistant, 22 December 2026, the version before the four tags | **40 of 40** |

### The forecast

Average error in µg/m³ at Hebbal, June to 16 December 2026, months that the model never saw:

| Hours ahead | Our model | "Same as now" | "Same hour yesterday" | Usual for month and hour |
|---|---|---|---|---|
| 3 | **5.9** | 7.6 | 9.2 | 10.7 |
| 6 | **7.0** | 9.9 | 9.2 | 10.7 |
| 12 | **7.9** | 9.8 | 9.1 | 10.7 |

![Forecast error by hours ahead](docs/images/forecast_error.png)

The same function prepares the inputs for training and for the running service, so the two can't drift apart. Training twice gives exactly
the same model.

### Use it from an AI app

While `./start.sh` runs, any app that speaks MCP can plan trips here. For Claude Code, from this folder:

```bash
claude mcp add saafroute -e PYTHONPATH="$PWD" -- "$PWD/.venv/bin/python" -m services.agents.mcp_server
```

It gets four read-only tools: `plan_routes`, `best_departure_time`, `list_incidents` and `explain_route`. They use the same public API as any visitor.

---

## Engineering highlights

| Highlight | How it works |
|---|---|
| **An answer key for the search** | On every push, A* must give exactly the same cost as Dijkstra on 1,000 random trips with random weights, closed roads and private lanes. Dijkstra itself is checked against Bellman-Ford. And to prove that the test would notice a mistake, one test breaks A* on purpose and expects worse routes. |
| **Fast because it is simple** | The road map is a handful of arrays. One search takes about 0.6 ms, and used lists go back into a pool, so a whole request with up to four routes needs only 0.3 MB of new memory. |
| **Costs change, requests don't notice** | New costs are loaded beside the old ones, checked, and swapped in with one atomic step. A request that has started finishes on the version it began with. A test does this under load with the race detector on. |
| **No message gets lost, none counts twice** | A reading and the message about it are saved in one database transaction (an outbox). Every consumer remembers what it has done, so a repeated message changes nothing. |
| **Something stops, routes go on** | If the environment service, Kafka, PostgreSQL or Redis stops, routes still work with the last known costs. If one copy of routing stops halfway, the request goes to another, because finding a route changes nothing. |
| **One bad notice can't do harm** | The agent runs with its own database user, its own port and a proposal as its only power. Network rules in the Helm chart block every other call, and three test programs try the forbidden ones. |
| **Known failures, written down** | Breaking things on purpose found real bugs, such as a worker that hung when two stop signals came at once. Each one is described in [decisions.md, D30](docs/decisions.md) and has a test. |
| **Every choice has a reason on file** | 44 short notes in [docs/decisions.md](docs/decisions.md) say why it is built this way, what else was tried, and what each choice costs. |

---

## Testing and quality

| Check | Result |
|---|---|
| Go tests with the race detector | 43 passing |
| Python tests, on a real PostgreSQL and a real Kafka in CI | 277 passing |
| Web tests | 56 passing |
| End to end: real sign-ins, two people, two different recommendations, a closure from notice to new routes | 10 of 10 |
| A* against Dijkstra, random trips, weights and closures | **1,000 of 1,000** |
| Dijkstra against Bellman-Ford | 300 of 300 |
| Load: 200 full searches a second, k6 on the same laptop | **p95 22 ms** |
| The most it can do on that laptop | about 400 full searches a second |
| Failed requests in three load runs together | **0 of 39,407** |
| Kubernetes files, checked against the official schemas | 61 of 61 valid |

```bash
./start.sh test
```
```bash
./start.sh load
```

On every push, GitHub Actions runs the Go, Python and web tests, checks formatting, types and the Kubernetes files, and builds all five
images. The end-to-end and load tests run on a laptop, where the whole system is up.

---

## Observability

- **One number joins everything.** The request number in an answer and in the logs is also the trace number in Grafana, so any slow
  request can be opened step by step.
- **A dashboard with 13 panels,** loaded from files: requests, failures, p95 for each step of a search, the age of the air reading, how long news
  takes from Kafka to use, and the cost version of every copy of routing.
- **Watching never gets in the way.** If Prometheus or Jaeger is gone, the services carry on.

## Privacy and security

- **Trips are never stored.** Statistics hold an area of about one kilometre and no person.
- **Your address stays in Keycloak.** The services know you by a number.
- **No place, person or email address in any log or trace.** A test reads the logs to make sure.
- **Only the gateway sees your token.** It checks the signature, issuer, audience, age and kind, then removes it. Tokens last five minutes.
- **The email can't be used for spam.** The request holds a start and a drop, never an address or a link. The server finds the route again and writes to
  your own address, at most five times an hour.
- **Each service has its own database user** and can't read another one's tables.
- **The database page can only look.** It has a database user of its own that can't change a row, can't see passwords, and exists only on a laptop.

---

## API reference

Base address `http://localhost:8000`. JSON in and out. Every answer carries an `X-Request-ID`.

```bash
curl -s http://localhost:8000/api/routes -H "Content-Type: application/json" -d '{
  "start": {"lat": 13.1007, "lon": 77.5964},
  "end": {"lat": 13.0484, "lon": 77.6207},
  "priorities": {"ranking": ["quietest", "cleanest", "shortest", "fastest"], "limit": 0.2}
}'
```

A real answer, shortened to the first route:

```json
{
  "routes": [
    {
      "tags": ["quietest"],
      "minutes": 17.1,
      "km": 9.0,
      "via": "Yelahanka Road and Manyata Gate 4 Road",
      "reason": "2 min longer than the fastest and 1.7 km shorter, with about 40% less time on noisy roads and 6% less PM2.5 (estimated).",
      "change": {"time": 0.1632, "noise": -0.3953, "pm25": -0.065, "fumes": -0.2922, "crashes": -0.6962},
      "stops": [{"lat": 13.064609, "lon": 77.608252}, {"lat": 13.059818, "lon": 77.611044}],
      "expect": "Google Maps should show 9.0 to 10.8 km, with 2 stops that keep you near this route. Just drive past them."
    }
  ],
  "summary": "This is the quietest route within 20% extra time.",
  "traffic": "quiet",
  "data": {"pm25": 60.0, "pm25_time": "2026-12-22T23:30:00+05:30", "old": false}
}
```

<details>
<summary>All 18 endpoints and who may call them</summary>

Each person may make 60 requests a minute. No token is `401`, the wrong role `403`, too many requests `429`.

| Endpoint | Who | What it does |
|---|---|---|
| `POST /api/routes` | anyone | Up to four routes for `start` and `end`, with your saved order or the `priorities` in the request |
| `GET /api/places?q=` | anyone | Up to 8 places. Without a text, some that people here know |
| `GET /api/best-time` | anyone | The next hours with PM2.5, traffic and the best one to leave |
| `GET /api/incidents` | anyone | Road problems that count right now |
| `GET /api/me/preferences` | signed in | Your name, order and limit |
| `PUT /api/me/preferences` | signed in | Save them |
| `POST /api/me/send-route` | signed in | Email a route to yourself, 5 an hour |
| `POST /api/reports` | signed in | Report a problem on a road, 10 an hour |
| `POST /api/assistant` | signed in | Ask the trip assistant, 20 an hour |
| `GET /api/incidents/waiting` | reviewer | Reports and proposals that wait for a decision |
| `POST /api/incidents/{id}/approve` | reviewer | Approve one, with changes if needed |
| `POST /api/incidents/{id}/reject` | reviewer | Reject one |
| `POST /api/incidents/{id}/end` | reviewer | End one early |
| `POST /api/notices` | reviewer | Hand a notice to the notice reader, 20 an hour |
| `GET /api/notices` | reviewer | What became of the newest notices |
| `GET /api/config` | anyone | Where the page signs people in |
| `GET /api/ready` | anyone | Can it answer right now? |
| `GET /api/alive` | anyone | Is the program itself running? |
</details>

---

## Repository layout

<details>
<summary>Folders and what is in them</summary>

```
SaafRoute/
├── start.sh                 one command for everything
├── services/
│   ├── gateway/             Go: sign-in checks, limits, the public API, serves the page
│   ├── routing/             Go: road map, Dijkstra and A*, the four tags, stops for the phone, live cost updates
│   ├── recommendation/      Python: each person's order, reasons, links, email
│   ├── environment/         Python: map building, air, noise, crashes, road costs, places, problems, forecast
│   ├── agents/              Python: notice reader, trip assistant, MCP server
│   └── shared/              Kafka messages and tracing, used by all
├── web/                     React + TypeScript + MapLibre
├── proto/                   the gRPC contract between recommendation and routing
├── ml/                      trains the PM2.5 forecast, with its model and error numbers
├── notebooks/               road check, air data check, the four tags, the forecast
├── prototype/               the go or no-go test from before the first service
├── data/                    test notices, questions and trips, all written for this project
├── deploy/                  Compose, Keycloak and its look, monitoring, Helm chart, kind scripts
├── load/                    k6 tests and their raw results
├── tests/                   end to end, failure tests, scoring of the AI
└── docs/                    data sources, measured numbers, decisions
```
</details>

## Credits

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Map tiles by [OpenFreeMap](https://openfreemap.org). Air readings from
OpenAQ, CPCB and the Karnataka State Pollution Control Board. Air by road type from CSTEP and ILK Labs. Crash reports from Karnataka State Police. City speeds
from TomTom. Weather by [Open-Meteo.com](https://open-meteo.com) (CC BY 4.0). The code is under the [MIT licence](LICENSE).

---

## Scope for improvement

What SaafRoute doesn't do yet, and what would make it better:

- **Speeds are averages, not live traffic.** They match the city's measured average, but no single road has been timed. Recorded drives
  would improve every number that depends on minutes.
- **PM2.5 hardly differs between nearby roads.** Most of it drifts in from elsewhere, so the cleanest route typically saves 18% of the exhaust
  fumes but only 2% of the PM2.5. The first version of our go or no-go test looked at PM2.5 alone, and no trip passed it.
- **One air station for the whole area.** Hebbal's reading scales every road alike. It changes how much you breathe on the page, but not
  which route is cleaner. CSTEP's readings for each stretch of road have been asked for.
- **Noise is known by road type only.** A noise model with buildings would tell two streets of the same type apart.
- **Crash locations are patchy.** Yelahanka's police wrote down the position of 6% of its injury crashes, Hebbal's of 12%. That is why crash numbers
  never choose a route.
- **Turn restrictions aren't used yet,** and only 129 signals are on the map.
- **Google has the last word.** It may take other roads between our stops. On the ten trips that we checked by hand, its way was up to 22% longer than
  ours, and in about one of seven detours around a closed road no stop can hold it. The page says so in both cases.
- **The AI was tested on our own examples.** Real notices will be messier. The assistant's hidden test is from before it learned the four tags, so
  it deserves a new one. The free plan of the model provider allows 100 questions a day for each model.
- **The forecast can't see sudden peaks,** and one hour ahead "same as now" is still slightly better (3.9 against 4.1 µg/m³).
- **Kubernetes comes next.** The chart, the network rules and the failure tests are written and checked, and rehearsed on a laptop. The Grafana
  picture above is from such a rehearsal, with small stand-ins for Kafka and Redis. The first full run in a cluster is still to come, and so is a
  public server with stricter password rules.
- **One part of one city,** from Hebbal to Yelahanka. A new area needs its own map box, station and speeds, and the code is built for that.
