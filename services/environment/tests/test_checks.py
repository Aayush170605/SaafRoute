"""The fixed rules for changing a road (CP-24), and finding names in a text. No database needed."""
import datetime as dt

import pytest

from services.environment import checks, names

NOW = dt.datetime(2026, 12, 22, 10, 0, tzinfo=dt.timezone.utc)
ROADS = ["Jakkur Road", "Jakkur Main Road", "Thanisandra Main Road", "Hennur Bagalur Road", "Hennuru - Bagaluru Road", "Bellary Road", "Outer Ring Road",
         "Kogilu Main Road", "Kogilu Main Road Underpass", "New BEL Road", "BEL Road", "1st Main Road"]
PLACES = [{"name": "Hebbal", "kind": "area", "kannada": "ಹೆಬ್ಬಾಳು"}, {"name": "Hebbal", "kind": "bus stop", "kannada": ""}, {"name": "Yelahanka", "kind": "area", "kannada": "ಯಲಹಂಕ"},
          {"name": "RT Nagar", "kind": "area", "kannada": ""}, {"name": "City Hospital", "kind": "hospital", "kannada": ""}]


def hours(n):
    return NOW + dt.timedelta(hours=n)


@pytest.mark.parametrize("severity, starts, ends, want", [
    ("closed", None, hours(3), (NOW, hours(3))),
    ("closed", hours(-2), hours(3), (NOW, hours(3))),               # it began before we heard of it
    ("closed", hours(2), hours(6), (hours(2), hours(6))),
    ("closed", None, None, (NOW, hours(4))),
    ("slow", hours(1), None, (hours(1), hours(3))),
    ("closed", None, hours(24 * 540), (NOW, hours(24))),            # 18 months of building work: a day at a time
    ("closed", hours(22), None, (hours(22), hours(24))),
])
def test_times_that_are_fine(severity, starts, ends, want):
    assert checks.times(severity, starts, ends, NOW)[:2] == want


@pytest.mark.parametrize("starts, ends, why", [(None, hours(-1), "already over"), (hours(30), hours(33), "Send it again"), (hours(5), hours(4), "before it starts")])
def test_times_that_are_refused(starts, ends, why):
    with pytest.raises(checks.Refused, match=why):
        checks.times("closed", starts, ends, NOW)


@pytest.mark.parametrize("kind, severity, metres", [("closed", "closed", 1501), ("closed", "closed", 0), ("party", "closed", 100), ("closed", "forever", 100)])
def test_changes_outside_the_limits_are_refused(kind, severity, metres):
    with pytest.raises(checks.Refused):
        checks.change(kind, severity, metres)
    checks.change("closed", "closed", 1500)


def test_not_everything_can_be_closed_at_once():
    checks.room_for_another("closed", 19)
    checks.room_for_another("slow", 500)
    with pytest.raises(checks.Refused):
        checks.room_for_another("closed", 20)


@pytest.mark.parametrize("written, road", [
    ("thanisandra main rd", "Thanisandra Main Road"), ("Ballari Road", "Bellary Road"), ("Airport Road", "Bellary Road"), ("ORR", "Outer Ring Road"),
    ("Jakkur Road", "Jakkur Road"), ("Jakkur Main Road", "Jakkur Main Road"), ("Kogilu Main Road", "Kogilu Main Road"), ("BEL Road", "BEL Road"), ("Thanisandra Road", "Thanisandra Main Road"),
])
def test_the_right_road_comes_first(written, road):
    assert names.closest(written, ROADS)[0][0] == road


@pytest.mark.parametrize("name, said", [
    ("Bellary Road", "Bellary Road"), ("Bellary Road; Hebbal Flyover", "Bellary Road"), ("Nagawara Flyover; Outer Ring Road", "Outer Ring Road"),
    ("Yelahanka Road Flyover", "Yelahanka Road"), ("Thanisandra Main Road Railway Underpass", "Thanisandra Main Road"), ("Hebbal Flyover", ""),
    ("Service Road", ""), ("Hebbal Service Road towards Bengaluru", ""), ("3rd Cross Road", ""), ("", ""), (None, "")])
def test_the_name_that_a_person_would_say(name, said):
    assert names.spoken(name) == said


def test_similar_names_are_not_a_sure_match():
    exact, other = names.closest("Jakkur Road", ROADS)[:2]
    assert exact[1] >= names.SURE and exact[1] - other[1] >= names.CLEAR_LEAD
    assert {n for n, score in names.closest("Hennur-Bagalur Road", ROADS) if score >= names.SURE} == {"Hennur Bagalur Road", "Hennuru - Bagaluru Road"}
    assert names.closest("Hosur Road", ROADS) == [] or names.closest("Hosur Road", ROADS)[0][1] < names.SURE


@pytest.mark.parametrize("text, ours", [
    ("Accident on Jakkur Main Road", True), ("Tree down near Hebal flyover, Thanisandara side", True), ("ORR is jammed", True), ("ಹೆಬ್ಬಾಳದ ಬಳಿ ಅಪಘಾತ", True), ("ಬಳ್ಳಾರಿ ರಸ್ತೆ ಬಂದ್", True),
    ("Hosur Road is closed near Electronic City", False), ("ಮೈಸೂರು ರಸ್ತೆ ಬಂದ್", False), ("The main road is closed at the hospital", False), ("", False),
])
def test_which_texts_are_about_our_area(text, ours):
    assert bool(names.mentioned(text, ROADS, PLACES)) == ours


def test_an_area_comes_before_a_bus_stop_with_the_same_name():
    assert names.find_place("hebbal", PLACES)["kind"] == "area" and names.find_place("Koramangala", PLACES) is None


def test_a_road_that_cars_can_use_is_not_called_closed():
    assert checks.fitting_kind("closed", "slow") == "slow"
    assert checks.fitting_kind("closed", "closed") == "closed" and checks.fitting_kind("roadwork", "slow") == "roadwork"
