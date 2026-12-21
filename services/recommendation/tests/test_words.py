from services.recommendation import words


def change(time=0.1, different=True, **values):
    return {"time": time, "different": different, "fumes": 0, "crashes": 0, "noise": 0, "pm25": 0, **values}


def test_the_reason_uses_only_the_numbers_given():
    assert words.reason(change(fumes=-0.314, crashes=-0.449, noise=-0.2, pm25=0.06), 2.4) == (
        "2 min longer than the fastest, with about 31% less exhaust fumes, 45% fewer recorded crashes "
        "and 20% less time on noisy roads. But 6% more PM2.5.")
    assert words.reason(change(fumes=-0.3), 0.2) == "About the same time as the fastest, with about 30% less exhaust fumes."


def test_a_route_that_loses_on_more_than_it_wins_is_not_suggested():
    poor = change(0.2, crashes=-0.69, noise=0.22, pm25=0.15)
    assert words.suggest([poor]) == 0
    assert words.suggest([poor, change(fumes=-0.2)]) == 2
    assert words.suggest([change(fumes=-0.2, different=False)]) == 0
    assert words.suggest([]) == 0


def test_google_link():
    assert words.google_link((13.1, 77.5), (13.0, 77.6), []).endswith("origin=13.100000,77.500000&destination=13.000000,77.600000")
    assert words.google_link((1, 2), (3, 4), [(5, 6), (7, 8)]).endswith("&waypoints=5.000000,6.000000%7C7.000000,8.000000")


def test_a_clear_message_when_routing_is_down(monkeypatch):
    from fastapi.testclient import TestClient

    from services.recommendation.app import app
    monkeypatch.setenv("ROUTING_ADDR", "127.0.0.1:1")
    with TestClient(app) as web:
        reply = web.post("/api/routes", json={"start": {"lat": 13.1, "lon": 77.6}, "end": {"lat": 13.05, "lon": 77.6}})
        assert reply.status_code == 503 and "Try again" in reply.json()["detail"]
        assert web.get("/api/ready").status_code == 503
