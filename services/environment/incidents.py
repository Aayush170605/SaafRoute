"""Road problems in the database: reported by people, proposed by the agent, decided by a reviewer or by two people."""
import datetime as dt

from psycopg.rows import tuple_row

from services.shared import events

from . import checks, store

POINT = "ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326)"
UNNAMED = "Unnamed road"
LINES = "(SELECT ST_AsGeoJSON(ST_Collect(p.line), 5)::jsonb FROM pieces(i.road_name, i.place, i.metres) p) AS line"
PUBLIC = "i.id, i.kind, i.severity, i.road_name, ST_Y(i.place) AS lat, ST_X(i.place) AS lon, i.starts_at, i.ends_at"        # never the note, the notice or a person
OPEN = "(i.status = 'waiting' AND (i.ends_at IS NULL OR i.ends_at > now()) OR i.status = 'approved' AND i.ends_at > now())"


class NoRoad(Exception):
    """Nothing we know is close enough to this point."""


def now(db):
    """The database's clock, because the database checks the 24 hours too"""
    return db.cursor(row_factory=tuple_row).execute("SELECT now()").fetchone()[0]


# --- Looking ---
def current(db):
    """What everyone may see, including what starts later today."""
    return db.execute(f"SELECT {PUBLIC}, {LINES} FROM incidents i WHERE status = 'approved' AND ends_at > now() ORDER BY starts_at").fetchall()


def waiting(db):
    """For reviewers"""
    return db.execute(f"""SELECT {PUBLIC}, i.note, i.notice, i.remark, i.metres, i.notice_id IS NOT NULL AS by_agent, i.reported_at, {LINES}
                          FROM incidents i WHERE status = 'waiting' ORDER BY reported_at LIMIT 100""").fetchall()


def in_force(db):
    """What changes the roads at this moment -> [(id, severity, [road numbers])]"""
    return db.cursor(row_factory=tuple_row).execute("""
        SELECT i.id::text, i.severity, array(SELECT road_id FROM pieces(i.road_name, i.place, i.metres) ORDER BY road_id)
        FROM incidents i WHERE status = 'approved' AND starts_at <= now() AND ends_at > now() ORDER BY i.id""").fetchall()


def nearby(db, road_name, where, severity=None, not_by=None):
    """Open problems on this road, close to this point and not older than two hours."""
    return db.execute(f"""SELECT i.id, i.kind, i.severity, i.status, i.reported_at, i.reported_by FROM incidents i
                          WHERE {OPEN} AND i.road_name = %(road)s AND ST_DWithin(i.place::geography, {POINT}::geography, %(close)s)
                            AND i.reported_at > now() - %(together)s AND (%(severity)s::text IS NULL OR i.severity = %(severity)s)
                            AND (%(not_by)s::text IS NULL OR i.reported_by <> %(not_by)s) ORDER BY i.reported_at""",
                      {**where, "road": road_name, "close": checks.SAME_PLACE, "together": checks.TOGETHER, "severity": severity, "not_by": not_by}).fetchall()


def closed_now(db):
    return db.execute("SELECT count(*) AS n FROM incidents WHERE status = 'approved' AND severity = 'closed' AND ends_at > now()").fetchone()["n"]


# --- Changing ---
def put_on_road(db, where, road_name=None):
    """The nearest point on a road -> {"road_name", "lat", "lon", "metres" away}. Nothing is stored beside a road."""
    return db.execute(f"""SELECT name AS road_name, ST_Distance(line::geography, {POINT}::geography) AS metres,
                                 ST_Y(ST_ClosestPoint(line, {POINT})) AS lat, ST_X(ST_ClosestPoint(line, {POINT})) AS lon
                          FROM roads WHERE %(road)s::text IS NULL OR name = %(road)s ORDER BY line <-> {POINT} LIMIT 1""", {**where, "road": road_name}).fetchone()


