"""The whole system, through the front door, with a real sign-in. Run ./start.sh with Docker first, then:

    .venv/bin/python -m pytest -q tests/e2e

It signs in the way a browser does: Keycloak's own page, a one-time code and PKCE. It uses the demo accounts, and
one new account that it deletes again. Run it without a real mail account in .env, so Mailpit catches the emails.
"""
import base64
import hashlib
import html
import re
import secrets
import time
from urllib.parse import parse_qs, urlparse

import pytest
import requests

from deploy.keycloak import setup

WEB, KEYCLOAK, MAILPIT = "http://localhost:8000", "http://localhost:8180/realms/saafroute", "http://localhost:8126"
PASSWORD = "local-only-demo"
YELAHANKA, MANYATA = {"lat": 13.1007, "lon": 77.5963}, {"lat": 13.0484, "lon": 77.6207}
RAVI = {"name": "Ravi", "ranking": ["quietest", "cleanest", "fastest", "shortest"], "limit": 0.3}
ASHA = {"name": "Asha", "ranking": ["fastest", "cleanest", "quietest", "shortest"], "limit": 0.1}


def running():
    try:
        return requests.get(f"{WEB}/api/config", timeout=2).json()["sign_in"] is not None
    except (requests.RequestException, ValueError, KeyError):
        return False


pytestmark = pytest.mark.skipif(not running(), reason="start ./start.sh with Docker first")


def like_a_browser(web, reply):
    """Keycloak's cookies are "secure only". Browsers still send those to http://localhost, but requests doesn't."""
    for cookie in web.cookies:
        cookie.secure = False
    return reply


def get_code(web, challenge=None, address=f"{WEB}/"):
    ask = {"client_id": "web", "response_type": "code", "scope": "openid email", "redirect_uri": address, "state": "s"}
    if challenge:
        ask |= {"code_challenge": challenge, "code_challenge_method": "S256"}
    return like_a_browser(web, web.get(f"{KEYCLOAK}/protocol/openid-connect/auth", params=ask, timeout=20, allow_redirects=False))


def sign_in(email, password=PASSWORD, new=False):
    web, secret = requests.Session(), secrets.token_urlsafe(48)
    page = get_code(web, base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).rstrip(b"=").decode())
    if new:
        link = html.unescape(re.search(r'href="([^"]*registration[^"]*)"', page.text).group(1))
        page = like_a_browser(web, web.get(f"http://localhost:8180{link}", timeout=20))
        fields = {"email": email, "password": password, "password-confirm": password}
    else:
        fields = {"username": email, "password": password}
    form = html.unescape(re.search(r'<form[^>]*action="([^"]+)"', page.text).group(1))
    back = like_a_browser(web, web.post(form, data=fields, timeout=20, allow_redirects=False))
    code = parse_qs(urlparse(back.headers["Location"]).query)["code"][0]
    swap = {"grant_type": "authorization_code", "client_id": "web", "code": code, "redirect_uri": f"{WEB}/"}
    wrong = requests.post(f"{KEYCLOAK}/protocol/openid-connect/token", data={**swap, "code_verifier": "x" * 48}, timeout=20)
    assert wrong.status_code == 400                     # a stolen code is useless without the secret
    # That wrong try used up the code, so get a new one. The sign-in session makes this instant.
    again = get_code(web, base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()).rstrip(b"=").decode())
    code = parse_qs(urlparse(again.headers["Location"]).query)["code"][0]
    reply = requests.post(f"{KEYCLOAK}/protocol/openid-connect/token", data={**swap, "code": code, "code_verifier": secret}, timeout=20)
    reply.raise_for_status()
    return reply.json()


@pytest.fixture(scope="module")
def people():
    return {name: sign_in(f"{name}@example.com") for name in ("ravi", "asha", "reviewer")}


@pytest.fixture
def call(people):
    def ask(who, method, path, body=None):
        headers = {"Authorization": f"Bearer {people[who]['access_token']}"} if who else {}
        return requests.request(method, f"{WEB}/api{path}", json=body, headers=headers, timeout=15)
    return ask


def test_the_phase_3_gate_two_people_get_different_routes_for_the_same_trip(call):
    found = 0
    for traffic in ("quiet", "usual", "jammed"):
        picks = {}
        for who, answers in (("ravi", RAVI), ("asha", ASHA)):
            assert call(who, "PUT", "/me/preferences", answers).status_code == 200
            answer = call(who, "POST", "/routes", {"start": YELAHANKA, "end": MANYATA, "traffic": traffic}).json()
            assert answer["priorities"]["source"] == "yours"
            picks[who] = answer["routes"][0]
            assert picks[who]["tags"][0] == answers["ranking"][0]       # what they put first comes first
        found += picks["ravi"]["line"] != picks["asha"]["line"]
    assert found


def test_nobody_sees_another_persons_answers(call):
    call("ravi", "PUT", "/me/preferences", RAVI)
    call("asha", "PUT", "/me/preferences", ASHA)
    assert call("ravi", "GET", "/me/preferences").json() == {**RAVI, "saved": True}
    assert call("asha", "GET", "/me/preferences").json() == {**ASHA, "saved": True}
    assert call(None, "GET", "/me/preferences").status_code == 401


