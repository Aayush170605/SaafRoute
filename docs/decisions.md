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
Method, in `prototype/crashes.py`: injury crashes on roads only, placeholder points dropped, each crash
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
