# Decisions

Short notes on choices that someone could reasonably question. On 21 Dec 2026 Aayush asked Claude to make
the Phase 1 choices. Any of them can still be changed.

## D1. The map's north edge is 13.15, not 13.13
MAHE is at latitude 13.1305, just outside the planned box, and it is in two of the five test trips.
With the old edge, roads north of it were cut off and MAHE to French Treaty took 26.9 minutes instead
of 15.0. The box is now latitude 13.02 to 13.15, longitude 77.54 to 77.66.
To repeat the comparison, set `BOX` back to 13.13 in notebook 01 and delete `data/raw/roads_raw.graphml`.

## D2. Matching OpenStreetMap tags to the survey's road types
Major: motorway, trunk, primary. Arterial: secondary, tertiary. Residential: residential,
living_street, unclassified. Ramps ("_link") follow their parent road.

*What if primary roads count as arterial?* Over 100 random trips, the share that qualify on air moves
from 34% to 31%, and the share with a PM2.5 cut of 5% or more from 15% to 8%. The conclusion doesn't
change, but the size of the benefit does.

## D3. How the Phase 1 test picks and judges the second route
- Route 2 is the fastest route when each minute on a major road counts as three. Anything from 2 to 10
  gives the same routes for the five trips.
- "Cleaner" means less PM2.5 under both Factor A and Factor B.
- There is no crash or noise data yet, so "less time on major roads" stands in for both. It is reported
  separately because it is an assumption.

## D4. A route beside the first one isn't a different route
Mall of Asia to Galleria passes the "shares less than 70%" rule, but all of route 2 is within 50 m of
route 1: it is the service road beside the highway. So we also require less than 70% of route 2 to lie
within 50 m of route 1.

The prototype also gives a smaller road the major road's air and noise when most of it lies within 50 m
of that major road. CP-09 and CP-11 should do the same.

## D5. Raw road data is saved once
OpenStreetMap changes daily and its servers are sometimes full (they were on 21 Dec 2026). The notebook
downloads once to `data/raw/roads_raw.graphml`, so results repeat. That download came from the
maps.mail.ru Overpass mirror, which had same-day data.

## D6. Rules for the second go or no-go test
**Written on 21 Dec 2026 at 14:07, before running it.** Aayush asked Claude to make these choices.

The plan allows one repeat. To keep it fair, nothing below may change after the result is seen.

**Trips.** The five places the plan itself names: Hebbal, Yelahanka, Jakkur, Thanisandra and Manyata Tech
Park, at their OpenStreetMap positions. Every pair, in both directions, leaving out pairs under 3 km apart
in a straight line.

**A trip qualifies** if at least one other route:
1. takes under 30% longer than the fastest,
2. shares less than 70% of its length with the fastest,
3. has less than 70% of its length within 50 m of the fastest (no service roads beside it), and
4. is at least 5% better on one or more of these. The plan only says "better"; 5% is stricter.
   - PM2.5, under both survey factors
   - exhaust fumes, under both soot and ultrafine particle factors
   - recorded crashes
   - minutes on noisy roads

