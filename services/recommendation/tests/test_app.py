"""The web API with a pretend routing service and a pretend place to save what people told us."""
import contextlib

import grpc
import pytest
from fastapi.testclient import TestClient

from services.recommendation import app as service
from services.recommendation import mail, store

pb = service.routing_pb2
TRIP = {"start": {"lat": 13.1, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.62}}
RAVI, ASHA, NEW = {"X-User-ID": "ravi"}, {"X-User-ID": "asha"}, {"X-User-ID": "new"}
QUIET, FAST = ["quietest", "cleanest", "fastest", "shortest"], ["fastest", "cleanest", "shortest", "quietest"]
STOP = {"lat": 13.08, "lon": 77.61}


def route(tags, minutes, metres, pm, crashes, noisy, stops=(), via=()):
    return pb.Route(tags=tags, metres=metres, totals=pb.Totals(minutes=minutes, pm25_low=pm, pm25_high=pm, crashes=crashes, noisy_minutes=noisy),
                    change=pb.Change(time=minutes / 20 - 1, pm25=pm / 100 - 1, crashes=crashes / 10 - 1, noise=noisy / 10 - 1, different=True),
                    line_lat=[13_100_000, 13_050_000], line_lon=[77_600_000, 77_620_000], stops=stops, via=via)


class PretendRouting:
    asked = None

    async def FindRoutes(self, ask, timeout, metadata):
        self.asked, self.metadata = ask, dict(metadata)
        routes = [route(["fastest", "shortest", "quietest", "cleanest"], 20, 5000, 100, 10, 10)]
        if ask.limit >= 0.25:                   # the plan's example: 25% longer, much quieter and a bit cleaner
            routes = [route(["fastest", "shortest"], 20, 5000, 100, 10, 10), route(["quietest", "cleanest"], 25, 5600, 89, 5, 6, [pb.Point(**STOP)], ["Jakkur Road", "Kogilu Main Road"])]
        return pb.FindRoutesReply(routes=routes, traffic="usual", costs=pb.CostInfo(version=7))


class PretendProfiles:
    broken = False

    def __init__(self):
        self.saved = {}

    async def get(self, user):
        if self.broken:
            raise store.NotSetUp
        return dict(self.saved[user]) if user in self.saved else None

    async def save(self, user, ranking, limit, name=None):
        if self.broken:
            raise store.NotSetUp
        self.saved[user] = {"name": name if name is not None else self.saved.get(user, {}).get("name", ""), "ranking": ranking, "limit": limit}


