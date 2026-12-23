"""The trip assistant and the MCP server with a pretend model and a pretend SaafRoute"""
import asyncio
import datetime as dt
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp import Client

from services.agents import api, assistant, mcp_server, model, tools

NOW = dt.datetime(2026, 12, 22, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30)))
PLACES = {"Jakkur": {"name": "Jakkur", "kind": "area", "lat": 13.08, "lon": 77.61}, "Hebbal": {"name": "Hebbal", "kind": "area", "lat": 13.036, "lon": 77.597}}
ROUTES = {"summary": "This is the quietest route within 20% extra time.", "data": {"old": False}, "routes": [
    {"tags": ["quietest", "cleanest"], "label": "Quietest and cleanest", "minutes": 11.0, "km": 4.5, "via": "Kogilu Main Road", "google": "g2",
     "reason": "1 min longer than the fastest, with about 12% less PM2.5 (estimated).", "change": {"time": 0.1, "pm25": -0.12}},
    {"tags": ["fastest", "shortest"], "label": "Fastest and shortest", "minutes": 10.0, "km": 5.0, "via": "", "google": "g1"}]}
EMPTY = {"want": "route", "start": "Jakkur", "end": "Hebbal", "leave": None, "limit_percent": None, "limit_minutes": None, "ranking": []}


class PretendPublic:
    def __init__(self):
        self.asked = []

    def find_place(self, name):
        return PLACES.get(name)

    def plan_routes(self, start, end, ranking=None, limit=None, departure=None):
        self.asked.append({"ranking": ranking, "limit": limit, "departure": departure})
        return ROUTES

    def best_departure_time(self):
        hours = [{"time": f"2026-12-22T{h:02}:00+05:30", "pm25": 40, "traffic": "usual", "breathed": b} for h, b in ((9, 0), (10, -0.1), (11, -0.3))]
        return {"hours": hours, "best": 2, "based_on": "A forecast."}

    def list_incidents(self):
        return [{"road_name": "Jakkur Road", "kind": "roadwork", "severity": "slow", "starts_at": "2026-12-22T08:00:00+05:30", "ends_at": "2026-12-22T18:00:00+05:30"}]

    def close(self):
        pass


def answer(**change):
    public = PretendPublic()
    return assistant.answer(assistant.Ask(**{**EMPTY, **change}), public, NOW), public


def test_a_trip_with_a_limit_in_minutes():
    got, public = answer(ranking=["quietest"], limit_minutes=2, leave="2026-12-22T17:30")
    order = ["quietest", "fastest", "shortest", "cleanest"]
    assert public.asked[1] == {"ranking": order, "limit": 0.2, "departure": "2026-12-22T17:30:00+05:30"}        # 2 of 10 minutes
    assert got["understood"] == ["From Jakkur", "To Hebbal", "Leaving 5:30 pm", "First the quietest", "At most 2 min longer (we use 20%)"]
    assert got["save"] == {"ranking": order, "limit": 0.2} and got["trip"]["answer"] is ROUTES
    assert got["reply"] == ("Quietest and cleanest: 11 min, 4.5 km, via Kogilu Main Road. 1 min longer than the fastest, with about 12% less PM2.5 (estimated). "
                            "This is the quietest route within 20% extra time.")


def test_asking_for_the_safest_route_gets_an_honest_answer():
    got, public = answer(ranking=["safest", "cleanest"])
    assert public.asked[0]["ranking"][0] == "cleanest" and got["understood"][-1] == "First the cleanest air" and assistant.NOT_SAFEST in got["reply"]
    assert answer(ranking=["safest"])[0]["save"] is None            # nothing that we could save


@pytest.mark.parametrize("change, reply", [
    ({"start": ""}, "Where does the trip start?"), ({"end": "Mysuru"}, "We don't know"), ({"want": "other"}, "I can find routes"),
    ({"want": "explain", "start": "", "end": ""}, "Which trip do you mean?"), ({"want": "explain"}, "Fastest and shortest: 10 min, 5.0 km. Quietest and cleanest: 1 min longer"),
    ({"want": "problems"}, "Jakkur Road: road work, cars can still pass, until 6 pm."),
    ({"want": "best time"}, "Around 11 am is best: about 30% less PM2.5"), ({"want": "best time", "leave": "2026-12-22T10:20"}, "Leaving around 10 am means about 10% less")])
def test_other_answers(change, reply):
    got, _ = answer(**change)
    assert reply in got["reply"]


@pytest.mark.parametrize("limit, used", [(0, 0.05), (10, 0.1), (500, 0.5), (-3, 0.05)])
def test_strange_limits(limit, used):
    assert answer(limit_percent=limit)[1].asked[0]["limit"] == used


@pytest.mark.parametrize("leave", ["yesterday", "2020-01-01T10:00", "2099-01-01T10:00", None])
def test_times_we_cannot_use_mean_now(leave):
    assert answer(leave=leave)[1].asked[0]["departure"] is None


# --- Over the web ---
class PretendModel:
    says, seen, ready = None, [], True

    def fill_in(self, form, rules, text):
        self.seen.append(text)
        if isinstance(self.says, Exception):
            raise self.says
        return form.model_validate(self.says)

    def close(self):
        pass


