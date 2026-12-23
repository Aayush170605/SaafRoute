<p align="center">
  <img src="web/public/icon.svg" width="76" alt="SaafRoute logo">
</p>

<h1 align="center">SaafRoute</h1>

<p align="center">
  <b>Every map knows the fastest way. SaafRoute knows what matters to you.</b><br>
  It finds the fastest, shortest, quietest and cleanest way across North Bengaluru, puts yours on top, and tells you why.
</p>

<p align="center">
  <img alt="Go 1.27" src="https://img.shields.io/badge/Go-1.27-7B9268">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-7B9268">
  <img alt="React 19" src="https://img.shields.io/badge/React-19-7B9268">
  <img alt="TypeScript 7" src="https://img.shields.io/badge/TypeScript-7-7B9268">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-7B9268">
  <img alt="Kafka 4" src="https://img.shields.io/badge/Kafka-4-7B9268">
  <img alt="Docker Compose" src="https://img.shields.io/badge/Docker-Compose-7B9268">
  <br>
  <img alt="386 tests passing" src="https://img.shields.io/badge/tests-386%20passing-9CB687">
  <img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-9CB687">
</p>

<p align="center">
  <img src="docs/screenshots/demo.gif" width="100%" alt="A tour of SaafRoute: the welcome text appears, a person puts four words in order, gets four routes, and a second person gets another route on top for the same trip">
</p>

<table>
  <tr>
    <td align="center" width="20%"><b>Up to 4 routes</b><br><sub>for every trip, each with a reason</sub></td>
    <td align="center" width="20%"><b>27% less</b><br><sub>time on noisy roads, typical for the quietest route (our estimate)</sub></td>
    <td align="center" width="20%"><b>47 of 48</b><br><sub>roads found by our AI in a test that it had never seen</sub></td>
    <td align="center" width="20%"><b>0 of 39,407</b><br><sub>requests failed when we tested it under heavy use</sub></td>
    <td align="center" width="20%"><b>386</b><br><sub>automatic tests, and all of them pass</sub></td>
  </tr>
</table>

*Saaf* (साफ़) is Hindi for clean.

---

## Contents