@pytest.fixture
def web(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT_URL", "http://127.0.0.1:1")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SMTP_HOST", raising=False)
    with TestClient(service.app) as client:
        service.app.state.routing, service.app.state.profiles = PretendRouting(), PretendProfiles()
        service.app.state.profiles.open = service.app.state.profiles.close = contextlib.nullcontext
        yield client
        service.app.state.profiles = store.Profiles("")


def test_two_people_get_different_routes_for_the_same_trip(web):
    web.put("/me/preferences", headers=RAVI, json={"ranking": QUIET, "limit": 0.3})
    web.put("/me/preferences", headers=ASHA, json={"ranking": FAST, "limit": 0.3})
    ravi, asha = (web.post("/routes", headers=who, json=TRIP).json() for who in (RAVI, ASHA))
    assert [r["tags"] for r in ravi["routes"]] == [["quietest", "cleanest"], ["fastest", "shortest"]] and ravi["summary"] == "This is the quietest route within 30% extra time."
    assert [r["tags"] for r in asha["routes"]] == [["fastest", "shortest"], ["cleanest", "quietest"]] and asha["summary"] == "This is the fastest route."
    assert ravi["priorities"]["source"] == "yours" and "reason" not in asha["routes"][0]
    assert [r["via"] for r in ravi["routes"]] == ["Jakkur Road and Kogilu Main Road", ""]
    assert ravi["routes"][0]["reason"] == "5 min longer than the fastest, with about 40% less time on noisy roads and 11% less PM2.5 (estimated)."


def test_a_short_limit_can_leave_one_route_that_wins_everything(web):
    answer = web.post("/routes", json={**TRIP, "priorities": {"ranking": QUIET, "limit": 0.1}}).json()
    assert [r["label"] for r in answer["routes"]] == ["Quietest, cleanest, fastest and shortest"]
    assert answer["summary"] == "No other route within 10% extra time is clearly shorter, quieter or cleaner."


def test_priorities_for_one_search_are_used_and_not_saved(web):
    mine = {"ranking": QUIET, "limit": 0.3}
    answer = web.post("/routes", json={**TRIP, "priorities": mine}).json()
    assert answer["priorities"] == {**mine, "source": "asked"} and answer["routes"][0]["tags"][0] == "quietest"
    web.post("/routes", headers=NEW, json={**TRIP, "priorities": mine})
    assert web.get("/me/preferences", headers=NEW).json()["saved"] is False
    assert web.post("/routes", json={**TRIP, "priorities": {**mine, "limit": 9}}).status_code == 422


def test_nobody_sees_another_persons_answers(web):
    mine = {"name": "Ravi", "ranking": QUIET, "limit": 0.2}
    assert web.put("/me/preferences", headers=RAVI, json=mine).json() == {"saved": True}
    assert web.get("/me/preferences", headers=RAVI).json() == {**mine, "saved": True}
    assert web.get("/me/preferences", headers=NEW).json() == {"name": "", "ranking": ["fastest", "shortest", "quietest", "cleanest"], "limit": 0.2, "saved": False}
    assert web.get("/me/preferences").status_code == 422        # the gateway always says who it is


def test_a_name_can_be_left_alone_or_taken_away(web):
    answers = {"ranking": QUIET, "limit": 0.2}
    for sent, kept in (({"name": "  Ravi "}, "Ravi"), ({}, "Ravi"), ({"name": ""}, "")):
        web.put("/me/preferences", headers=RAVI, json={**answers, **sent})
        assert web.get("/me/preferences", headers=RAVI).json()["name"] == kept
    assert web.put("/me/preferences", headers=RAVI, json={**answers, "name": "x" * 41}).status_code == 422


@pytest.mark.parametrize("body", [
    {"ranking": ["fastest", "fastest", "cleanest", "quietest"], "limit": 0.3}, {"ranking": ["fastest"], "limit": 0.3},
    {"ranking": ["time", "air", "safety", "noise"], "limit": 0.3}, {"ranking": FAST, "limit": 0.9}, {"ranking": FAST, "limit": 0}])
def test_bad_answers_are_refused(web, body):
    assert web.put("/me/preferences", headers=RAVI, json=body).status_code == 422


def test_routes_still_work_when_the_answers_cannot_be_loaded(web):
    service.app.state.profiles.broken = True
    answer = web.post("/routes", headers=RAVI, json=TRIP)
    assert answer.status_code == 200 and answer.json()["priorities"]["source"] == "unavailable"
    assert web.get("/me/preferences", headers=RAVI).status_code == 503


def test_statistics_name_an_area_and_never_a_person_or_a_place(web, monkeypatch):
    sent = []
    monkeypatch.setattr(service.app.state.news, "send", lambda topic, data: sent.append((topic, data)))
    trip = {"start": {"lat": 13.100712, "lon": 77.596345}, "end": {"lat": 13.048412, "lon": 77.620734}, "priorities": {"ranking": QUIET, "limit": 0.3}}
    web.post("/routes", headers={"X-User-ID": "ravi", "X-Request-ID": "abc123"}, json=trip)
    assert sent == [("trips.recommended", {"from": [13.1, 77.6], "to": [13.05, 77.62], "traffic": "usual", "choices": 2, "wish": "quietest",
                                           "recommended": ["quietest", "cleanest"], "costs_version": 7})]


def test_routes_without_tags_keep_their_order(web):
    """For the few seconds of an update in which routing is still the older version."""
    class Older(PretendRouting):
        async def FindRoutes(self, *a, **k):
            reply = await super().FindRoutes(*a, **k)
            for r in reply.routes:
                del r.tags[:]
            return reply
    service.app.state.routing = Older()
    answer = web.post("/routes", json={**TRIP, "priorities": {"ranking": QUIET, "limit": 0.3}})
    assert answer.status_code == 200 and [r["minutes"] for r in answer.json()["routes"]] == [20, 25]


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
ASK = {**TRIP, "tags": ["quietest", "cleanest"], "stops": [STOP], "limit": 0.3}


def test_the_link_has_the_places_that_the_person_chose(web):
    """The line on our map begins at the nearest road. Google should get the place itself, and find the way out on its own."""
    trip = {"start": {"lat": 13.1012, "lon": 77.6034}, "end": {"lat": 13.0489, "lon": 77.6211}}
    quiet, fast = web.post("/routes", json={**trip, "priorities": {"ranking": QUIET, "limit": 0.3}}).json()["routes"]
    for r in (quiet, fast):
        assert "origin=13.101200,77.603400&destination=13.048900,77.621100" in r["google"]
    assert quiet["google"].endswith("&waypoints=13.080000,77.610000") and "one stop" in quiet["expect"]
    assert "waypoints" not in fast["google"] and "is 5.0 km" in fast["expect"]


def test_send_route_emails_our_own_link_to_the_signed_in_person(web, outbox):
    reply = web.post("/me/send-route", headers=ME, json={**ASK, "traffic": "usual"})
    assert reply.json() == {"sent": True}
    message = outbox[0]
    text = message.get_body(("plain",)).get_content()
    assert message["To"] == "ravi@example.com" and "Quietest and cleanest: 25 min, 5.6 km, via Jakkur Road and Kogilu Main Road" in text
    assert "waypoints=13.080000,77.610000" in text and "13.1000, 77.6000" in text       # no place service, so the position is used


@pytest.mark.parametrize("extra", [{"email": "someone@else.com"}, {"to": "someone@else.com"}, {"link": "https://bad.example"}, {"note": "buy now"}])
def test_send_route_refuses_an_address_a_link_or_any_text(web, outbox, extra):
    assert web.post("/me/send-route", headers=ME, json={**ASK, **extra}).status_code == 422 and not outbox


@pytest.mark.parametrize("wrong, status", [
    ({"stops": [{"lat": 13.09, "lon": 77.6}]}, 409),            # not a stop of ours
    ({"stops": []}, 409),
    ({"tags": ["fastest", "shortest"]}, 409),                   # that route has no stops
    ({"tags": ["quietest"]}, 409),                              # the tags have moved since they searched
    ({"tags": ["safest"]}, 422),
    ({"stops": [STOP] * 4}, 422),
])
def test_send_route_only_sends_a_route_that_is_still_ours(web, outbox, wrong, status):
    assert web.post("/me/send-route", headers=ME, json={**ASK, **wrong}).status_code == status and not outbox


def test_send_route_when_email_fails_or_is_not_set_up(web, monkeypatch, caplog):
    assert web.post("/me/send-route", headers=ME, json=ASK).status_code == 503
    monkeypatch.setenv("SMTP_HOST", "pretend")

    def broken(message):
        raise ConnectionRefusedError
    monkeypatch.setattr(mail, "send", broken)
    with caplog.at_level("INFO"):
        assert web.post("/me/send-route", headers=ME, json=ASK).status_code == 503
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
