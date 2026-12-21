# SaafRoute
A personalised route planner for North Bengaluru that weighs travel time, air quality, crash risk and noise.

Status: in development.

## Run it

You need Python 3.12 (tested on a Mac). The first start takes a few minutes, later ones a few seconds.

```bash
./start.sh
```

This opens a map of North Bengaluru, from Hebbal to Yelahanka, that compares different routes for a trip.
For live air readings, add a free [OpenAQ](https://explore.openaq.org/register) key to `.env`.
`./start.sh test` runs the tests.

Times, air and noise on each road are estimates. [docs/DATA.md](docs/DATA.md) lists every data source and
its problems, and [docs/NUMBERS.md](docs/NUMBERS.md) lists every measured number.

Map data (c) OpenStreetMap contributors.
