"""The web API with a pretend routing service and a pretend place to save priorities."""
import contextlib

import grpc
import pytest
from fastapi.testclient import TestClient

from services.recommendation import app as service
from services.recommendation import mail, store

pb = service.routing_pb2
TRIP = {"start": {"lat": 13.1, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.62}}
RAVI, ASHA, NEW = {"X-User-ID": "ravi"}, {"X-User-ID": "asha"}, {"X-User-ID": "new"}
STOP = {"lat": 13.08, "lon": 77.61}


def route(label, minutes, pm, crashes, noisy, stops=()):
    return pb.Route(label=label, metres=5000, totals=pb.Totals(minutes=minutes, pm25_low=pm, pm25_high=pm, crashes=crashes, noisy_minutes=noisy),
                    change=pb.Change(time=minutes / 20 - 1, pm25=pm / 100 - 1, crashes=crashes / 10 - 1, noise=noisy / 10 - 1, different=True),
                    line_lat=[13_100_000, 13_050_000], line_lon=[77_600_000, 77_620_000], stops=stops)


class PretendRouting:
    asked = None

    async def FindRoutes(self, ask, timeout, metadata):
        self.asked, self.metadata = ask, dict(metadata)
        routes = [route("Fastest", 20, 100, 10, 10)]
        if ask.limit >= 0.25:                   # the plan's example: 25% longer, much safer and quieter
            routes.append(route("Fewer crashes", 25, 89, 5, 6, [pb.Point(**STOP)]))
        return pb.FindRoutesReply(routes=routes, traffic="usual", costs=pb.CostInfo(version=7))


class PretendPreferences:
    broken = False

    def __init__(self):
        self.saved = {}

    async def get(self, user):
        if self.broken:
            raise store.NotSetUp
        return self.saved.get(user)

    async def save(self, user, ranking, limit):
        if self.broken:
            raise store.NotSetUp
        self.saved[user] = (tuple(ranking), limit)


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT_URL", "http://127.0.0.1:1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with TestClient(service.app) as client:
        service.app.state.routing, service.app.state.preferences = PretendRouting(), PretendPreferences()
        service.app.state.preferences.open = service.app.state.preferences.close = contextlib.nullcontext
        yield client
        service.app.state.preferences = store.Preferences("")


def test_two_people_get_different_routes_for_the_same_trip(web):
    web.put("/me/preferences", headers=RAVI, json={"ranking": ["air", "safety", "noise", "time"], "limit": 0.3})
    web.put("/me/preferences", headers=ASHA, json={"ranking": ["time", "air", "safety", "noise"], "limit": 0.1})
    ravi, asha = (web.post("/routes", headers=who, json=TRIP).json() for who in (RAVI, ASHA))
    assert ravi["routes"][ravi["recommended"]]["label"] == "Fewer crashes" and ravi["clear"]
    assert asha["routes"][asha["recommended"]]["label"] == "Fastest"
    assert ravi["priorities"]["source"] == "yours" and ravi["routes"][1]["score"] == pytest.approx(0.787, abs=0.001)


def test_nobody_sees_another_persons_priorities(web):
    mine = {"ranking": ["noise", "air", "safety", "time"], "limit": 0.2}
    assert web.put("/me/preferences", headers=RAVI, json=mine).json() == {**mine, "saved": True}
    assert web.get("/me/preferences", headers=RAVI).json()["ranking"][0] == "noise"
    assert web.get("/me/preferences", headers=NEW).json() == {"ranking": ["time", "air", "safety", "noise"], "limit": 0.3, "saved": False}
    assert web.get("/me/preferences").status_code == 422        # the gateway always says who it is


@pytest.mark.parametrize("body", [
    {"ranking": ["time", "time", "air", "noise"], "limit": 0.3}, {"ranking": ["time"], "limit": 0.3},
    {"ranking": ["time", "air", "safety", "noise"], "limit": 0.9}, {"ranking": ["time", "air", "safety", "noise"], "limit": 0}])
def test_bad_priorities_are_refused(web, body):
    assert web.put("/me/preferences", headers=RAVI, json=body).status_code == 422