- [The problem](#the-problem)
- [The idea](#the-idea)
- [What SaafRoute does](#what-saafroute-does)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [Tech stack](#tech-stack)
- [How it works](#how-it-works)
- [The data: what is real, what we estimate](#the-data-what-is-real-what-we-estimate)
- [The four routes](#the-four-routes)
- [From our map to your phone](#from-our-map-to-your-phone)
- [The AI: it reads, a person decides](#the-ai-it-reads-a-person-decides)
- [What we are proud of](#what-we-are-proud-of)
- [Tests](#tests)
- [Privacy](#privacy)
- [For developers](#for-developers)
- [Credits](#credits)
- [Scope for improvement](#scope-for-improvement)

---

## The problem

Most maps answer one question: which way is the fastest?

But if you drive the same way every day, other things matter too. The main roads here are much louder than the small streets,
and they have about 4.5 times as much soot (the black dust from engines) in the air. You can't see that on a map that only
compares minutes.

## The idea

- **You choose what matters.** Put four words in your own order: fastest, shortest, quietest, cleanest.
- **Your first word goes on top.** So two people can get two different routes for the same trip.
- **You always get the reason.** For example: *"3 min longer than the fastest and 1.5 km shorter, with about 43% less time on
  noisy roads and 28% less exhaust fumes (estimated)."*
- **You set the limit.** A route may take at most 10%, 20% or 30% longer than the fastest one.
- **We are open about our numbers.** When a number is an estimate, we say so.

## What SaafRoute does

| Part | What you get |
|---|---|
| **Plan a trip** | Search for a place, pick one from the list, or tap the map. You get up to four routes with minutes, kilometres and a reason. |
| **A clear map** | Flags for Start and Drop, a name on every route, and arrows that show the way. |
| **Real gates** | If you start inside a campus or a tech park, the route leaves through its real gate. |
| **On your phone** | Open the route in Google Maps, scan a QR code, or email it to yourself. |
| **Air** | The newest air reading, and the best hour to leave. |
| **Road problems** | Tap a road to report that it is closed or slow. Once it is approved, everybody gets new routes within seconds. |
| **Notice reader** | Paste a traffic notice in English or Kannada. The AI finds the road, and a person decides. |
| **Trip assistant** | Write *"Jakkur to Hebbal, clean air, at most 10% longer"*, and the trip is filled in for you. |
| **Your account** | An email address, a password and three short questions. Then your order is saved. |

---

## Screenshots

<table>
  <tr>
    <td width="78%"><img src="docs/screenshots/planner.jpg" alt="Four routes for one trip on the map, the quietest one on top with its reason"></td>
    <td width="22%"><img src="docs/screenshots/phone-routes.jpg" alt="The same trip on a phone"></td>
  </tr>
  <tr>
    <td><b>One trip, four routes.</b> The dark one is your route. The others are one tap away.</td>
    <td><b>The same on a phone.</b></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/welcome.jpg" alt="Welcome page"></td>
    <td width="50%"><img src="docs/screenshots/questions.jpg" alt="Putting the four words in order"></td>
  </tr>
  <tr>
    <td><b>Welcome.</b> Random letters turn into what SaafRoute is and why we built it.</td>
    <td><b>Three questions.</b> Your name, what matters most to you, and how much longer a route may take.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/places.jpg" alt="The search box opens into a list of known places"></td>
    <td width="50%"><img src="docs/screenshots/numbers.jpg" alt="A route with its QR code and all its numbers"></td>
  </tr>
  <tr>
    <td><b>Start and Drop.</b> Pick a known place, search for one, or point at the map.</td>
    <td><b>On to the phone.</b> Scan the code, and the route opens in Google Maps.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/screenshots/assistant.jpg" alt="The trip assistant"></td>
    <td width="50%"><img src="docs/screenshots/review.jpg" alt="A person checks what the AI found in a traffic notice"></td>
  </tr>
  <tr>
    <td><b>Trip assistant.</b> It repeats what it understood, so a mistake is easy to see.</td>
    <td><b>Review.</b> A person sees what the AI found, and says yes or no.</td>
  </tr>
</table>

<sub>Maps in the pictures: OpenFreeMap, © OpenMapTiles, data from OpenStreetMap.</sub>

### Behind the scenes

<p align="center"><img src="docs/screenshots/grafana.jpg" width="100%" alt="Our dashboard with 50 requests a second and no failed request"></p>

**Our dashboard.** It shows whether everything is healthy. Here, 50 route searches come in every second, and none of them fails.
(*p95* on the picture means that 95 of 100 searches were faster than this.)

<p align="center"><img src="docs/screenshots/trace.jpg" width="100%" alt="One search, step by step, with the time that each step took"></p>

**One search, step by step.** If something is slow, this shows us where. This search took 13 milliseconds.

---

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (open it first), Go 1.27, Node.js 22 and Python 3.12.
On a Mac, `brew install go node python@3.12` gets you the last three.

```bash
git clone https://github.com/Aayush170605/SaafRoute.git
```
```bash
cd SaafRoute
```
```bash
./start.sh
```

That is all. It sets everything up, starts the app and opens your browser. The first time takes a few minutes. Control+C stops it.

### Open it

| What | Address | Sign in with |
|---|---|---|
| **SaafRoute** | http://localhost:8000 | A new account. Any email address and password will do, and both stay on your computer |
| **With a demo account** | http://localhost:8000 | `ravi@example.com`, `asha@example.com` or `reviewer@example.com`. Password: `local-only-demo` |
| **Emails from the app** | http://localhost:8126 | Nothing |
| **Dashboard** | http://localhost:3300 | Nothing |
| **Database, only to look at** | http://localhost:8000/database | `admin` and `local-only` |
| **Accounts** | http://localhost:8180 | The same as for the database |

**Do you want live air and the AI, too?** Put these two free keys into the file `.env` and start again. Everything else works without
them.

| Key | What it is for | Where to get it |
|---|---|---|
| `OPENAQ_API_KEY` | The air right now, and the air forecast | [OpenAQ](https://explore.openaq.org/register) |
| `GROQ_API_KEY` | The notice reader and the trip assistant | [Groq](https://console.groq.com/keys) |

<details>
<summary>More settings and commands</summary>

`start.sh` makes the file `.env` for you. These settings are optional:

| Setting | What it does |
|---|---|
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Your own login for the database page and the accounts page |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Adds "Sign in with Google" |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Sends real emails |
| `MODEL_PROVIDER` | With `ollama`, the AI runs on your own computer |

| Command | What it does |
|---|---|
| `./start.sh test` | Runs the tests |
| `./start.sh load` | Tests how many searches your computer can do in a second (needs `brew install k6`) |
| `./start.sh fresh` | Downloads the road map again, then starts |
| `NO_DOCKER=1 ./start.sh` | Starts without Docker. You can plan trips, but not sign in |
</details>

---

## Tech stack

| Part | Built with | What it does here |
|---|---|---|
| **Web page** | React, TypeScript, MapLibre | The map and everything that you can tap |
| **Route search** | Go | Keeps the whole road map in memory, so routes come back fast |
| **Front door** | Go | Checks who is asking, then passes the question on |
| **Road numbers, reasons, emails** | Python, FastAPI | Works out the numbers for every road and writes the reasons |
| **Database** | PostgreSQL with PostGIS | Saves your order, the reports and the air readings. PostGIS lets it answer "which road is nearest?" |
| **Messages** | Kafka | When the air changes or a road closes, Kafka tells the other parts |
| **Fast memory** | Redis | Holds the newest numbers for every road |
| **Sign-in** | Keycloak | Looks after accounts and passwords |
| **AI** | LangGraph, Groq | Reads traffic notices and your questions |
| **Link to AI apps** | MCP | Lets apps such as Claude ask SaafRoute for a route |
| **Air forecast** | XGBoost | Guesses the air for the next 12 hours |
| **Dashboard** | Grafana, Prometheus | Shows whether everything is healthy |
| **Tests** | GitHub Actions | Runs the tests after every push |
| **Start** | Docker | Starts everything with one command |

---

## How it works

SaafRoute is made of five small programs, called services. Each one has one job.

```mermaid
flowchart LR
  U["You"] --> G["<b>Gateway</b><br/>the front door"]
  G --> R["<b>Recommendation</b><br/>knows your order"]
  R --> X["<b>Routing</b><br/>finds the routes"]
  G --> A["<b>Agents</b><br/>the AI"]
  A --> E["<b>Environment</b><br/>knows air, noise<br/>and closed roads"]
  E --> X
  classDef ours fill:#9CB687,stroke:#1B2016,color:#1B2016
  classDef you fill:#F2F098,stroke:#1B2016,color:#1B2016
  class G,R,X,A,E ours
  class U you
```

| Service | Written in | Its job |
|---|---|---|
| **gateway** | Go | The front door. It checks who is asking and passes the question on |
| **routing** | Go | Knows the road map and finds the routes |
| **recommendation** | Python | Knows your order, puts your route on top and writes the reasons |
| **environment** | Python | Knows the air, the noise and the road problems |
| **agents** | Python | The AI. It reads traffic notices and your questions |

**Why five and not one?** Each part can be changed, tested and restarted alone. And if the air data or the database stops, you still
get routes. They use the last numbers that we have, and the page says that the data is older.

### How a trip becomes four routes

```mermaid
flowchart LR
  A["You pick<br/>Start and Drop"] --> B["We find up to<br/>four routes"] --> C["Your route<br/>goes on top"] --> D["We tell you<br/>why"] --> E["Google Maps<br/>guides you"]
  classDef ours fill:#9CB687,stroke:#1B2016,color:#1B2016
  classDef you fill:#F2F098,stroke:#1B2016,color:#1B2016
  class B,C,D ours
  class A,E you
```

### How new air data reaches your route

```mermaid
flowchart LR
  A["Air sensor<br/>at Hebbal"] -->|every hour| B["We work out new<br/>numbers for every road"] --> C["Your next route<br/>uses them"]
  classDef ours fill:#9CB687,stroke:#1B2016,color:#1B2016
  classDef you fill:#F2F098,stroke:#1B2016,color:#1B2016
  class B,C ours
  class A you
```

A closed road takes the same way. So everybody gets new routes within seconds, and nobody has to restart anything.

### Design

- **Four calm colours,** and one dark one for the words.
- **You hold a button** for the things that must not happen by mistake, such as sending an email.
- **For everybody:** it works with a keyboard, with a screen reader and on a phone.

---

## The data: what is real, what we estimate

Some of our numbers are measured, and some are estimates. You should always know which is which.

### Real: measured by others

| Data | Where it comes from | What we use it for |
|---|---|---|
| **Roads, gates and places** | [OpenStreetMap](https://www.openstreetmap.org/copyright) | The map, the routes and the search |
| **Air right now** | [OpenAQ](https://openaq.org), from the station at Hebbal | The air on the page |
| **Air since 2024** | [CPCB archive](https://github.com/Vonter/india-cpcb-aqi) | The air forecast |
| **Air on different roads** | [CSTEP and ILK Labs](https://cstep.in/wp-content/uploads/2025/07/CSTEP_RR_mobile_monitoring_final.pdf), who drove through Bengaluru with sensors | How much dirtier the main roads are |
| **Noise** | Two studies, one at [Hebbal Junction](https://www.ijfmr.com/papers/2026/4/85964.pdf) and one in [quiet streets](https://czasopisma.pan.pl//Content/123483/PDF/aoa.2022.141644.pdf) | Which roads count as noisy |
| **Traffic speed** | [TomTom](https://www.tomtom.com/traffic-index/city/bengaluru), the average for the city | How long a road takes |
| **Crashes** | [Karnataka State Police](https://github.com/bhavitha-jayaprakash/Geospatial-Machine-Learning-Model-for-Karnataka-Road-Accident-Severity-2016-2023), 2016 to 2023 | Crash numbers for each route |
| **Weather** | [Open-Meteo](https://open-meteo.com) | The air forecast |

**We checked every source before we used it.** One had the wrong time zone on its label, and we corrected that. Three others didn't look
right, so we left them out. The details are in [docs/DATA.md](docs/DATA.md).

### Estimated by us

Nobody measures noise and air on every single street. So we work these numbers out from the real data above.

| Estimate | How we get it |
|---|---|
| **Minutes** | The length of the road, and the usual speed on that kind of road |
| **Fine dust (PM2.5)** | The reading at Hebbal, how dirty that kind of road is, and the minutes that you spend on it |
| **Exhaust fumes** | How dirty that kind of road is, and the minutes that you spend on it |
| **Noise** | The minutes that you spend on main and medium roads |
| **The air in the next hours** | Our own small forecast |

**How we stay fair:**

- We don't mention a difference below 5%. It could be chance.
- We always show fine dust and exhaust fumes apart.
- If the last air reading is more than three hours old, the page says so.
- We only show the crash numbers. They never choose a route.

---

## The four routes

| Name | What it has |
|---|---|
| **Fastest** | The fewest minutes |
| **Shortest** | The fewest kilometres |
| **Quietest** | The least time on noisy roads |
| **Cleanest** | The least fine dust and exhaust fumes |

**A route has to earn its name.** The quietest route, for example, needs at least 5% less time on noisy roads than the fastest one. If
there is no such route, the page tells you.

### What you gain

We tried 400 random trips. Compared with the fastest route, this is what you usually gain. All three are our estimates.

| Route | What you gain |
|---|---|
| **Quietest** | **27% less time on noisy roads** |
| **Cleanest** | **18% less exhaust fumes** |
| **Shortest** | **6% fewer kilometres** |

On 9 of 10 trips you can choose between at least two different routes.

**We checked the idea first.** Before we built the app, we tested whether better routes exist here at all. We wanted to see one on 60% of
our test trips, and we found one on 69%.

---

## From our map to your phone

Google Maps is very good at guiding you, so we let it do that part.

There is one problem. A link to Google Maps can't hold a whole route, only a few points. So SaafRoute picks up to three stops on the
way, and they keep Google near your route. The page also tells you how many kilometres Google should show. That way you can see that
it is the same trip.

We opened the links of ten trips by hand. All ten showed the right trip.

We only open Google Maps with a link. We never copy or save its routes.

---

## The AI: it reads, a person decides

```mermaid
flowchart LR
  A["Traffic<br/>notice"] --> B["The AI fills<br/>in a form"] --> C["Fixed rules<br/>check the form"] --> D["A person says<br/>yes or no"] --> E["Everybody gets<br/>new routes"]
  classDef ours fill:#9CB687,stroke:#1B2016,color:#1B2016
  classDef you fill:#F2F098,stroke:#1B2016,color:#1B2016
  class B,C,E ours
  class A,D you
```

- **The AI only fills in a form.** It can't close a road.
- **Fixed rules check the form.** Is this a real road? Does the problem end within 24 hours?
- **A person decides.** Only a reviewer can close a road.
- **Nothing is forgotten.** Every problem ends by itself.
- **The trip assistant can't make up a route.** The AI only reads your question. The answer comes from our own route search.

### Does it work?

We tested the AI with examples that it had never seen before:

| Test | Result |
|---|---|
| The right road in a traffic notice | **47 of 48** |
| The right road in a Kannada notice | 15 of 15 |
| A wrong road suggested | **0** |
| Fake notices and other traps stopped | 21 of 22 |
| Questions that the trip assistant understood | **40 of 40** |

### The air forecast

A small model guesses the air for the next 12 hours, so the page can tell you the best hour to leave. The picture shows how far off the
guesses are. Lower is better, and the blue line is ours.

![How far off the guesses are, for 1 to 12 hours ahead. Our model is the lowest line from 2 hours on](docs/images/forecast_error.png)

---

## What we are proud of

| What | In short |
|---|---|
| **The routes are right** | We compared our route search with a second, slower method on 1,000 random trips. Both agreed every time. |
| **It is fast** | One laptop can do about 400 route searches a second. |
| **It keeps going** | If the air data or the database stops, you still get routes. |
| **It updates itself** | New air data or a closed road reaches the routes without a restart. |
| **It explains itself** | Every route comes with a reason, and every estimate is called one. |
| **The AI stays under control** | It can only suggest. Rules check it, and a person decides. |

---

## Tests

| What we test | Result |
|---|---|
| The parts: Go, Python and the web page | 376 tests, all pass |
| The whole app, with real sign-ins | 10 tests, all pass |
| Our route search against a second method | The same on 1,000 of 1,000 trips |
| Heavy use | 0 of 39,407 requests failed |

```bash
./start.sh test
```

After every push, GitHub runs the 376 tests of the parts again. All measured numbers are in [docs/NUMBERS.md](docs/NUMBERS.md).

## Privacy

- **We don't save your trips.** We only keep rough numbers: an area about one kilometre wide, and no person.
- **Our code never sees your password.** Keycloak, a well-known sign-in program, looks after it.
- **No people, places or email addresses in our logs.** A test makes sure of that.
- **Emails only go to you.** The app can't send a route to anybody else.
- **Each service only sees its own data.**

---

## For developers

<details>
<summary>Folders and what is in them</summary>

```
SaafRoute/
├── start.sh                 starts everything
├── services/
│   ├── gateway/             the front door (Go)
│   ├── routing/             finds the routes (Go)
│   ├── recommendation/      your order, the reasons, the email (Python)
│   ├── environment/         air, noise, road problems, places (Python)
│   ├── agents/              the AI (Python)
│   └── shared/              small helpers that all of them use
├── web/                     the web page (React)
├── ml/                      the air forecast
├── notebooks/               our first looks at the data
├── prototype/               the first test: do better routes exist here?
├── data/                    test examples for the AI
├── proto/                   how recommendation talks to routing
├── deploy/                  files for Docker and Kubernetes
├── load/                    the tests for heavy use
├── tests/                   the tests for the whole app
└── docs/                    sources, measured numbers, decisions
```
</details>

<details>
<summary>Ask for a route from your own program</summary>

```bash
curl -s http://localhost:8000/api/routes -H "Content-Type: application/json" -d '{
  "start": {"lat": 13.1007, "lon": 77.5964},
  "end": {"lat": 13.0484, "lon": 77.6207},
  "priorities": {"ranking": ["quietest", "cleanest", "shortest", "fastest"], "limit": 0.2}
}'
```

The answer, shortened to the first route:

```json
{
  "routes": [
    {
      "tags": ["quietest"],
      "minutes": 17.1,
      "km": 9.0,
      "via": "Yelahanka Road and Manyata Gate 4 Road",
      "reason": "2 min longer than the fastest and 1.7 km shorter, with about 40% less time on noisy roads and 6% less PM2.5 (estimated)."
    }
  ],
  "summary": "This is the quietest route within 20% extra time."
}
```

| Address | What it does |
|---|---|
| `POST /api/routes` | Up to four routes for a start and an end |
| `GET /api/places?q=` | Searches for a place |
| `GET /api/best-time` | The best hour to leave |
| `GET /api/incidents` | Road problems right now |
| `POST /api/reports` | Reports a closed or slow road |
| `POST /api/assistant` | Asks the trip assistant |
</details>

<details>
<summary>Ask for a route from Claude Code</summary>

While `./start.sh` runs, in this folder:

```bash
claude mcp add saafroute -e PYTHONPATH="$PWD" -- "$PWD/.venv/bin/python" -m services.agents.mcp_server
```
</details>

## Credits

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL. Map tiles by [OpenFreeMap](https://openfreemap.org). Air readings from
OpenAQ, CPCB and the Karnataka State Pollution Control Board. Air by road type from CSTEP and ILK Labs. Crash reports from Karnataka State Police. City speeds
from TomTom. Weather by [Open-Meteo.com](https://open-meteo.com) (CC BY 4.0). The code is under the [MIT licence](LICENSE).

---

## Scope for improvement

What SaafRoute can't do yet, and what would make it better:

- **No live traffic.** The minutes come from average speeds in the city. Recorded drives would make them better.
- **Fine dust is almost the same on all roads.** Most of it drifts in from far away. So the cleanest route usually saves 18% of the exhaust
  fumes, but only 2% of the fine dust.
- **Only one air station.** We use the one at Hebbal for the whole area. More stations would help.
- **Noise is known by the kind of road only.** One main junction and three quiet streets were measured. That medium roads are noisy, too, is our
  assumption.
- **Few crashes have an exact place.** That is why crash numbers never choose a route.
- **Some traffic rules are missing.** We don't know yet where you may not turn right, for example.
- **Google has the last word.** It may take other roads between our stops. In our ten checks its way was up to 22% longer than ours. And
  some closed roads can't be avoided with a link. The page tells you both.
- **We wrote most of the AI's test examples ourselves.** Real notices will be messier. The trip assistant was tested before we added the four
  names, so it needs a new test. And the free AI plan allows only 100 questions a day for each model.
- **The air forecast misses sudden peaks.** And for the next hour, "the same as now" is still a slightly better guess.
- **Kubernetes and a public website come next.** The files for Kubernetes are ready, but the app hasn't run there yet. The dashboard picture is
  from a rehearsal on a laptop, with small stand-ins for Kafka and Redis. A public website also needs stricter password rules.
- **One part of one city.** SaafRoute knows the area from Hebbal to Yelahanka. Other areas can be added with their own map and data.
