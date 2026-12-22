"""Messages between our services, through Kafka (CP-18).

Every message has the same shape:

    {"id": "5f0c...", "topic": "roads.costs", "made": "2026-12-22T10:00:00+00:00", "data": {"version": 143}}

Kafka promises that a message arrives at least once. So it can arrive twice, and every receiver must be safe to run
twice. "id" is the same both times, and that is how a receiver can tell.
"""
import datetime as dt
import json
import logging
import uuid

from confluent_kafka import Consumer, KafkaError, KafkaException, Producer
from confluent_kafka.admin import AdminClient, NewTopic

log = logging.getLogger("events")

READINGS = "air.readings"               # a new station reading
COSTS = "roads.costs"                   # "version 143 is ready". Only the number: the costs themselves are in Redis
REPORTED = "incidents.reported"         # someone reported a problem. The agents will read this (Phase 5)
APPROVED = "incidents.approved"         # a reviewer approved it
RECOMMENDED = "trips.recommended"       # what we recommended, with no person and no exact place
TOPICS = (READINGS, COSTS, REPORTED, APPROVED, RECOMMENDED)

GIVE_UP = 8                             # seconds to wait for Kafka to confirm a message


def quiet(settings):
    """Kafka's library writes a line for every failed connection. Say it once, in our own words."""
    state = {"down": False}

    def problem(error):
        if error.code() == KafkaError._ALL_BROKERS_DOWN and not state["down"]:
            state["down"] = True
            log.warning("Kafka isn't reachable. It keeps trying")
    return {**settings, "error_cb": problem, "log_level": 0}


def write(topic, data, event=None, made=None):
    """-> bytes, ready to send"""
    made = made or dt.datetime.now(dt.timezone.utc)
    return json.dumps({"id": str(event or uuid.uuid4()), "topic": topic, "made": made.isoformat(), "data": data}).encode()


def read(message):
    """-> the message as a dict, or None if we can't understand it"""
    try:
        event = json.loads(message.value())
        return event if {"id", "topic", "made", "data"} <= event.keys() else None
    except (TypeError, ValueError, AttributeError):
        return None


def headers_of(message):
    return {name: value.decode() for name, value in message.headers() or [] if value}


def create_topics(brokers):
    """Add the topics that are missing. One partition each: a few messages an hour need no more, and it keeps them in order."""
    admin = AdminClient(quiet({"bootstrap.servers": brokers}))
    wanted = [NewTopic(topic, num_partitions=1, replication_factor=1) for topic in TOPICS]
    for done in admin.create_topics(wanted, operation_timeout=GIVE_UP, request_timeout=GIVE_UP).values():
        try:
            done.result()
        except KafkaException as problem:
            if problem.args[0].code() != KafkaError.TOPIC_ALREADY_EXISTS:
                raise


class SureSender:
    """Sends messages and waits until Kafka has stored them all. For news that must not get lost."""
    def __init__(self, brokers):
        # "idempotence" also keeps the messages in order when Kafka has to be asked twice.
        self.kafka = Producer(quiet({"bootstrap.servers": brokers, "enable.idempotence": True, "message.timeout.ms": (GIVE_UP - 1) * 1000}))

    def send(self, messages):
        """`messages`: [(topic, key, value, headers)]. Raises if even one isn't confirmed. Then send them all again."""
        problems, confirmed = [], []
        for topic, key, value, headers in messages:
            self.kafka.produce(topic, value, key, headers=headers, on_delivery=lambda error, _: problems.append(error) if error else confirmed.append(1))
        self.kafka.flush(GIVE_UP)
        if problems or len(confirmed) != len(messages):
            raise KafkaException(problems[0] if problems else KafkaError(KafkaError._TIMED_OUT))


class QuickSender:
    """Hands a message over and never waits. For statistics: losing a few is better than slowing down one route."""
    def __init__(self, brokers):
        self.kafka = Producer(quiet({"bootstrap.servers": brokers, "message.timeout.ms": 30_000, "queue.buffering.max.messages": 1000, "linger.ms": 50})) if brokers else None

    def send(self, topic, data):
        if self.kafka is None:
            return
        try:
            self.kafka.produce(topic, write(topic, data))
            self.kafka.poll(0)
        except (BufferError, KafkaException):       # the queue is full, because Kafka is down
            pass

    def close(self):
        if self.kafka:
            self.kafka.flush(2)


class Receiver:
    """Reads one topic, one message at a time. Kafka remembers how far this `group` got, also after a restart."""
    def __init__(self, brokers, topic, group):
        self.kafka = Consumer(quiet({"bootstrap.servers": brokers, "group.id": group, "enable.auto.commit": False, "auto.offset.reset": "earliest"}))
        self.kafka.subscribe([topic])

    def wait(self, seconds):
        """-> a Kafka message, or None if nothing came"""
        message = self.kafka.poll(seconds)
        if message is None or message.error():
            return None
        return message

    def done(self, message):
        """Only now does Kafka move on. If we stop before this, the same message comes again."""
        self.kafka.commit(message, asynchronous=False)

    def close(self):
        self.kafka.close()