@pytest.fixture
def web(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with TestClient(api.app) as client:
        api.app.state.model, api.app.state.public = PretendModel(), PretendPublic()
        PretendModel.seen.clear()
        yield client


ME = {"X-User-ID": "ravi"}


def test_asking_over_the_web_and_a_follow_up(web):
    PretendModel.says = EMPTY
    first = web.post("/assistant", headers=ME, json={"text": "Jakkur to Hebbal", "usual": {"ranking": ["cleanest", "quietest", "fastest", "shortest"], "limit": 0.1}})
    assert first.status_code == 200 and api.app.state.public.asked[0] == {"ranking": ["cleanest", "quietest", "fastest", "shortest"], "limit": 0.1, "departure": None}
    assert first.json()["save"] is None                         # nothing new to save
    web.post("/assistant", headers=ME, json={"text": "and quieter?", "before": first.json()["form"]})
    assert '"start": "Jakkur"' in PretendModel.seen[1] and "Jakkur" not in PretendModel.seen[0].split("<message>")[0]


@pytest.mark.parametrize("problem", [model.Busy(60), model.Unusable("x")])
def test_a_model_that_cannot_help(web, problem):
    PretendModel.says = problem
    got = web.post("/assistant", headers=ME, json={"text": "Jakkur to Hebbal"})
    assert got.status_code == 503 and "search boxes" in got.json()["detail"]


@pytest.fixture
def groq(monkeypatch):
    """A model whose answers are made up here: (status, headers) for each model name -> what was asked, in order"""
    asked, says = [], {}

    def reply(request):
        name = json.loads(request.content)["model"]
        asked.append(name)
        status, headers = says.get(name, (200, {}))
        return httpx.Response(status, headers=headers, json={"choices": [{"message": {"content": json.dumps(EMPTY)}}]})
    monkeypatch.setenv("GROQ_API_KEY", "pretend")
    for setting in ("MODEL_PROVIDER", "ASSISTANT_MODEL"):
        monkeypatch.setenv(setting, "")

    def make(**settings):
        made = model.Model("assistant", **settings)
        made.web = httpx.Client(base_url="http://groq", transport=httpx.MockTransport(reply))
        return made
    return make, asked, says


def test_a_second_model_answers_when_the_first_has_no_questions_left(groq):
    make, asked, says = groq
    first, second = model.PROVIDERS["groq"]["assistant"]
    says[first] = 429, {"retry-after": "864"}                   # the free plan: 100 questions a day, and one comes back every 14 minutes
    both = make()
    assert both.fill_in(assistant.Ask, "", "").start == "Jakkur" and asked == [first, second]
    both.fill_in(assistant.Ask, "", "")
    assert asked == [first, second, second]                     # it said when to come back, so we don't ask it before that
    says[second] = 503, {}
    with pytest.raises(model.Busy) as busy:
        both.fill_in(assistant.Ask, "", "")
    assert 25 < busy.value.seconds <= 30                        # as soon as one of them is back
    both.back.clear()
    says.clear()
    both.fill_in(assistant.Ask, "", "")
    assert asked[-1] == first                                   # and then the better one is asked first again


def test_one_model_alone_when_we_measure_it(groq, monkeypatch):
    make, asked, says = groq
    says[model.PROVIDERS["groq"]["assistant"][0]] = 429, {}
    with pytest.raises(model.Busy):
        make(stand_by=False).fill_in(assistant.Ask, "", "")
    monkeypatch.setenv("ASSISTANT_MODEL", "mine")
    make().fill_in(assistant.Ask, "", "")
    assert asked == [model.PROVIDERS["groq"]["assistant"][0], "mine"]


def test_trouble_behind_us_and_bad_requests(web, monkeypatch):
    PretendModel.says = EMPTY
    monkeypatch.setattr(api.app.state.public, "plan_routes", lambda *a: (_ for _ in ()).throw(tools.Trouble("The start is outside our map.", known=True)))
    assert web.post("/assistant", headers=ME, json={"text": "Jakkur to Hebbal"}).json() == {"detail": "The start is outside our map."}
    assert web.post("/assistant", headers=ME, json={"text": "x" * 501}).status_code == 422
    assert web.post("/assistant", json={"text": "Jakkur to Hebbal"}).status_code == 422                 # the gateway always says who it is
    assert web.post("/notices", headers=ME, json={"text": "Kogilu Road is closed"}).status_code == 503    # no database here


# --- For AI apps ---
def use(name, **arguments):
    async def run():
        async with Client(mcp_server.server) as client:
            return [t.name for t in (await client.list_tools()).tools], await client.call_tool(name, arguments)
    names, got = asyncio.run(run())
    assert sorted(names) == ["best_departure_time", "explain_route", "list_incidents", "plan_routes"]
    return got


def test_the_mcp_tools(monkeypatch):
    monkeypatch.setattr(mcp_server, "public", PretendPublic())
    got = json.loads(use("plan_routes", start="Jakkur", end="Hebbal", wishes=["cleanest"], max_extra_percent=10).content[0].text)
    assert got["recommended"] == "Quietest and cleanest" and got["routes"][0]["google"] == "g2" and "not live traffic" in got["note"] and "line" not in str(got["routes"])
    assert "Jakkur Road" in use("list_incidents").content[0].text and "30% less" in use("best_departure_time").content[0].text
    assert json.loads(use("explain_route", start="Jakkur", end="Hebbal").content[0].text)["differences_from_fastest"] == {"Quietest and cleanest": {"time": "+10%", "pm25": "-12%"}}
    assert "We don't know" in use("plan_routes", start="Mysuru", end="Hebbal").content[0].text
    assert use("plan_routes", start="Jakkur", end="Hebbal", max_extra_percent=900).is_error


def test_mcp_when_saafroute_is_not_running(monkeypatch):
    monkeypatch.setattr(mcp_server, "public", tools.Public("http://127.0.0.1:9"))
    assert "Is it running?" in use("list_incidents").content[0].text
