import itertools

import pytest

from services.recommendation import scoring
from services.recommendation.scoring import air_ratio, recommend, satisfaction, score

FASTEST = dict.fromkeys(scoring.PRIORITIES, 1.0)
R2 = {"time": 1.25, "air": 0.89, "safety": 0.50, "noise": 0.60}         # the example in the plan, section 3.6
RAVI = ("air", "safety", "noise", "time")
ASHA = ("time", "air", "safety", "noise")


def test_ravi_and_asha_get_different_routes_for_the_same_trip():
    assert score(RAVI, FASTEST) == pytest.approx(0.53, abs=0.005)
    assert score(RAVI, R2) == pytest.approx(0.79, abs=0.005)
    ravi, asha = recommend([FASTEST, R2], RAVI, 0.30), recommend([FASTEST, R2], ASHA, 0.10)
    assert (ravi.route, ravi.clear) == (1, True)
    assert (asha.route, asha.clear, asha.scores[1]) == (0, True, None)      # r2 is over her limit


@pytest.mark.parametrize("priority, q, expected", [
    ("time", 1.0, 1), ("time", 1.05, 1), ("time", 1.175, 0.5), ("time", 1.30, 0), ("time", 2, 0),
    ("air", 0.5, 1), ("air", 0.70, 1), ("safety", 1.0, 0.5), ("noise", 1.30, 0), ("noise", 9, 0)])
def test_satisfaction_is_a_straight_line_between_two_points(priority, q, expected):
    assert satisfaction(priority, q) == pytest.approx(expected)


def test_no_clear_difference_picks_the_quicker_one_and_names_the_other():
    slower = {**FASTEST, "time": 1.10, "air": 0.95}
    choice = recommend([FASTEST, slower], RAVI, 0.30)
    assert abs(choice.scores[0] - choice.scores[1]) <= scoring.CLOSE
    assert (choice.route, choice.clear, choice.rival) == (0, False, 1)


def test_a_route_is_not_called_cleaner_when_the_two_factors_disagree():
    assert air_ratio(95, 104, 100, 100) == 1.0
    assert air_ratio(100, 90, 100, 100) == 1.0
    assert air_ratio(89, 93, 100, 100) == 0.93          # both agree, so claim the smaller gain
    assert air_ratio(104, 109, 100, 100) == 1.04


def test_a_fastest_route_with_none_of_something():
    assert scoring.ratio(0, 0) == 1.0
    assert satisfaction("noise", scoring.ratio(3, 0)) == 0      # going from none to some is never good


@pytest.mark.parametrize("ranking", itertools.permutations(scoring.PRIORITIES))
def test_rules_that_must_hold_for_every_ranking(ranking):
    better_everywhere = {"time": 1.0, "air": 0.7, "safety": 0.7, "noise": 0.7}
    assert recommend([FASTEST, better_everywhere], ranking, 0.1).route == 1
    assert recommend([FASTEST, {**R2, "time": 1.31}], ranking, 0.30).route == 0      # never over the limit
    assert recommend([FASTEST], ranking, 0.05).route == 0
    assert 0 <= score(ranking, R2) <= 1


@pytest.mark.parametrize("ranking", [(), ("time",) * 4, ("time", "air", "safety"), ("time", "air", "safety", "speed")])
def test_a_broken_ranking_is_refused(ranking):
    with pytest.raises(ValueError):
        recommend([FASTEST], ranking, 0.3)
