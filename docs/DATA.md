# Data sources

What each source is, what is wrong with it, and what we do about it.
Nothing in `data/raw/` is in Git. `./start.sh` rebuilds what the map needs, and the notebooks rebuild the rest.

| Data | Source | Licence or credit | Used for |
|---|---|---|---|
| Roads | OpenStreetMap, downloaded with OSMnx on 21 Dec 2026 | ODbL. "(c) OpenStreetMap contributors" | Routes, road types, traffic signals |
| Private lanes | OpenStreetMap, asked with Overpass on 23 Dec 2026 | ODbL, same credit | Starting and ending a trip at the real gate |
| Live air | OpenAQ API v3, station 6984 (Hebbal, KSPCB) | Credit OpenAQ, CPCB and KSPCB | Current PM2.5 |
| Air history | [Vonter/india-cpcb-aqi](https://github.com/Vonter/india-cpcb-aqi), hourly file, release of 18 Dec 2026 | ODbL. Credit CPCB | Hourly patterns, forecast training |
| Air by road type | [CSTEP and ILK Labs mobile survey](https://cstep.in/wp-content/uploads/2025/07/CSTEP_RR_mobile_monitoring_final.pdf), May 2019 to March 2020 | Credit CSTEP and ILK Labs | PM2.5, soot and ultrafine particle factors |
| Crashes | Karnataka State Police reports, 2016 to 2023, from [this copy](https://github.com/bhavitha-jayaprakash/Geospatial-Machine-Learning-Model-for-Karnataka-Road-Accident-Severity-2016-2023) | **Licence unclear.** Keep the raw file local and publish only totals | Crash risk on each road |
| Average speed | [TomTom Traffic Index 2025](https://www.tomtom.com/traffic-index/city/bengaluru), whole city | Credit TomTom | Setting "usual" and "jammed" speeds |
| Noise | [Hebbal Junction, 2026](https://www.ijfmr.com/papers/2026/4/85964.pdf) and [three residential sites](https://czasopisma.pan.pl//Content/123483/PDF/aoa.2022.141644.pdf) | Credit the authors | Which road types count as noisy |
| GPS drives | Public tracks on OpenStreetMap | Credit OpenStreetMap contributors | Real speeds, still collecting |
| Weather | [Open-Meteo](https://open-meteo.com), hourly since 2024 | CC BY 4.0. Credit Open-Meteo | Temperature, humidity and wind for the forecast |
| Traffic notices | `data/notices.jsonl`: 10 real events in our own words, with links, and 90 written by us | Ours | Testing the incident agent (D32) |
| Questions | `data/requests.jsonl`: 50, all written by us | Ours | Testing the trip assistant |
| Place names | OpenStreetMap, 21 Dec 2026 | ODbL, same credit as roads | Search box |

Sources we tested and rejected are in `decisions.md`, D7.

**Requested on 20 Dec 2026, no reply yet:** PM2.5 by road segment (CSTEP) and the list of 102
blackspots (Bengaluru Traffic Police). Until then we use the published averages and the police crash reports.

## The clock problem in the air archive

The archive labels its times as UTC. **They are already India time.** Adding 5 h 30 min would move
every reading to the wrong part of the day: the evening rush would look like the middle of the night.

Two separate tests in `notebooks/02_air_data.ipynb` agree:

1. **Temperature.** Hebbal is hottest at 2 pm using the times exactly as written. If they were really
   UTC, the peak would show up at about 9 am.
2. **OpenAQ.** The same station's PM2.5 lines up best with no shift at all: correlation 0.91 over
   195 hours, against 0.78 one hour earlier and 0.44 one hour later.

![Temperature by hour](images/temperature_by_hour.png)

**Rule: remove the UTC label and keep the clock time. Never convert.**

## Hebbal's temperature sensor is stuck

It has read about 19.9 °C, day and night, since about 20 June 2026, and still does on OpenAQ today.
PM2.5, humidity and wind from the same station still move normally.

- The temperature test above uses only days when the sensor was moving.
- The forecast (CP-27) can't use Hebbal's temperature. Its whole test period, June 2026 onwards, is
  affected. It uses the weather from Open-Meteo instead, which has no gaps.

## PM2.5 at Hebbal

- 91.4% of hours from January 2024 to 16 December 2026 are usable. We reject values that are
  missing (2,237), zero or negative (1), or above 500 (2).
- The average is 25 ug/m3 at 5 pm and 35 at 8 pm. The plan expected about 28 and 40. The pattern is
  the same but the level is lower, mostly because 2025 was a cleaner year (21 and 30).

![PM2.5 by hour](images/pm25_by_hour.png)

## Roads

- The download has 62,096 points. After simplifying and keeping the largest connected part: 32,352
  junctions and 79,440 one-way segments.
- **Service roads.** Bellary Road has service roads beside it that OpenStreetMap tags as smaller
  roads. The air there is highway air, whatever the tag says. See D4 in `decisions.md`.
- Only 3% of segments have a speed limit, so speeds are estimates (`decisions.md`, D8).
- Turn restrictions are not used yet, so some routes may include a turn that isn't allowed.
- Only 129 signals are mapped. Some real ones are probably missing.
- **Private lanes** are added beside this public map, which stays as it is (`decisions.md`, D41): 1,860 private grounds, from college campuses to
  apartment blocks, with about 17,700 one-way pieces. The files for routing hold 41,841 junctions and 104,250 pieces. That includes 7,154 copies of public
  road, which join a gate to the exact spot where it meets the street. Lanes have the speed, air and noise of a residential street, or the highway's air beside
  a highway, and no crash number, because the police don't write down crashes there.
- A gate that nobody has drawn on OpenStreetMap is a gate we don't know. Then a trip can still start on the wrong side of a wall.

## Police crash reports

- 301,761 reports for the whole state. 1,539 have coordinates in our area. 997 are road crashes with an
  injury and a believable point, and 840 of those are within 50 m of a road we have.
- **They are real.** Yearly counts per station match the official totals: Hebbal 2019 has 141 in both,
  Jalahalli 2018 has 174 in both, Yelahanka 2018 has 220 against 221. 2023 is slightly short (Hebbal 135 of 144).
- **Some stations rarely record coordinates.** Only 6% of Yelahanka's injury crashes can be placed on a map
  and 12% of Hebbal's, against 74% for Yeshwanthapura. Without a correction, Yelahanka would look safe.
- **Some points are placeholders.** One exact point is reused for crashes on many different roads, up to 30
  times. We drop these.

## GPS drives

Four usable drives on Bellary Road so far, between 4.8 and 27 km/h. That is too few to set speeds, so they
aren't used yet. The server is run by volunteers and limits downloads, so `.venv/bin/python -m prototype.gps`
takes a few pages at a time and waits when asked.

## Road costs

`services/environment` makes a new numbered set of costs every hour, for three traffic states. Each set records where its
numbers came from.

| Cost | Real part | Estimated part |
|---|---|---|
| Minutes | Length, type and signals (OpenStreetMap), city average speed (TomTom) | Speed on each road |
| PM2.5 | Hebbal reading (OpenAQ) | Difference between roads, from CSTEP's factors |
| Crashes | Police reports, 2016 to 2023 | Correction for crashes with no location |
| Noisy minutes | A few measured sites | Which road types are noisy |

We refuse air readings that are missing, zero, negative or above 500, and call one old after 3 hours. The Hebbal reading
changes the PM2.5 of every road by the same share, so it changes the amount shown but never which route is cleaner.

## Black spots

The traffic police list has not arrived, so we find our own: places with 5 or more serious crashes within 250 m in 3 years,
from the police reports. There are 8. Yelahanka and Hebbal record few locations, so some real ones are missing.

## Noise

Hebbal Junction measured 84.5 dB(A) by day and three residential sites 53 to 64. So major roads count as
noisy (70 or more) and residential roads don't. No arterial road was measured, so counting them as noisy is our guess.

## Usual air by month and hour

`services/environment/usual_pm25.json` holds 288 averages (12 months, 24 hours) of Hebbal's PM2.5 from January 2024 to
December 2026, made from the air archive above. Each comes from 63 to 93 readings. December is about 56 ug/m3 at 8 am and
28 at 2 to 3 pm. It is a derived database under the ODbL, credit CPCB.

## What we keep about people

Keycloak keeps the email address and password. The recommendation service keeps the name you gave (or none), the order of your four
tags and your time limit, under a number and never with your email address. The environment service keeps the problems you report, with that number. Trips are not kept.
