"""Everything that touches PostgreSQL or Redis."""
import json
from pathlib import Path

import psycopg
import redis

SCHEMA = Path(__file__).with_name("schema.sql")
REDIS_KEY = "saafroute:costs"
POLICE = "Karnataka State Police reports, 2016 to 2023"


def connect(url):
    return psycopg.connect(url, connect_timeout=5, options="-c search_path=environment,public")


def create_tables(db):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7000)")        # the worker and the API may start together
        db.execute(SCHEMA.read_text())


def save_roads(db, map_id, edges, crash_risk, noisy, spots):
    """Load the road map once. Does nothing if this map is already there."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7001)")        # two workers starting together take turns
        if db.execute("SELECT 1 FROM roads WHERE map_id = %s LIMIT 1", (map_id,)).fetchone():
            return False
        db.execute("DELETE FROM roads")
        with db.cursor().copy("COPY roads (map_id, road_id, name, kind, metres, crashes_per_year, noisy, line) FROM STDIN") as copy:
            for i, (name, kind, metres, line) in enumerate(zip(edges["name"].fillna(""), edges["road_type"],
                                                               edges["length"], edges.geometry)):
                copy.write_row((map_id, i, name, kind, metres, float(crash_risk[i]), bool(noisy[i]), f"SRID=4326;{line.wkt}"))
        db.execute("DELETE FROM blackspots")
        for s in spots:
            db.execute("""INSERT INTO blackspots (road_name, crashes, deaths, first_year, last_year, source, place)
                          VALUES (%(road_name)s, %(crashes)s, %(deaths)s, %(first_year)s, %(last_year)s, %(source)s,
                                  ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326))""", {**s, "source": POLICE})
        for kind, loud, source in (("major", True, "84.5 dB(A) at Hebbal Junction, 2026 study"),
                                   ("arterial", True, "Our assumption, not measured"),
                                   ("residential", False, "53 to 64 dB(A) at three sites, 2022 study")):
            db.execute("""INSERT INTO noise_levels VALUES (%s, %s, %s)
                          ON CONFLICT (kind) DO UPDATE SET noisy = excluded.noisy, source = excluded.source""", (kind, loud, source))
    return True


def save_places(db, found):
    """Replace the list. It is small, and this way renamed or removed places disappear."""
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7002)")
        db.execute("DELETE FROM places")
        with db.cursor().copy("COPY places (name, kind, place) FROM STDIN") as copy:
            for p in found:
                copy.write_row((p["name"], p["kind"], f"SRID=4326;POINT({p['lon']} {p['lat']})"))


def save_reading(db, station, reading):
    with db.transaction():
        db.execute("""INSERT INTO air_readings VALUES (%s, %s, %s, 'OpenAQ') ON CONFLICT DO NOTHING""",
                   (station, reading["time"], reading["pm25"]))


def newest_reading(db, station):
    row = db.execute("SELECT pm25, measured_at FROM air_readings WHERE station = %s ORDER BY measured_at DESC LIMIT 1",
                     (station,)).fetchone()
    return {"pm25": row[0], "time": row[1].isoformat()} if row else None


def save_version(db, facts):
    with db.transaction():
        db.execute("""INSERT INTO cost_versions (version, created, map_id, pm25, pm25_measured_at, sources)
                      VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                   (facts["version"], facts["created"], facts["map_id"], facts["pm25"], facts["pm25_time"] or None,
                    json.dumps(facts["sources"])))


def publish(cache: redis.Redis, version, data):
    """Both keys change together, so routing never sees a new number with old costs."""
    with cache.pipeline(transaction=True) as both:
        both.set(REDIS_KEY, data)
        both.set(REDIS_KEY + ":version", version)
        both.execute()
