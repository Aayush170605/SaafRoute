"""The notices in PostgreSQL. This table is also the queue: the worker takes the oldest open one."""
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA = Path(__file__).with_name("schema.sql")
MOST_CALLS = 5


def connect(url, most=3):
    """autocommit and dict_row are what LangGraph's saver needs too"""
    return ConnectionPool(url, min_size=1, max_size=most, timeout=5, open=False, kwargs={
        "autocommit": True, "row_factory": dict_row, "prepare_threshold": 0, "connect_timeout": 5, "options": "-c search_path=agents"})


def create_tables(db):
    with db.transaction():
        db.execute("SELECT pg_advisory_xact_lock(7100)")                # the worker and the API may start together
        db.execute(SCHEMA.read_text(), prepare=False)          # many commands at once


def add(db, text, person):
    return db.execute("INSERT INTO notices (text, sent_by) VALUES (%s, %s) RETURNING id, status", (text, person)).fetchone()


def newest(db):
    return db.execute("SELECT id, text, sent_at, status, result FROM notices ORDER BY sent_at DESC LIMIT 20").fetchall()


def take_back(db):
    """At the start: nobody else works on notices, so "working" means that we were stopped in the middle."""
    db.execute("UPDATE notices SET status = 'new' WHERE status = 'working'")


def take(db):
    """-> the oldest open notice, now marked as ours, or None"""
    return db.execute("""UPDATE notices SET status = 'working' WHERE id = (
                             SELECT id FROM notices WHERE status = 'new' AND try_after <= now() ORDER BY sent_at LIMIT 1 FOR UPDATE SKIP LOCKED)
                         RETURNING id, text, sent_by, sent_at""").fetchone()


def later(db, notice, seconds):
    db.execute("UPDATE notices SET status = 'new', try_after = now() + make_interval(secs => %s) WHERE id = %s", (seconds, notice))


def finish(db, notice, status, result):
    db.execute("UPDATE notices SET status = %s, result = %s WHERE id = %s", (status, result, notice))


def count_call(db, notice):
    """Counted before the question is asked, so being stopped in the middle can't give extra ones. -> False if they are used up"""
    return db.execute("UPDATE notices SET calls = calls + 1 WHERE id = %s AND calls < %s RETURNING 1", (notice, MOST_CALLS)).fetchone() is not None
