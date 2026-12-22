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
The two are never merged, so better fumes can't hide a PM2.5 result that didn't improve.

## D11. Stops in the Google Maps link sit on ordinary two-way roads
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
Fumes differ much more between roads, so they would win far more often. But they rest on one survey, and D10 says the two
are never merged. So the score uses PM2.5, and the page shows both. If the two PM2.5 factors disagree, the score counts
no difference.

## D18. "No clear difference" picks the quicker route
If several routes score within 0.05 of the best, we name two of them and recommend the quickest. Extra minutes are certain.
A tiny gain in an estimate isn't.

## D19. You can plan a trip without an account
Guests get the usual priorities (time first, up to 30% longer). Saving priorities, reporting and email need an account. A bad
or old token is always refused, and never treated as a guest.

## D20. Only the gateway checks tokens
It checks the signature, issuer, audience, end time and kind of token. Then it removes the token and tells the inside
services who is asking, in a header. So those services must never be reachable from outside: on a laptop they listen on
127.0.0.1 only, and in Kubernetes network rules block everyone but the gateway (D28).

## D21. If something stops
| Stops | What still works |
|---|---|
| Keycloak | People who are signed in stay signed in until their token ends (5 minutes). Guests are not affected |
| Redis | Limits are counted inside the gateway. Email and reports are refused, because we can't count them safely |
| PostgreSQL | Routes work with the usual priorities, and the page says so |
| Environment service | Routes work with the last road costs, marked "older data" after 3 hours. Place search, problems and the best time don't |
| Kafka | Routes work. New costs wait in PostgreSQL and arrive when Kafka is back (D27) |
| One copy of routing | Nobody notices. The request is sent to another copy (D28) |
| Grafana, Prometheus or Jaeger | Nothing changes, except that we can't look |

## D22. Best time to leave uses averages
Average PM2.5 at Hebbal for each month and hour, times how long a trip usually takes at that hour. The hours of quiet and
jammed traffic are our guess, and they matter a lot here. It never suggests leaving between 11 pm and 5 am. The forecast
(CP-27) will replace the averages.

## D23. Emailing a route can't be used for spam
The request holds only the start, end and stops. The server finds the route again and stops if it isn't one of ours. The
address comes from the token and must be confirmed (but see D25). At most 5 an hour. Trips and addresses are never logged.

## D24. Reports become public only after a reviewer approves
Everyone sees the kind, road and end time. Only reviewers see the note, and nobody sees who sent it. Approvals end within
24 hours. Routes don't avoid these problems yet. That comes with the incident agent (Phase 5).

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
  this each time with two programs that try calls they shouldn't make.
- **The agents (Phase 5) get the least**, because they read text from strangers: only Kafka, the database and the internet. Before they are
  built, each service needs a database password of its own. Now they all use "local-only", so the rule alone isn't enough.
- The simple passwords and Keycloak's development mode are fine on a laptop only. Change both before a public server (CP-29).

## D29. What we write down about requests
- **One number joins everything.** The request number in the log and in the answer is also the trace number in Grafana.
- **Never a place, a person or an email address.** FastAPI and httpx can make traces by themselves, but they write down whole web
  addresses, and ours can hold "lat=13.05". So that is off, and a test checks it.
- **Watching must not trouble the services.** If Prometheus or Jaeger is away, the services go on, and still stop within 3 seconds.
- Traces are kept in memory and numbers for 2 days. That is enough to look at a problem on a laptop.

## D30. What breaking things found
Before trying Kubernetes, the failure tests ran against real copies of our services on the laptop, with a pretend Kafka. They
and the tests written with them found these mistakes, all fixed:

| Found | Why it mattered |
|---|---|
| On a brand-new Kafka the worker sent news before the topics existed, and tried again for ever | The first start would never have worked |
| Control+C could leave the worker stuck: it gets two stop signals, and Python's `Event` can lock itself when both come at once | Old workers stayed behind, and the `./start.sh` window hung |
| With Jaeger away, the Python services needed over 30 seconds to stop | Kubernetes would have killed them halfway |
| FastAPI traced requests by itself, with the searched place in it | Private, and it counted every request twice |
