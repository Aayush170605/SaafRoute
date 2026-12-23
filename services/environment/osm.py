"""Asks OpenStreetMap's free servers. They are often too busy to answer, so every question is asked again a few times."""
import time

import requests

from . import config

ROUNDS, PAUSE = 5, 3        # seconds between the rounds


def ask(question):
    """-> the list of things found, or None if no server had time for us"""
    for turn in range(ROUNDS):
        for server in config.OSM_SERVERS:
            try:
                return requests.post(f"{server}/interpreter", data={"data": f"[out:json][timeout:25];{question}"}, timeout=40).json()["elements"]
            except (requests.RequestException, ValueError, KeyError):       # a busy server sends a web page instead of an answer
                continue
        if turn < ROUNDS - 1:
            time.sleep(PAUSE)
    return None
