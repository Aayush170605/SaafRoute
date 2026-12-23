"""Finds roads and places in what people write: other spellings, short names and Kannada.

No model is used here. It compares letters, so it is quick, free, and gives the same answer every time.
"""
import re
from functools import lru_cache

from rapidfuzz import fuzz

# One road, several names. The left side is what people write.
OTHER_NAMES = {"orr": "outer ring road", "bb road": "bellary road", "airport road": "bellary road", "nh 44": "bellary road", "nh44": "bellary road",
               "kia road": "bellary road", "db pura road": "doddaballapur road", "doddaballapura road": "doddaballapur road", "new bel": "new bel road"}
SPELLINGS = {"rd": "road", "ballari": "bellary", "hennuru": "hennur", "bagaluru": "bagalur", "amruthahalli": "amrutahalli", "hebbala": "hebbal",
             "yalahanka": "yelahanka", "nagara": "nagar", "nagawara": "nagavara", "kannuru": "kannur", "dinnuru": "dinnur", "rt": "r t", "ms": "m s"}
# Words that don't tell one road from another
COMMON = set("""road main cross street layout nagar block stage phase flyover underpass ramp service bus stop gate junction new old park colony temple
school hospital college railway station and of the 1st 2nd 3rd bridge circle towards parallel access city central water work market lake police way house
church tank gardens garden village town area north south east west enclave extension residency studio""".split())
# Kannada names of roads that aren't named after a place on our map. The places bring their own Kannada names from OpenStreetMap.
KANNADA = {"ಬಳ್ಳಾರಿ": "Bellary Road", "ವರ್ತುಲ": "Outer Ring Road", "ದೊಡ್ಡಬಳ್ಳಾಪುರ": "Doddaballapur Road", "ಕೆಂಪೇಗೌಡ": "Kempegowda Road",
           "ಹೆಸರಘಟ್ಟ": "Hesarghatta Road", "ಬಾಗಲೂರ": "Bagalur Road", "ಬಿಇಎಲ್": "BEL Road", "ಸಂಜಯನಗರ": "Sanjaynagar Main Road", "ರಾಚೇನಹಳ್ಳಿ": "Rachenahalli Main Road"}
SURE, CLEAR_LEAD = 95, 5        # a match this good, and this much better than the next one, needs no further question


PART_OF_A_ROAD = re.compile(r"\b(flyover|underpass|bridge|ramp|service (road|lane))\b", re.I)


@lru_cache(20_000)
def spoken(name):
    """The road that a person would say when they tell somebody the way: "Bellary Road; Hebbal Flyover" -> "Bellary Road".
    Empty for a name that every neighbourhood has, such as "3rd Cross Road" or "Service Road"."""
    for one in (name or "").split(";"):
        road, *more = PART_OF_A_ROAD.split(one.strip(), 1)
        if more:                                        # only what comes before the flyover, and only if that is a road itself
            road = "".join(re.findall(r"^.*\b(?:road|street|avenue|marg)\b", road, re.I))
        if road and not road[0].isdigit():
            return road.strip()
    return ""


@lru_cache(20_000)
def simple(name):
    """"Hennuru - Bagaluru Rd." -> "hennur bagalur road" """
    words = " ".join(SPELLINGS.get(w, w) for w in re.sub(r"[^\w]+", " ", name.lower()).split())
    return OTHER_NAMES.get(words, words)


def alike(a, b):
    """0 to 100. The order of the words doesn't matter much."""
    a, b = simple(a), simple(b)
    return max(fuzz.ratio(a, b), fuzz.token_sort_ratio(a, b) - 2)


def closest(wanted, names, most=5, at_least=60):
    """-> [(name, score)], best first"""
    scored = sorted(((n, round(alike(wanted, n))) for n in names), key=lambda x: (-x[1], x[0]))
    return [x for x in scored[:most] if x[1] >= at_least]


def find_place(wanted, places):
    """The place that people most likely mean, or None. Areas come before a bus stop with the same name."""
    best = max(places, key=lambda p: (alike(wanted, p["name"]), p["kind"] == "area", -len(p["name"])), default=None)
    return best if best and alike(wanted, best["name"]) >= 80 else None


def roots(names):
    """The words that make a name special: "Kogilu Main Road" -> "kogilu" """
    return {w for n in names for w in simple(n).split() if len(w) >= 4 and w not in COMMON and not w[0].isdigit()}


def kannada_roots(places):
    """{first word without its last vowel sign: English name}. Endings change in Kannada: Hebbala, Hebbalada, Hebbaladalli."""
    found = dict(KANNADA)
    for p in places:
        first = (p.get("kannada") or "").split(" ")[0]
        while first and not first[-1].isalpha():
            first = first[:-1]
        if len(first) >= 4:
            found.setdefault(first, p["name"])
    return found


def mentioned(text, road_names, places):
    """Which of our roads and areas does this text name? An empty list means it is about somewhere else."""
    ours = roots([*road_names, *(p["name"] for p in places if p["kind"] == "area")])
    words = simple(text).split()
    line = f" {' '.join(words)} "
    found = {w for w in words if w in ours}
    # Whole names too, because "RT Nagar" and "HMT Main Road" have no special word that is long enough
    whole = [*(p["name"] for p in places if p["kind"] == "area"), *(n for n in road_names if not n[0].isdigit())]
    found |= {simple(n) for n in whole if len(simple(n)) >= 6 and " " in simple(n) and set(simple(n).split()) - COMMON and f" {simple(n)} " in line}
    found |= {"outer ring road"} if "outer ring" in " ".join(words) or "orr" in words else set()
    found |= {b for w in words if len(w) >= 6 and w not in found for b in ours if abs(len(w) - len(b)) <= 2 and fuzz.ratio(w, b) >= 88}     # spelling mistakes
    found |= {english for root, english in kannada_roots(places).items() if root in text}
    return sorted(found)