def test_a_new_person_signs_up_with_only_an_email_and_a_password():
    """Any password will do, even a short one (D26). And if no real mail account is set up, nobody may be asked to
    open an email that never arrives (D25)."""
    if not requests.get(f"{WEB}/api/config", timeout=5).json()["test_inbox"]:
        pytest.skip("real email is set up, so a new person must confirm their address first")
    email = f"new-{secrets.token_hex(4)}@example.com"
    admin = setup.open_admin()
    try:
        headers = {"Authorization": f"Bearer {sign_in(email, "123", new=True)['access_token']}"}
        assert requests.get(f"{WEB}/api/me/preferences", headers=headers, timeout=10).json()["saved"] is False
        trip = {"start": YELAHANKA, "end": MANYATA, "traffic": "usual"}
        route = requests.post(f"{WEB}/api/routes", json=trip, headers=headers, timeout=10).json()["routes"][0]
        asked = {**trip, "tags": route["tags"], "stops": route["stops"]}
        assert requests.post(f"{WEB}/api/me/send-route", json=asked, headers=headers, timeout=10).status_code == 200
        sign_in(email, "123")                           # and they can come back later
    finally:
        for user in admin("GET", f"/saafroute/users?email={email}&exact=true"):
            admin("DELETE", f"/saafroute/users/{user['id']}")


def test_nobody_is_left_waiting_for_an_email_that_never_arrives():
    """In a realm of its own (a separate set of accounts), so it can't touch anyone's real account."""
    admin, realm = setup.open_admin(), f"test-{secrets.token_hex(4)}"
    admin("POST", "", {"realm": realm, "enabled": True})
    try:
        here, password = f"/{realm}", [{"type": "password", "value": "123", "temporary": False}]
        for name, waiting_for, has in (("unfinished", ["VERIFY_EMAIL", "UPDATE_PASSWORD"], []), ("unlocked-too-early", ["UPDATE_PASSWORD"], []),
                                       ("waiting", ["VERIFY_EMAIL"], password), ("fine", [], password), ("new-password", ["UPDATE_PASSWORD"], password)):
            admin("POST", f"{here}/users", {"username": name, "enabled": True, "requiredActions": waiting_for, "credentials": has})
        setup.stop_waiting_for_email(admin, here)
        left = {u["username"]: u["requiredActions"] for u in admin("GET", f"{here}/users?briefRepresentation=false")}
        # The first two never got a password, so they are removed and can sign up again. Nobody else is removed.
        assert left == {"waiting": [], "fine": [], "new-password": ["UPDATE_PASSWORD"]}
    finally:
        admin("DELETE", f"/{realm}")


def test_only_the_access_token_opens_the_api(people):
    for kind in ("id_token", "refresh_token"):
        reply = requests.get(f"{WEB}/api/me/preferences", headers={"Authorization": f"Bearer {people['ravi'][kind]}"}, timeout=10)
        assert reply.status_code == 401


def test_keycloak_refuses_a_sign_in_without_pkce_or_to_another_site():
    assert "code_challenge" in requests.utils.unquote(get_code(requests.Session()).headers.get("Location", ""))
    assert get_code(requests.Session(), "x" * 43, "http://bad.example/").status_code == 400


def test_a_report_is_approved_by_a_reviewer_and_never_shows_who_sent_it(call):
    hebbal = {"lat": 13.0382, "lon": 77.5919}
    made = call("ravi", "POST", "/reports", {"kind": "flooded", **hebbal, "note": "e2e test, call 98450"})
    assert made.status_code == 201, made.text
    path = f"/incidents/{made.json()['id']}"
    assert call("asha", "GET", "/incidents/waiting").status_code == 403
    assert call("asha", "POST", f"{path}/approve", {"hours": 1}).status_code == 403
    assert made.json()["id"] in [i["id"] for i in call("reviewer", "GET", "/incidents/waiting").json()]
    # Rejected, so the test leaves nothing on the map.
    assert call("reviewer", "POST", f"{path}/reject").status_code == 200
    assert "98450" not in call(None, "GET", "/incidents").text


def test_a_route_is_emailed_to_the_signed_in_person(call):
    trip = {"start": YELAHANKA, "end": MANYATA, "traffic": "usual"}
    answer = call("ravi", "POST", "/routes", trip).json()
    route = answer["routes"][0]
    sent = call("ravi", "POST", "/me/send-route", {**trip, "tags": route["tags"], "stops": route["stops"], "limit": answer["priorities"]["limit"]})
    if sent.status_code == 429:
        pytest.skip("five emails were already sent this hour, so the limit works")
    assert sent.status_code == 200, sent.text
    time.sleep(1)
    newest = requests.get(f"{MAILPIT}/api/v1/messages?limit=1", timeout=10).json()["messages"][0]
    message = requests.get(f"{MAILPIT}/api/v1/message/{newest['ID']}", timeout=10).json()
    assert [t["Address"] for t in message["To"]] == ["ravi@example.com"]
    assert route["google"] in message["Text"] and "near " in message["Text"]
