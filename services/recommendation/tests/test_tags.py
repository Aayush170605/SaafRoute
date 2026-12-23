import itertools

import pytest

from services.recommendation.tags import TAGS, in_order

FOUND = [["fastest", "cleanest"], ["shortest"], ["quietest"]]           # as routing gives them, the fastest first


def test_the_first_wish_comes_first_and_the_rest_follow_the_persons_order():
    assert in_order(FOUND, ("quietest", "shortest", "cleanest", "fastest")) == [2, 1, 0]
    assert in_order(FOUND, ("cleanest", "quietest", "fastest", "shortest")) == [0, 2, 1]


@pytest.mark.parametrize("ranking", itertools.permutations(TAGS))
def test_rules_that_must_hold_for_every_ranking(ranking):
    order = in_order(FOUND, ranking)
    assert ranking[0] in FOUND[order[0]] and sorted(order) == [0, 1, 2]
    assert in_order([list(TAGS)], ranking) == [0]
    assert in_order([[], []], ranking) == [0, 1]                        # nothing to go by, so nothing moves


@pytest.mark.parametrize("ranking", [(), ("fastest",) * 4, TAGS[:3], ("fastest", "shortest", "quietest", "safest")])
def test_a_broken_ranking_is_refused(ranking):
    with pytest.raises(ValueError):
        in_order(FOUND, ranking)
