import re

import pytest

from services.recommendation import mail, words
from services.recommendation.scoring import Choice

RAVI = ("air", "safety", "noise", "time")


def change(time=0.1, **values):
    return {"time": time, "fumes": 0, "crashes": 0, "noise": 0, "pm25": 0, **values}


def test_the_reason_uses_only_the_numbers_given():
    given = change(fumes=-0.314, crashes=-0.449, noise=-0.2, pm25=0.06)
    text = words.reason(given, 2.4, RAVI)
    assert text == ("2 min longer than the fastest, with about 31% less exhaust fumes, 45% fewer recorded crashes "
                    "and 20% less time on noisy roads (estimated). But 6% more PM2.5.")
    allowed = {"2"} | {f"{abs(v):.0%}" for v in given.values()}
    assert set(re.findall(r"\d+%?", text.replace("PM2.5", ""))) <= allowed


def test_what_matters_most_to_the_person_comes_first():
    text = words.reason(change(fumes=-0.3, crashes=-0.4, noise=-0.5), 3, ("noise", "safety", "air", "time"))
    assert text.index("noisy") < text.index("crashes") < text.index("fumes")


def test_small_differences_are_not_mentioned():
    assert words.reason(change(pm25=-0.04, noise=0.03), 0.2) == "About the same time as the fastest."


@pytest.mark.parametrize("choice, ranking, expected", [
    (Choice(1, True, None, ()), RAVI, "ranked first"),
    (Choice(1, True, None, ()), ("time", "safety", "air", "noise"), "clean air, which you ranked third"),
    (Choice(0, True, None, ()), ("time", "air", "safety", "noise"), "a short time first"),
    (Choice(0, True, None, ()), RAVI, "don't gain enough on clean air"),
    (Choice(0, False, 1, ()), RAVI, "No clear difference between \u201cFastest\u201d and \u201cCleaner air\u201d"),
])
def test_the_summary_says_why(choice, ranking, expected):
    assert expected in words.summary(["Fastest", "Cleaner air"], [None, change(pm25=-0.1)], choice, ranking, 0.3)


def test_someone_who_never_ranked_anything_is_not_told_they_did():
    changes = [None, change(pm25=-0.1, crashes=-0.2)]
    for route in (0, 1):
        text = words.summary(["Fastest", "Cleaner air"], changes, Choice(route, True, None, ()), RAVI, 0.3, personal=False)
        assert "you" not in text
    assert text == "Only a little slower, and better on clean air and crash risk."


def test_the_summary_when_nothing_else_fits_the_limit():
    assert "within your 10% limit" in words.summary(["Fastest"], [None], Choice(0, True, None, ()), RAVI, 0.1)


def test_google_link():
    assert words.google_link((13.1, 77.5), (13.0, 77.6), []).endswith("origin=13.100000,77.500000&destination=13.000000,77.600000")
    assert words.google_link((1, 2), (3, 4), [(5, 6), (7, 8)]).endswith("&waypoints=5.000000,6.000000%7C7.000000,8.000000")


def test_an_email_cannot_carry_code_or_extra_headers():
    route = {"label": "Cleaner air", "minutes": 12.4, "km": 5.1, "google": "https://www.google.com/maps/dir/?api=1&x=1"}
    message = mail.write("a@example.com", "SaafRoute <x@example.com>", route, "<script>", "B", "why")
    assert "<script>" not in message.get_body(("html",)).get_content()
    assert "&amp;x=1" in message.get_body(("html",)).get_content() and "&x=1" in message.get_body(("plain",)).get_content()
    with pytest.raises(ValueError):
        mail.write("a@example.com\nBcc: b@example.com", "x@example.com", route, "A", "B", "why")