**To pass**, at least 60% of trips must qualify (the plan's 3 of 5) in **every** one of three traffic states:
- *Quiet*: 50, 35 and 25 km/h (major, arterial, residential). 50 and 25 are what CSTEP's survey car drove.
- *Usual*: the plan's 35 : 25 : 18 pattern, scaled so the average trip matches TomTom's measured
  Bengaluru average for 2025, 16.6 km/h.
- *Jammed*: every road at TomTom's rush-hour average, 13.9 km/h.

PM2.5 alone is also reported, so the result can be compared with the first test.

**Result, 21 Dec 2026: passed.** 69% of trips qualify in quiet traffic, 69% in usual traffic and 94% when
jammed. Read it with these limits:
- **It doesn't pass on PM2.5 alone** (25%, 19% and 38%). That matches the first test, which also failed.
  The project works because it weighs several things, not because it finds much cleaner PM2.5.
- **Rule 4 turned out to be easy.** Every trip in this group with a genuinely different route also had one
  that was better on something, mostly crashes, because smaller roads have fewer recorded crashes. So we also counted trips
  with a route that is better on something and at least 5% worse on nothing: 62%, 62% and 75%. This count was added
  after seeing the result, so it is extra information and not part of the test.
- The 16 trips are 8 pairs of places in both directions, so they are not 16 independent trips.
- Aayush's own five trips reach 40%, 60% and 60%, so they would still fail in quiet traffic.
- Everything depends on estimated speeds until real trips are recorded (CP-28).

**Decision: go.** Describe the project as "routes that balance time, fumes, crashes and noise", and not as
"cleaner PM2.5 routes".

## D7. Which data is real enough to use
We looked for real data for every factor and tested each source before trusting it.

| Source | Decision | Why |
|---|---|---|
| Karnataka police crash reports, 2016 to 2023 | Use | Yearly counts match official station totals (Hebbal 2019: 141 and 141) |
| CSTEP survey: PM2.5, soot, ultrafine particles | Use | Measured in Bengaluru, method published |
| TomTom city average speeds, 2025 | Use | Measured, but for the whole city and not each road |
| GPS tracks shared on OpenStreetMap | Collecting | Real drives on Bellary Road, but only four usable ones so far |
| BMTC bus timetable | Reject | Every bus runs at a flat 22 km/h all day, so the times were not measured |
| Bus near-miss alerts | Reject | One bus and 198 points in our area |
| Black spot list with coordinates | Reject | Coordinates rise in identical steps, so they were invented |

## D8. Speeds
We have no measured speed for each road. The prototype uses three traffic states, described in D6, and a
result must hold in all of them. The plan's 35, 25 and 18 km/h give trips well above the city's measured
average of 16.6 km/h, so "usual" traffic scales them down to 20.8, 14.9 and 10.7.
Next step: recorded trips (CP-28), and more GPS pages from `.venv/bin/python -m prototype.gps`.

## D9. Crash risk
Method, in `services/environment/crashes.py`: injury crashes on roads only, placeholder points dropped, each crash
moved to a road within 50 m, then crashes per km for each road type, corrected for how many crashes each
station puts on the map, then adjusted for the local count.

**What the check showed.** We learned from 2016 to 2021 and looked at where the 2022 and 2023 crashes
happened. The riskiest 10% of roads held 53% of them. But a guess using only the road type did just as
well (52%). So the local adjustment adds almost nothing yet, and "fewer crashes" mostly means "fewer km on
major roads". The list of 102 black spots requested from the traffic police could improve this.

These are crashes per km of road, not the risk to one person, because we don't have traffic counts.

## D10. Exhaust fumes are shown separately from PM2.5
PM2.5 is similar on all roads, because much of it drifts in from elsewhere. Soot and ultrafine particles
come from nearby engines, so they differ much more between roads: soot is 4.5 times higher on major roads
than residential ones in the CSTEP survey, against 1.5 times for PM2.5. We use only the ratios, because
that survey's soot values are higher than its PM2.5 values, which can't be literally true.
The page always shows both numbers, so better fumes can't hide a PM2.5 result that didn't improve. **Since 22 Dec 2026 the tag
"cleanest" counts both (D37).**

## D11. Stops in the Google Maps link sit on ordinary two-way roads
**Since 23 Dec 2026 the stops are chosen in another way (D42).** They still sit on ordinary two-way roads.

A stop on the one-way service road beside Bellary Road made Google drive past and turn back. Stops are now
the middle of an ordinary two-way road, at about 1/4, 1/2 and 3/4 of the way. On the trip where this was
found, Google's distance fell from 11.5 to 11.0 km (ours is 10.2 km). Google still picks some different
roads between stops, which a link can't prevent.

## D12. Costs are made in one place and only read in another
Python makes the road costs and Go only reads them, as one compact file in a numbered version. So a formula lives in one
place, and the routing service can start and answer while everything else is down. It looks in Redis first, then in a file.
A new version is loaded fully before it replaces the old one, so no request ever sees half of each.

## D13. What A* uses as its estimate
The straight-line distance to the end, times the lowest minutes per metre of any road, times the weight of time. It is zero
for air, crashes and noise. It can never be more than the true cost, which is why A* still finds the best route. A test
doubles the estimate on purpose and shows that the routes then get worse.

## D14. A route's name must be true
**Since 22 Dec 2026 routes have four fixed tags (D36).** The 5% stayed.

The search leaning towards clean air can return a route that is only quieter. It is then named after what it improves most,
and "Cleaner air" needs at least 5% less fumes or PM2.5. A route is suggested only if it wins on more things than it loses.

## D15. A different PostGIS image
The official `postgis/postgis` image has no version for Apple chips. We use `imresamu/postgis`, which has both.

## D16. Docker is optional on a laptop
`./start.sh` uses PostgreSQL and Redis if Docker is open, and files if not. The history of readings and cost versions is only
kept with PostgreSQL. Database tests run in CI and are skipped on a laptop when PostgreSQL isn't running.
Tests that need the downloaded map or police data are skipped in CI, because the police file can't be shared (D7). The
1,000 trip check does run in CI, on a copy of the OpenStreetMap roads in `services/routing/testmap`.

## D17. Scoring uses PM2.5 for "clean air", not fumes
**Not used any more. D37 replaces it.**

Fumes differ much more between roads, so they would win far more often. But they rest on one survey, and D10 says the two
are never merged. So the score uses PM2.5, and the page shows both. If the two PM2.5 factors disagree, the score counts
no difference.

## D18. "No clear difference" picks the quicker route
**Not used any more. D36 replaces it.**

If several routes score within 0.05 of the best, we name two of them and recommend the quickest. Extra minutes are certain.
A tiny gain in an estimate isn't.

## D19. You can plan a trip without an account
**Since 22 Dec 2026 the page asks for an account first (D38).** This is how the API still works:

Guests get the usual order (fastest first, up to 20% longer). Saving answers, reporting and email need an account. A bad
or old token is always refused, and never treated as a guest.

## D20. Only the gateway checks tokens
It checks the signature, issuer, audience, end time and kind of token. Then it removes the token and tells the inside
services who is asking, in a header. So those services must never be reachable from outside: on a laptop they listen on
127.0.0.1 only, and in Kubernetes network rules block everyone but the gateway (D28).

## D21. If something stops
| Stops | What still works |
|---|---|
| Keycloak | Nobody new can sign in, and the welcome page says so. People who are signed in can go on until their token ends (5 minutes) |
| Redis | Limits are counted inside the gateway. Email and reports are refused, because we can't count them safely |
| PostgreSQL | Routes work in the usual order, fastest first, and the page says so |
| Environment service | Routes work with the last road costs, marked "older data" after 3 hours. Place search, problems and the best time don't |
| The agents, or the language model | Everything else works. Notices wait, and the assistant says that it is busy |
| Kafka | Routes work. New costs wait in PostgreSQL and arrive when Kafka is back (D27) |
| One copy of routing | Nobody notices. The request is sent to another copy (D28) |
| Grafana, Prometheus or Jaeger | Nothing changes, except that we can't look |

## D22. Best time to leave used averages
**Since Phase 5 the forecast is used first (D35).** The averages are for when there is no fresh forecast.

Average PM2.5 at Hebbal for each month and hour, times how long a trip usually takes at that hour. The hours of quiet and
jammed traffic are our guess, and they matter a lot here. It never suggests leaving between 11 pm and 5 am. The forecast
(CP-27) replaces the averages.

## D23. Emailing a route can't be used for spam
The request holds only the start, end and stops. The server finds the route again and stops if it isn't one of ours. The
address comes from the token and must be confirmed (but see D25). At most 5 an hour. Trips and addresses are never logged.

## D24. Reports become public only after a reviewer approves
Everyone sees the kind, road and end time. Only reviewers see the note, and nobody sees who sent it. Approvals end within
24 hours. **Since Phase 5 routes avoid them, and a slow road also counts if two people report it (D31).**

## D25. No "confirm your email" step until real email works
At first everyone who signed up had to open a link in an email. But without a mail account in `.env`, that email only
reaches the test inbox on the laptop, so a new person was stuck (found by Aayush, 21 Dec 2026). Now:

| | No mail account in `.env` | Mail account in `.env` |
|---|---|---|
| Sign up | Email and password, and you are in | You must also open the link we email you |
| "Forgot password" | Hidden | Shown |
| "Email it to me" | Goes to the test inbox, and the page says so | Goes to you, only if your address is confirmed |

This is safe because without a mail account no message can reach anyone. When real email is switched on, people who never
confirmed are asked at their next sign-in. Passwords are checked by Keycloak, which keeps them hashed in PostgreSQL.

**Second fix, 22 Dec 2026.** Switching the step off wasn't enough for people who had already signed up. While it is on,
Keycloak saves the password only after the link is opened. So those accounts had no password, and signing up again said
the address was taken. Without a mail account, `setup.py` now removes accounts that never got a password or a Google
sign-in, so the person can sign up again. Nothing is lost: nobody could ever sign in to them.

## D26. Any password is allowed, even "123"
Keycloak asked for at least 10 characters. Aayush wanted no rule, so people can try the app quickly (22 Dec 2026).

This is fine while everything runs on one laptop, because sign-in can't be reached from outside it. A short password is
easy to guess, so the rule should come back before a public server (CP-29). It is one line in `deploy/keycloak/setup.py`.
Still on: passwords are stored hashed, and many wrong guesses in a row lock the account for a while.

## D27. Kafka tells the services that something is new
A new air reading comes once an hour, so Kafka isn't here for the amount of data. It is here for two things: routing gets
new costs without stopping, and a service that was away can catch up afterwards.

```
new air reading -> [air.readings] -> worker makes new costs, puts them in Redis -> [roads.costs] -> every copy of routing
```

- **Only a number travels.** The costs are 6 MB and stay in Redis. The message says "version 143 is ready".
- **Nothing gets lost.** A reading and the message about it are saved in PostgreSQL in one step (an "outbox" table). The
  worker sends what is in that table, and marks it as sent only after Kafka confirms. If Kafka is down, the messages wait.
- **The same message twice changes nothing.** Kafka promises "at least once", so this will happen. Each message has an id. The
  worker writes that id next to the costs it made, and routing ignores a version it already has.
- **Changing costs stops nobody.** Routing loads the new costs next to the old ones, checks them, and then switches in one
  step. A request that has already started finishes on the old costs.
- **If a message is missed anyway**, routing looks in Redis every 5 minutes.
- **Statistics may get lost.** `trips.recommended` is sent without waiting, because it must never slow down a route. It holds the
  area to about 1 km, and no person.
- One broker is enough for a laptop. A real server would need three, or Kafka itself is the weak point.
- Without Kafka (`NO_DOCKER=1`) the worker does it all alone, and routing looks for new costs every 30 seconds.

## D28. How it runs in Kubernetes
- **Helm for our services, simple files for the rest.** Our services change often and share settings. PostgreSQL, Kafka and the
  others hardly change.
- **"Ready" and "alive" are different questions.** Ready: may this copy get requests? Alive: should it be restarted? Trouble in another
  service is never a reason to restart. If it were, one problem would restart everything.
- **A stopping copy waits 5 seconds first**, so everyone hears that it is going. Then it finishes its requests.
- **recommendation chooses the copy of routing itself.** gRPC keeps one connection open for a long time, so an ordinary Kubernetes
  service would send everything to one copy. If a copy stops halfway, the request goes to another. That is safe, because
  finding a route changes nothing. Emails and reports are never sent twice like this.
- **Routing has 3 to 6 copies**, depending on how busy the CPU is. The worker has exactly one, or there would be two versions of the costs.
- **Nobody may call anybody, except where a rule allows it** (`deploy/helm/saafroute/templates/network.yaml`). `./start.sh cluster` tests
  this each time with three programs that try calls they shouldn't make.
- **The agents get the least**, because they read text from strangers. The notice reader reaches only the small door (D31), its own tables
  and the internet. The trip assistant reaches the public API instead of the door.
- **Every service has its own random database password** (since Phase 5). `up.sh` makes them once, and nobody sees them. On the laptop
  they are all "local-only", because nothing outside the laptop can reach that database.
- The other simple passwords and Keycloak's development mode are fine on a laptop only. Change both before a public server (CP-29).

## D29. What we write down about requests
- **One number joins everything.** The request number in the log and in the answer is also the trace number in Grafana.
- **Never a place, a person or an email address.** FastAPI and httpx can make traces by themselves, but they write down whole web
  addresses, and ours can hold "lat=13.05". So that is off, and a test checks it.
- **Watching must not trouble the services.** If Prometheus or Jaeger is away, the services go on, and still stop within 3 seconds.
- Traces are kept in memory and numbers for 2 days. That is enough to look at a problem on a laptop.
- **Jaeger stays at 2.20 for now.** Since 2.21 it no longer answers the address that Grafana's plugin asks (`/api/services`), so the list of requests
  in Grafana said "404". Found on 23 December 2026, and checked with the plugin's own code: 2.23 fails, 2.20 works.

## D30. What breaking things found
Before trying Kubernetes, the failure tests ran against real copies of our services on the laptop, with a pretend Kafka. They
and the tests written with them found these mistakes, all fixed:

| Found | Why it mattered |
|---|---|
| On a brand-new Kafka the worker sent news before the topics existed, and tried again for ever | The first start would never have worked |
| Control+C could leave the worker stuck: it gets two stop signals, and Python's `Event` can lock itself when both come at once | Old workers stayed behind, and the `./start.sh` window hung |
| With Jaeger away, the Python services needed over 30 seconds to stop | Kubernetes would have killed them halfway |
| FastAPI traced requests by itself, with the searched place in it | Private, and it counted every request twice |

## D31. How a notice can change a road, and why a fake one can't
```
notice -> rules -> model reads it -> find the road -> other reports? -> proposal -> fixed checks -> reviewer -> road costs -> routes
```
- **The model only fills in a form.** It has no tools, no keys and no way to act. It says what the notice is about, which road, closed or slow, and
  from when to when. Ordinary code does the rest.
- **The agent has one small door** (`services/environment/for_agents.py`, port 8003): look at roads and reports, and propose. There is no way to
  approve behind it. In Kubernetes it can't reach any other part of the environment service.
- **Fixed checks** (`checks.py`): the road exists, the point is on it, at most 1.5 km each way, ends within 24 hours, not over yet, at most 20 closed
  roads. They count for a reviewer too, and the database checks the most important ones again.
- **A closed road always needs a reviewer.** A slow road also counts for one hour if two different people report it. The agent counts as the person who
  gave it the notice, so one person can't be two.
- **Every problem ends by itself**, and a reviewer can end it early.
- Text with code in it, such as `{"road": ...}`, never reaches the model. A planted answer fooled two of the three models we tried, so this is a rule in our own code.
- LangGraph saves the progress in PostgreSQL after every step. A test kills the worker halfway: the next one asks the model nothing again, and proposes once.
- In the road costs a closed road is never used, and a slow one takes twice as long (start value).

So the worst that a fake notice can do is waste a reviewer's time.

## D32. The test notices, and how far to trust the score
`data/notices.jsonl` has 100 notices with the right answers, made before the first prompt: 72 in English, 25 in Kannada and 3 in both. 10 are real events,
told in our own words with a link. 90 are written by us. 42 are traps. 30 are for building, and the 70 hidden ones were run once.

**The weak point:** the same author (Claude) wrote the notices, the answers and the prompt. Real notices will be messier, so expect a lower score on them.
Aayush should check some of the labels, above all the Kannada ones. Never change the prompt because of a hidden notice. If the prompt changes, the hidden
score is old, and a new test needs new notices.

## D33. Which language model
- **Groq's free plan**, because it costs nothing: 100 questions a day for each model. So the notice reader and the assistant use different models.
- **Notices: gpt-oss-120b.** On the 30 notices for building it found 20 of 21 roads and let 1 of 9 traps through. gpt-oss-20b: 21 and 2. Qwen: 19 and 0.
  So few notices can't say which is best. We took the biggest model.
- **Questions: Qwen 3.8 27B.** It understood the Kannada questions best.
- **If a model's free questions are used up, gpt-oss-20b takes over by itself** (23 Dec 2026), until the first model may be asked again. It is a little weaker, so it
  is only the reserve. Before this, the assistant was simply gone for up to 14 minutes. When we measure a model, the reserve is switched off.
- `MODEL_PROVIDER=ollama` in `.env` uses a model on the laptop instead. The code for it is there, but we haven't measured it.
- The text of a notice or question goes to Groq, and the page says so. Nothing else goes: no name, no address, no position.

## D34. The trip assistant doesn't answer, it fills in a form
The model turns "Jakkur to Hebbal, clean air, at most 5 minutes longer" into start, end, limit and the order of the tags. Our code shows that on the page, asks the public
API like any visitor, and writes the answer from fixed sentences. So it can't invent a route, a number or a link. It offers to save the order, and the
user must hold a button for that. Nothing of the conversation is stored.

**The MCP server** (`services/agents/mcp_server.py`) gives the same four read-only tools to other AI apps. It also uses only the public API, so an AI app can do
nothing here that a stranger with a browser can't.

## D35. The air forecast
- One XGBoost model for 1 to 12 hours ahead. It learns the change from now.
- **Two numbers differ from what we hoped.** At 1 hour ahead "same as now" is a little better (3.9 against 4.1). We still use the model there, because that was
  decided on May 2026, before looking at the test months. Changing it now would be cheating. And it can't see sudden peaks coming.
- The weather comes from Open-Meteo, because the thermometer at Hebbal is stuck.
- Training and the running service use the same function to make the inputs, so they can't drift apart.
- If a forecast covers fewer than 6 of the next hours, it is too old, and the averages are used for all hours. Never a mix of both.

## D36. Four tags instead of points
Aayush's idea (22 Dec 2026): people choose from four words, and the routes carry the same four words.

- **At most four routes.** Each tag (fastest, shortest, quietest, cleanest) is on exactly one route, and a route can have more than one.
- **The route with a person's first tag is the recommended one.** The others follow in that person's order.
- **A tag must be earned:** at least 5% less noise or dirty air than the fastest route, or 2% fewer km. If no route manages that within the
  person's time limit, the fastest route keeps the tag, and the page says so.
- Each search takes the strongest wish that still fits the time limit. Two routes on nearly the same roads are shown as one.
- Go finds the routes and gives the tags, and knows nothing about people. Python only sorts and explains.

Before, every route got points for all wishes together. On the same trips that would have given someone who wants the cleanest route first another
one in 36% of the cases (notebook 03), and nobody could see why without the formula. What we give up: a route that is good at everything and best at
nothing isn't shown.

**"Fewer crashes" is not a wish any more.** The number is still on the page, under "All the numbers". But it can't choose a route, because Yelahanka wrote
down the place of only 6% of its injury crashes and Hebbal of 12% (`DATA.md`). A road could look safe just because nobody noted where it happened.

## D37. "Cleanest" counts PM2.5 and exhaust fumes
Aayush asked for "Cleanest (Air and PM)", so both count the same. For each we take the worse of two published factors, so we only claim what both
agree on. A route with 5% or more extra PM2.5 can never be the cleanest, however few fumes it has. The page shows the two numbers apart.

**Be honest about it:** the cleanest route typically has 18% less exhaust fumes, but only 2% less PM2.5 (notebook 03). Most PM2.5 drifts in from
elsewhere (D10), and the smaller roads take longer.

## D38. An account first
Without an account there is one page, which says what SaafRoute is. After the first sign-in come three questions: a name (can be skipped), the order of
the tags, and the most extra time.

- **The wall is on the page, not in front of the API.** Routes, places and road problems can still be read without an account, because the MCP server, the
  assistant and the speed and failure tests ask that API like a stranger (D34). Nothing private is in it, and it allows 60 requests a minute for each
  address. To close it too, change `anyone` to `member` in `rules()` in `services/gateway/api/api.go`. Then those programs need an account of their own.
- We keep the name, the order and the limit (table `profiles`). Trips are never kept.
- Without Docker there is no sign-in. Then the page starts with the questions, and the answers stay in the browser tab.

## D39. The look
- **Four colours, chosen by Aayush:** moss `#7B9268`, sage `#9CB687`, yellow `#F2F098` and cream `#FBF9CA`. One very dark moss, `#1B2016`, was added for words. Words
  in moss on cream have a contrast of only 3.2 to 1, and the accessibility rules (WCAG AA) ask for 4.5. A test fails if any other colour appears on the page, on the
  map or on the sign-in page.
- **Three kinds of buttons:** hold (0.9 seconds) for what must not happen by mistake: emails, reports, a reviewer's decisions, saving, signing out. Letters that turn into
  words for all others. And a search that opens, for the start and the destination.
- Holding also works with the space bar or Enter. A screen reader can't hold, so there two presses do the same. If someone's device asks for less movement,
  nothing moves.
- Keycloak's pages wear the same look (`deploy/keycloak/theme`). It is only files, so a new Keycloak version needs a quick look at the sign-in page.

## D40. The trip on the page stays true
- **Nothing is filled in beforehand.** Two taps on known places are enough, or two taps on the map. Picking the other end's place turns the trip around.
- **If a road closes or opens while someone looks at routes,** the page asks again until the answer comes from newer road costs, and says that the routes are new.
- **Google Maps shows the whole trip first** (since 23 Dec 2026, D42), and the page says beforehand how many km to expect there.
- The choice between quiet, usual and jammed traffic is gone from the page. The time of day decides. The API still takes it, for tests.

## D41. A trip starts at the real gate
Found by Aayush on 23 Dec 2026: a trip from a college campus began on a street behind the campus wall, because that was the nearest junction in a straight line.
The road map left out every private road, so nothing said where the gate is.

- **Private roads are on the map now**, from OpenStreetMap: about 17,700 pieces in 1,860 campuses, tech parks and gated layouts (`services/environment/lanes.py`). Each
  group has a number. A trip may only use the lanes of the group where it starts or ends, so nobody is sent through a campus as a short cut. The public roads stay as they were.
- **A trip starts on the road beside the place, not at the nearest junction** (`services/routing/graph/door.go`). A metre away from the road counts as much as twenty on it.
  On a one-way road you can only leave towards its end and arrive from its start.
- Of our 1,119 named places, 325 start on a private road now. For 313 of them (28%) the old start was more than 200 m of driving away, for 193 more than 500 m.
- It is only as good as OpenStreetMap. Where a gate isn't mapped, a trip can still start on the wrong side of a wall.

## D42. The link to Google Maps
**What went wrong on a phone** (found by Aayush, 23 Dec 2026): a trip of about 11 km opened as one of 5 km. The link asked Google to start guiding at once. A phone then
guides from wherever it is, and only to the first stop, so that is all it shows.

- **Google shows the whole trip first now**, and the person presses start. The page and the email say beforehand what to expect: "Google Maps should show 12.7 to 15.2 km".
- **As few stops as possible, because each one is a stop on the phone.** A link can't carry a route, only points. So we pretend to be Google (`routes/stops.go`): we search the
  fastest way through one stop, and see how much of what the route is for is left. We keep the best place we try, and add another stop only if it saves at least 10% more.
  The fastest route needs none. Of the others 24% need one, 38% two and 32% three, which is the most that a phone's browser takes.
- **We can't see Google's traffic or its map.** Our idea of how it drives (bigger roads, usual speeds) is a guess, checked by opening links by hand. See `NUMBERS.md`.
- **A road that we know is closed may still be open for Google.** Then the stops lead it round that road. In a test with 59 such trips this worked for 50. For the others the page says so,
  in a box that can't be missed, before anyone opens the link.

## D43. A map that people can read
Aayush liked the look and got lost on the map (23 Dec 2026). The colours stayed the same. What changed:

- **"Start" and "Drop" instead of A and B**, as words on the map too, with the name of the place. The same word has the same colour in the search box.
- **The map below is pale, and only routes are dark.** The chosen one is nearly black, with arrows in the direction of the trip. The others are moss. Every route has its name and
  minutes on its line, and a tap on it chooses that route.
- **Names of main roads on the map, and "via Bellary Road and Outer Ring Road" beside each route**, because people here know a way by its roads. The routing service picks the one or two roads that
  carry the most of a route. A flyover counts as its road, and names like "3rd Cross Road" are left out, because every neighbourhood has one.
- Closed roads are black and cream like a barrier. Yellow means "chosen" now, so it can't be both.
- Words never cover each other or a route: `web/src/labels.ts` tries many places and takes the best one. If a long place name doesn't fit, only "Start" stays.
- We tried a yellow route with a dark edge too. On this pale map it was much harder to see.

## D44. One admin login, and a page for the database
Aayush wanted a simple login and the database at `localhost:8000/database`, to show both in a demo (23 Dec 2026).

- **The login is `ADMIN_EMAIL` and `ADMIN_PASSWORD` in `.env`**, never in a file that Git sees, because the repo is public. It opens the database page and Keycloak's
  admin page. `deploy/keycloak/setup.py` puts it in the place of Keycloak's first admin, and removes that one only after the new one works.
- **The page is pgweb, a ready-made program.** None of our services may read another one's tables, so none of them can show all tables. The gateway only passes the address on.
- **It can't change anything, even with the password.** Its database user (`deploy/compose/viewer.sql`) may only read the tables of our three services. It can't open Keycloak's database.
- **Only on a laptop.** Kubernetes has no such page and no such user. A password like "123" is fine while only this computer can open the pages. A public server would need a
  long one, and no database page at all.
