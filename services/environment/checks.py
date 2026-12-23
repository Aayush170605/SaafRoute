"""The fixed rules for changing a road (CP-24). Plain code, no model.

The incident agent reads text from strangers, and a language model can be fooled. So nothing it says is believed here. A
proposal must pass these rules, and then a person decides. Only this may happen without a reviewer: two different people
report the same slow road.
"""
import datetime as dt

CLOSED, SLOW = "closed", "slow"
SEVERITY = {"closed": CLOSED, "flooded": CLOSED, "roadwork": SLOW, "crash": SLOW, "slow": SLOW}   # what we expect from each kind. A reviewer can change it
KINDS = tuple(SEVERITY)
A_DAY = dt.timedelta(hours=24)                  # nothing lasts longer. A reviewer can approve it again tomorrow
USUAL = {CLOSED: dt.timedelta(hours=4), SLOW: dt.timedelta(hours=2)}     # if nobody said when it ends (start values)
FURTHEST = 1500                                 # metres along the road, each way
REPORT_REACH, UNNAMED_REACH = 150, 20           # for a point somebody clicked on the map
MOST_CLOSED = 20                                # roads closed at the same time. More than this is a mistake or an attack
SAME_PLACE = 500                                # metres. Two reports this close on one road are about the same thing
TOGETHER = dt.timedelta(hours=2)                # and no longer apart than this
BY_TWO_PEOPLE = dt.timedelta(hours=1)           # how long a slowdown lasts that no reviewer has seen


class Refused(Exception):
    """This change breaks a rule. The text is for the person who sent it."""


def times(severity, starts, ends, now):
    """-> (start, end, remark). A long problem is cut to a day. One that is over, or far away, is refused."""
    remark = ""
    start = max(starts or now, now)
    if start >= now + A_DAY:
        raise Refused("It starts more than a day from now. Send it again on the day.")
    if ends is None:
        end, remark = start + USUAL[severity], "Nobody said when it ends, so this is a guess."
    else:
        end = ends
    if end <= now:
        raise Refused("It is already over.")
    if end <= start:
        raise Refused("It ends before it starts.")
    if end > now + A_DAY:
        end = now + A_DAY
        if ends is not None:
            remark = "It lasts longer than a day. This covers the first 24 hours. Send it again tomorrow."
    return start, end, remark


def fitting_kind(kind, severity):
    """A road that cars can still use isn't "closed", whatever the notice, the model or a reviewer called it."""
    return "slow" if kind == "closed" and severity == SLOW else kind


def change(kind, severity, metres):
    if kind not in KINDS or severity not in (CLOSED, SLOW):
        raise Refused("We don't know this kind of problem.")
    if not 10 <= metres <= FURTHEST:
        raise Refused(f"One problem can cover at most {FURTHEST} metres of road in each direction.")


def room_for_another(severity, closed_now):
    if severity == CLOSED and closed_now >= MOST_CLOSED:
        raise Refused(f"{MOST_CLOSED} roads are closed already. Look at those first.")
