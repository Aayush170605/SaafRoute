"""The chain: a new air reading -> Kafka -> new road costs -> Kafka (CP-18).

These tests use a database of their own, made for the test and removed afterwards. Kafka is the one in TEST_KAFKA (CI has a
real one), or else a pretend one that is started here. They are skipped if PostgreSQL or Go is missing.
"""
import contextlib
import json
import logging
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import uuid

import fakeredis
import psycopg
import pytest
from confluent_kafka import Consumer, KafkaException, TopicPartition

from services.environment import air, build, config, costs, fetch, pack, store, worker
from services.shared import events

from .little_map import little_map
from .test_environment import SPEEDS

ADMIN = os.environ.get("TEST_ADMIN_URL", "postgresql://postgres:local-only@127.0.0.1:5433/postgres")
GO = shutil.which("go") or "/opt/homebrew/bin/go"
FIRST, SECOND = {"pm25": 40.0, "time": "2026-12-22T10:45:00+05:30"}, {"pm25": 80.0, "time": "2026-12-22T11:45:00+05:30"}


@pytest.fixture
def url():
    name = f"test_{uuid.uuid4().hex[:8]}"
    try:
        admin = psycopg.connect(ADMIN, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        if "TEST_ADMIN_URL" in os.environ:          # CI must never skip this by accident
            raise
        pytest.skip("PostgreSQL isn't running")
    with admin:
        admin.execute(f"CREATE DATABASE {name} OWNER environment")
        try:
            with psycopg.connect(ADMIN.rsplit("/", 1)[0] + "/" + name) as db:
                db.execute("CREATE EXTENSION postgis")
            yield ADMIN.replace("postgres:local-only", "environment:local-only").rsplit("/", 1)[0] + "/" + name
        finally:
            admin.execute(f"DROP DATABASE {name} WITH (FORCE)")


class PretendKafka:
    def __init__(self, program, folder):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.program, self.folder, self.running, self.address = program, folder, None, f"127.0.0.1:{self.port}"

    def start(self):
        self.running = subprocess.Popen([self.program, str(self.port), str(self.folder)], stdout=subprocess.PIPE, text=True)
        assert "ready" in self.running.stdout.readline()

    def stop(self):
        if self.running:
            self.running.send_signal(signal.SIGTERM)
            self.running.wait(10)
            self.running = None


@pytest.fixture(scope="session")
def program(tmp_path_factory):
    if not os.path.exists(GO):
        pytest.skip("Go is missing")
    file = tmp_path_factory.mktemp("kafka") / "pretend_kafka"
    subprocess.run([GO, "build", "-o", file, "./tests/pretend_kafka"], cwd=config.ROOT, check=True)
    return file


@pytest.fixture
def pretend(program, tmp_path):
    kafka = PretendKafka(program, tmp_path / "kafka")
    kafka.start()
    yield kafka
    kafka.stop()


@pytest.fixture
def brokers(request):
    return os.environ.get("TEST_KAFKA") or request.getfixturevalue("pretend").address


@pytest.fixture
def redis():
    return fakeredis.FakeRedis()


@pytest.fixture
def make_worker(url, redis, monkeypatch, tmp_path):
    """The real worker with a tiny map. Everything it does with the database and Kafka is real."""
    monkeypatch.setattr(build, "load", lambda: (little_map(), SPEEDS, {}))
    monkeypatch.setattr(build, "SPOTS", tmp_path / "none")
    monkeypatch.setattr(worker.places, "load", list)
    made = []

    def make():
        one = worker.Worker(url, save_files=False)
        one.cache = redis
        made.append(one)
        return one
    yield make
    for one in made:
        one.close()


@contextlib.contextmanager
def listening(one, brokers):
    stop = threading.Event()
    running = threading.Thread(target=worker.listen, args=(one, brokers, stop, False))
    running.start()
    try:
        yield
    finally:
        stop.set()
        running.join(30)
        assert not running.is_alive()


def until(what, seconds=25):
    ends = time.monotonic() + seconds
    while time.monotonic() < ends:
        if (found := what()):
            return found
        time.sleep(0.05)
    raise AssertionError("it didn't happen in time")


def costs_in(redis):
    data = redis.get(store.REDIS_KEY)
    return pack.unpack(pack.COSTS, data)[0] if data else {"version": 0, "pm25": None}


def ask(url, query):
    with store.connect(url) as db:
        return db.execute(query).fetchone()[0]


def new_reading(url, monkeypatch, reading, again=False):
    monkeypatch.setattr(air, "fetch_live", lambda: (reading, ""))
    with store.connect(url) as db:
        return fetch.run(db, again)


def everything_in(brokers, topic):
    reader = Consumer({"bootstrap.servers": brokers, "group.id": f"test-{uuid.uuid4()}"})
    try:
        first, last = reader.get_watermark_offsets(TopicPartition(topic, 0), timeout=10)
        reader.assign([TopicPartition(topic, 0, first)])
        return [reader.poll(10) for _ in range(last - first)]
    finally:
        reader.close()


# --- Without Kafka: saved together, or not at all ---
def test_a_reading_and_its_news_are_saved_together_or_not_at_all(url, monkeypatch):
    with store.connect(url) as db:
        store.create_tables(db)
    assert new_reading(url, monkeypatch, FIRST) and new_reading(url, monkeypatch, FIRST)
    assert ask(url, "SELECT count(*) FROM outbox") == 1             # the same reading again is no news
    new_reading(url, monkeypatch, FIRST, again=True)
    assert ask(url, "SELECT count(*) FROM outbox") == 2

    def stop(*_):                                                   # stopped after saving, before announcing
        raise RuntimeError
    monkeypatch.setattr(store, "announce", stop)
    with pytest.raises(RuntimeError):
        new_reading(url, monkeypatch, SECOND)
    assert ask(url, "SELECT count(*) FROM air_readings") == 1 and ask(url, "SELECT count(*) FROM outbox") == 2


def test_news_is_sent_in_order_and_again_if_we_stop_too_early(url):
    class Sender:
        def __init__(self, stops=False):
            self.got, self.stops = [], stops

        def send(self, messages):
            self.got += [json.loads(value) for _, _, value, _ in messages]
            if self.stops:
                raise ConnectionError                               # Kafka has them, but we never got to write that down
    first, second = Sender(stops=True), Sender()
    with store.connect(url) as db:
        store.create_tables(db)
        for i in range(3):
            store.announce(db, events.COSTS, {"version": i})
        db.commit()
        with pytest.raises(ConnectionError):
            store.send_news(db, first)
        assert store.news_waiting(db) == 3 and store.send_news(db, second) == 3 and store.send_news(db, second) == 0
    assert first.got == second.got and [m["data"]["version"] for m in second.got] == [0, 1, 2]      # the same ids, so receivers can tell


def test_a_quick_sender_never_waits_for_a_kafka_that_is_not_there():
    sender, began = events.QuickSender("127.0.0.1:1"), time.perf_counter()
    for _ in range(3000):                                           # more than fit in its queue
        sender.send(events.RECOMMENDED, {"to": [13.04, 77.59]})
    assert time.perf_counter() - began < 1
    events.QuickSender("").send(events.RECOMMENDED, {})             # and without Kafka it does nothing


def test_unreadable_messages_are_skipped():
    class Message:
        def __init__(self, value):
            self.value = lambda: value
    assert [events.read(Message(v)) for v in (None, b"rubbish", b"[]", b'{"id": 1}')] == [None] * 4
    assert events.read(Message(events.write(events.COSTS, {"version": 1})))["data"] == {"version": 1}


# --- With Kafka ---
def test_a_new_reading_becomes_new_costs_and_the_same_message_twice_changes_nothing(make_worker, url, redis, brokers, monkeypatch):
    with listening(make_worker(), brokers):
        first = until(lambda: costs_in(redis)["version"])           # costs at once, before any reading
        assert costs_in(redis)["pm25"] == costs.AVERAGE_PM25
        new_reading(url, monkeypatch, SECOND)
        until(lambda: costs_in(redis)["pm25"] == 80)
        now = until(lambda: ask(url, "SELECT max(version) FROM cost_versions WHERE made_for IS NOT NULL"))
        assert now > first

        same = everything_in(brokers, events.READINGS)[-1]
        events.SureSender(brokers).send([(events.READINGS, "x", same.value(), {})] * 2)
        until(lambda: ask(url, "SELECT count(*) FROM outbox WHERE sent IS NULL") == 0)
        time.sleep(2)
        assert ask(url, "SELECT max(version) FROM cost_versions") == now == costs_in(redis)["version"]
        announced = [events.read(m)["data"]["version"] for m in everything_in(brokers, events.COSTS)]
        assert announced[-2:] == [first, now]


def test_when_kafka_stops_news_waits_and_nothing_is_lost(make_worker, url, redis, pretend, monkeypatch):
    with listening(make_worker(), pretend.address):
        until(lambda: costs_in(redis)["version"])                   # by now the tables exist
        until(lambda: ask(url, "SELECT count(*) FROM outbox WHERE sent IS NOT NULL") == 1)
        before = costs_in(redis)["version"]
        pretend.stop()
        new_reading(url, monkeypatch, FIRST)
        new_reading(url, monkeypatch, SECOND)
        time.sleep(3)
        assert costs_in(redis)["version"] == before and ask(url, "SELECT count(*) FROM outbox WHERE sent IS NULL") == 2
        pretend.start()
        until(lambda: costs_in(redis)["pm25"] == 80, seconds=40)
        until(lambda: ask(url, "SELECT count(*) FROM outbox WHERE sent IS NULL") == 0)


def test_a_worker_that_was_away_catches_up_with_the_newest_reading(make_worker, url, redis, brokers, monkeypatch):
    with listening(make_worker(), brokers):
        until(lambda: costs_in(redis)["version"])
    new_reading(url, monkeypatch, SECOND)
    new_reading(url, monkeypatch, FIRST)                            # an older reading that arrives late
    with listening(make_worker(), brokers):
        until(lambda: ask(url, "SELECT count(*) FROM cost_versions WHERE made_for IS NOT NULL") == 2)
    assert costs_in(redis)["pm25"] == 80


def test_costs_are_put_back_if_redis_loses_them(make_worker, redis):
    one = make_worker()
    one.prepare_database()
    one.make_costs(FIRST)
    redis.flushall()
    one.keep_redis_filled()
    assert costs_in(redis)["version"] == one.last_version
    before = redis.get(store.REDIS_KEY)
    one.keep_redis_filled()
    assert redis.get(store.REDIS_KEY) == before


def test_a_sure_sender_says_when_kafka_did_not_confirm(caplog):
    caplog.set_level(logging.WARNING)
    events.GIVE_UP, before = 2, events.GIVE_UP
    try:
        with pytest.raises(KafkaException):
            events.SureSender("127.0.0.1:1").send([(events.COSTS, "x", b"{}", {})])
    finally:
        events.GIVE_UP = before


STOPPING = """
import os, signal, threading, time
from services.environment import worker
stop = worker.StopSign()
for name in (signal.SIGINT, signal.SIGTERM):
    signal.signal(name, stop.ask)
def many():
    while True:
        os.kill(os.getpid(), signal.SIGINT)
        os.kill(os.getpid(), signal.SIGTERM)
        time.sleep(0.0005)              # leave the program some time of its own
threading.Thread(target=many, daemon=True).start()
ends = time.monotonic() + 1
while time.monotonic() < ends:          # signals have to arrive in the middle of a wait, so wait very often
    stop.wait(60)
os._exit(0)
"""


def test_control_c_and_a_stop_signal_together_do_not_get_the_worker_stuck():
    subprocess.run([sys.executable, "-c", STOPPING], cwd=config.ROOT, check=True, timeout=20)