def add(db, found, person, note="", notice="", notice_id=None):
    """Store it as waiting and tell the others. If a second person saw the same slow road, it counts at once."""
    db.execute("SELECT pg_advisory_xact_lock(7004)")            # one at a time, or two people at the same moment would miss each other
    row = db.execute(f"""INSERT INTO incidents AS i (kind, severity, note, notice, notice_id, remark, road_name, place, metres, reported_by, starts_at, ends_at)
                         VALUES (%(kind)s, %(severity)s, %(note)s, %(notice)s, %(notice_id)s, %(remark)s, %(road_name)s, {POINT}, %(metres)s, %(person)s, %(starts)s, %(ends)s)
                         RETURNING {PUBLIC}, status""", {"remark": "", "ends": None, **found, "note": note, "notice": notice, "notice_id": notice_id, "person": person}).fetchone()
    # Never the note or the person: a message stays in Kafka for days, and every service can read it.
    store.announce(db, events.REPORTED, {"id": str(row["id"]), **{k: row[k] for k in ("kind", "road_name", "lat", "lon")}})
    if row["severity"] == checks.SLOW and row["starts_at"] <= now(db):
        others = nearby(db, row["road_name"], {"lat": row["lat"], "lon": row["lon"]}, checks.SLOW, not_by=person)
        if any(o["status"] == "waiting" for o in others) and not any(o["status"] == "approved" for o in others):
            row = settle(db, row["id"], "approved", None, "two people", ends=now(db) + checks.BY_TWO_PEOPLE)
    return row


def settle(db, incident, status, person, how, **new):
    """The only place where a problem gets approved or rejected. -> the row, or None if it isn't waiting any more"""
    row = db.execute(f"""UPDATE incidents i SET status = %(status)s, decided_by = %(person)s, decided_at = now(), decided_how = %(how)s,
                             kind = COALESCE(%(kind)s, kind), severity = COALESCE(%(severity)s, severity), metres = COALESCE(%(metres)s, metres),
                             starts_at = COALESCE(%(starts)s, starts_at), ends_at = COALESCE(%(ends)s, ends_at)
                         WHERE id = %(id)s AND status = 'waiting' RETURNING {PUBLIC}, status""",
                     {"kind": None, "severity": None, "metres": None, "starts": None, "ends": None, **new,
                      "id": incident, "status": status, "person": person or how, "how": how}).fetchone()
    if row and status == "approved":
        store.announce(db, events.APPROVED, {"id": str(row["id"]), "ends_at": row["ends_at"].isoformat(),
                                             **{k: row[k] for k in ("kind", "severity", "road_name", "lat", "lon")}})
    return row


def end(db, incident):
    """The road is free again before its time. -> the row, or None if there is nothing to end"""
    return db.execute(f"""UPDATE incidents i SET ends_at = CASE WHEN starts_at < now() THEN now() ELSE ends_at END,
                              status = CASE WHEN starts_at < now() THEN status ELSE 'rejected' END
                          WHERE id = %s AND status = 'approved' AND ends_at > now() RETURNING {PUBLIC}, status""", (incident,)).fetchone()


def approve(db, incident, person, hours=None, kind=None, severity=None, metres=None):
    """A reviewer says yes, perhaps with changes. The same rules apply to a reviewer. -> the row, or None if it isn't waiting"""
    old = db.execute("SELECT kind, severity, metres, starts_at, ends_at FROM incidents WHERE id = %s AND status = 'waiting' FOR UPDATE", (incident,)).fetchone()
    if old is None:
        return None
    kind, severity, metres, moment = kind or old["kind"], severity or old["severity"], metres or old["metres"], now(db)
    checks.change(kind, severity, metres)
    checks.room_for_another(severity, closed_now(db))
    ends = max(moment, old["starts_at"]) + dt.timedelta(hours=hours) if hours else old["ends_at"]
    starts, ends, _ = checks.times(severity, old["starts_at"], ends, moment)
    return settle(db, incident, "approved", person, "reviewer", kind=checks.fitting_kind(kind, severity), severity=severity, metres=metres, starts=starts, ends=ends)
