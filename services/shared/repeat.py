"""Sends the last message of a topic again, exactly as it was. For the failure test "the same event twice" (CP-21).

    python -m services.shared.repeat air.readings 2        send it two more times
"""
import os
import sys
import uuid

from confluent_kafka import Consumer, TopicPartition

from . import events


def last(brokers, topic):
    kafka = Consumer(events.quiet({"bootstrap.servers": brokers, "group.id": f"repeat-{uuid.uuid4()}", "enable.auto.commit": False}))
    try:
        first, end = kafka.get_watermark_offsets(TopicPartition(topic, 0), timeout=10)
        if first == end:
            return None
        kafka.assign([TopicPartition(topic, 0, end - 1)])
        return kafka.poll(10)
    finally:
        kafka.close()


def main():
    brokers, topic, times = os.environ["KAFKA_BROKERS"], sys.argv[1], int(sys.argv[2])
    message = last(brokers, topic)
    if message is None or events.read(message) is None:
        sys.exit(f"{topic} has no message to repeat")
    events.SureSender(brokers).send([(topic, message.key(), message.value(), events.headers_of(message))] * times)
    print(events.read(message)["id"])


if __name__ == "__main__":
    main()
