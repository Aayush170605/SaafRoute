import re

import pytest

from services.recommendation import mail, words

QUIET = ("quietest", "cleanest", "fastest", "shortest")
CLEAN = ("cleanest", "quietest", "fastest", "shortest")


def change(**values):
    return {"time": 0.1, "fumes": 0, "crashes": 0, "noise": 0, "pm25": 0, **values}


def test_the_reason_uses_only_the_numbers_given():
    given = change(fumes=-0.314, crashes=-0.449, noise=-0.2, pm25=0.06)
    text = words.reason(given, 2.4, -0.62, CLEAN)
    assert text == ("2 min longer than the fastest and 0.6 km shorter, with about 31% less exhaust fumes and 20% less time on noisy roads "
                    "(estimated). But 6% more PM2.5.")
    allowed = {"2", "0.6"} | {f"{abs(v):.0%}" for v in given.values()}
    assert set(re.findall(r"\d+(?:\.\d+)?%?", text.replace("PM2.5", ""))) <= allowed


def test_what_matters_most_to_the_person_comes_first():
    text = words.reason(change(fumes=-0.3, crashes=-0.4, noise=-0.5), 3, 0.4, QUIET)
    assert text.index("noisy") < text.index("fumes") and "crashes" not in text and "km" not in text


def test_everything_that_gets_worse_is_told():
    text = words.reason(change(noise=-0.5, pm25=0.06, fumes=0.07, crashes=0.08), 3, 0.4, QUIET)
    assert text.endswith(" But 6% more PM2.5, 7% more exhaust fumes and 8% more recorded crashes.")


def test_small_differences_are_not_mentioned():
    assert words.reason(change(pm25=-0.04, noise=0.03), 0.2, -0.02, CLEAN) == "About the same time as the fastest."


@pytest.mark.parametrize("routes, ranking, expected", [
    ([["quietest"], ["fastest"]], QUIET, "This is the quietest route within 20% extra time."),
    ([["cleanest", "fastest"], ["quietest"]], CLEAN, "This is also the fastest route. No other one within 20% extra time is clearly cleaner."),
    ([["fastest", "quietest"], ["cleanest"]], ("fastest", *QUIET[:2], "shortest"), "This is the fastest route."),
    ([list(QUIET)], QUIET, "No other route within 20% extra time is clearly shorter, quieter or cleaner."),
])
def test_the_summary_says_why(routes, ranking, expected):
    assert words.summary(routes, ranking, 0.2) == expected


def test_a_name_for_a_route():
    assert words.label(["quietest"]) == "Quietest" and words.label(QUIET) == "Quietest, cleanest, fastest and shortest" and words.label([]) == "Route"


def test_google_link():
    link = words.google_link((13.1, 77.5), (13.0, 77.6), [])
    assert link.endswith("origin=13.100000,77.500000&destination=13.000000,77.600000")
    assert "dir_action" not in link         # with it, a phone went from wherever it was, and only to the first stop
    assert words.google_link((1, 2), (3, 4), [(5, 6), (7, 8)]).endswith("&waypoints=5.000000,6.000000%7C7.000000,8.000000")


@pytest.mark.parametrize("km, stops, is_fastest, expected", [
    (11.6, 0, True, "Our route is 11.6 km. Google Maps knows the traffic right now, so it may show another way."),
    (12.7, 1, False, "Google Maps should show 12.7 to 15.2 km, with one stop that keeps you near this route. Just drive past it."),
    (12.7, 2, False, "Google Maps should show 12.7 to 15.2 km, with 2 stops that keep you near this route. Just drive past them."),
    (12.7, 0, False, "Google Maps may show another way. This route has no good place for a stop that would keep you on it."),
])
def test_people_know_what_google_maps_will_show(km, stops, is_fastest, expected):
    assert words.expect(km, stops, is_fastest) == expected
    assert "closed" not in expected and "closed" in words.expect(km, stops, is_fastest, into_closed=True)


def test_an_email_cannot_carry_code_or_extra_headers():
    route = {"label": "Cleanest", "minutes": 12.4, "km": 5.1, "google": "https://www.google.com/maps/dir/?api=1&x=1", "via": "<b>Bellary Road</b>", "expect": "About 5.1 km."}
    message = mail.write("a@example.com", "SaafRoute <x@example.com>", route, "<script>", "B", "why")
    assert "<script>" not in message.get_body(("html",)).get_content()
    assert "&amp;x=1" in message.get_body(("html",)).get_content() and "&x=1" in message.get_body(("plain",)).get_content()
    assert all("About 5.1 km." in message.get_body((kind,)).get_content() for kind in ("html", "plain"))
    with pytest.raises(ValueError):
        mail.write("a@example.com\nBcc: b@example.com", "x@example.com", route, "A", "B", "why")