def test_routes_still_work_when_priorities_cannot_be_loaded(web):
    service.app.state.preferences.broken = True
    answer = web.post("/routes", headers=RAVI, json=TRIP)
    assert answer.status_code == 200 and answer.json()["priorities"]["source"] == "unavailable"
    assert web.get("/me/preferences", headers=RAVI).status_code == 503


def test_statistics_name_an_area_and_never_a_person_or_a_place(web, monkeypatch):
    sent = []
    monkeypatch.setattr(service.app.state.news, "send", lambda topic, data: sent.append((topic, data)))
    trip = {"start": {"lat": 13.100712, "lon": 77.596345}, "end": {"lat": 13.048412, "lon": 77.620734}}
    web.post("/routes", headers={"X-User-ID": "ravi", "X-Request-ID": "abc123"}, json=trip)
    assert sent == [("trips.recommended", {"from": [13.1, 77.6], "to": [13.05, 77.62], "traffic": "usual", "choices": 2, "clear": True,
                                           "recommended": sent[0][1]["recommended"], "costs_version": 7})]


def test_the_request_id_reaches_routing(web):
    web.post("/routes", headers={"X-Request-ID": "abc123"}, json=TRIP)
    assert service.app.state.routing.metadata["x-request-id"] == "abc123"


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setenv("SMTP_HOST", "pretend")
    monkeypatch.setattr(mail, "send", sent.append)
    return sent


ME = {**RAVI, "X-User-Email": "ravi@example.com"}


def test_send_route_emails_our_own_link_to_the_signed_in_person(web, outbox):
    reply = web.post("/me/send-route", headers=ME, json={**TRIP, "stops": [STOP], "traffic": "usual"})
    assert reply.json() == {"sent": True}
    message = outbox[0]
    text = message.get_body(("plain",)).get_content()
    assert message["To"] == "ravi@example.com" and "Fewer crashes: 25 min, 5.0 km" in text
    assert "waypoints=13.080000,77.610000" in text and "13.1000, 77.6000" in text       # no place service, so the position is used


@pytest.mark.parametrize("extra", [{"email": "someone@else.com"}, {"to": "someone@else.com"}, {"link": "https://bad.example"}, {"note": "buy now"}])
def test_send_route_refuses_an_address_a_link_or_any_text(web, outbox, extra):
    assert web.post("/me/send-route", headers=ME, json={**TRIP, "stops": [STOP], **extra}).status_code == 422 and not outbox


def test_send_route_refuses_stops_that_are_not_ours(web, outbox):
    made_up = {"lat": 13.09, "lon": 77.6}
    assert web.post("/me/send-route", headers=ME, json={**TRIP, "stops": [made_up]}).status_code == 409
    assert web.post("/me/send-route", headers=ME, json={**TRIP, "stops": [STOP] * 4}).status_code == 422 and not outbox


def test_send_route_when_email_fails_or_is_not_set_up(web, monkeypatch, caplog):
    body = {**TRIP, "stops": [STOP]}
    assert web.post("/me/send-route", headers=ME, json=body).status_code == 503
    monkeypatch.setenv("SMTP_HOST", "pretend")

    def broken(message):
        raise ConnectionRefusedError
    monkeypatch.setattr(mail, "send", broken)
    with caplog.at_level("INFO"):
        assert web.post("/me/send-route", headers=ME, json=body).status_code == 503
    assert "ravi" not in caplog.text and "13.1" not in caplog.text       # no address, user or place in the log


def test_a_clear_message_when_routing_is_down(monkeypatch):
    monkeypatch.setenv("ROUTING_ADDR", "127.0.0.1:1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(service.app) as client:
        reply = client.post("/routes", json=TRIP)
        assert reply.status_code == 503 and "Try again" in reply.json()["detail"]
        assert client.get("/ready").status_code == 503


def test_wrong_requests_from_routing_become_400(web):
    class Refuses:
        async def FindRoutes(self, *_, **__):
            raise grpc.aio.AioRpcError(grpc.StatusCode.INVALID_ARGUMENT, None, None, "start is outside the map area")
    service.app.state.routing = Refuses()
    reply = web.post("/routes", json=TRIP)
    assert reply.status_code == 400 and reply.json()["detail"] == "Start is outside the map area."
