"""Crash risk for every road, from real police reports (Karnataka State Police, 2016 to 2023).

Three problems in the data, and what we do about them:
1. Some coordinates are placeholders, one point reused for crashes on many different roads. Dropped.
2. Some police stations rarely record coordinates (Yelahanka 12%, Yeshwanthapura 92%). A road in
   Yelahanka would look safe only because its crashes aren't on the map. So we compare each road with
   how many *mapped* crashes its station should have shown.
3. Most roads have no crash at all. That is luck as well as safety, so each road is pulled towards the
   average for its type. This is called shrinkage.
"""
import zipfile

import geopandas as gpd
import numpy as np
import pandas as pd
import requests
from scipy.spatial import cKDTree

from . import config

FOLDER = config.RAW / "ksp_crashes"
SOURCE = ("https://raw.githubusercontent.com/bhavitha-jayaprakash/Geospatial-Machine-Learning-Model-for-"
          "Karnataka-Road-Accident-Severity-2016-2023/HEAD/AccidentReports.zip")
YEARS = 8                      # 2016 to 2023
INJURY = ["Fatal", "Grievous Injury", "Simple Injury"]
WINDOW_METRES = 250            # look 250 m each way: the police call a 500 m stretch a black spot
SNAP_METRES = 50               # a crash further than this from any road isn't used


def download():
    file = FOLDER / "AccidentReports.zip"
    if file.exists():
        return
    FOLDER.mkdir(parents=True, exist_ok=True)
    reply = requests.get(SOURCE, timeout=120)
    reply.raise_for_status()
    file.write_bytes(reply.content)


def load():
    """All reports, with only the columns we need. The free-text columns stay in the raw file."""
    with zipfile.ZipFile(FOLDER / "AccidentReports.zip") as archive, archive.open("AccidentReports.csv") as file:
        table = pd.read_csv(file, encoding="cp1252", encoding_errors="replace", low_memory=False,
                            usecols=["UNITNAME", "Year", "Severity", "Accident_Classification",
                                     "Accident_Road", "Latitude", "Longitude"])
    table.columns = ["station", "year", "kind", "severity", "road_text", "lat", "lon"]
    return table


def placeholder(points):
    """True where one exact point is reused by 5 or more crashes that name mostly different roads."""
    text = points["road_text"].fillna("").str.lower().str.strip()
    groups = text.groupby([points["lat"], points["lon"]])
    return (groups.transform("size") >= 5) & (groups.transform("nunique") / groups.transform("size") > 0.7)


def prepare(table):
    """-> (mapped injury crashes in our box, share of crashes each station maps)."""
    injury = table[table["severity"].isin(INJURY) & table["kind"].eq("Road Accidents")].copy()
    injury["mapped"] = injury["lat"].between(12.7, 13.5) & injury["lon"].between(77.3, 78.0)
    fake = injury["mapped"] & placeholder(injury)
    injury.loc[fake, "mapped"] = False
    mapped_share = injury.groupby("station")["mapped"].mean()
    west, south, east, north = config.BOX
    here = injury[injury["mapped"] & injury["lat"].between(south, north) & injury["lon"].between(west, east)]
    return here.reset_index(drop=True), mapped_share


def middle_points(edges):
    points = edges.geometry.to_crs(config.METRES).interpolate(0.5, normalized=True)
    return np.column_stack([points.x, points.y])


def snap(crashes, edges):
    """Attach each crash to its nearest road. Returns the crash points in metres and the road type."""
    points = gpd.GeoDataFrame(crashes, geometry=gpd.points_from_xy(crashes["lon"], crashes["lat"]),
                              crs=4326).to_crs(config.METRES)
    roads = edges[["road_type", "geometry"]].to_crs(config.METRES)
    joined = points.sjoin_nearest(roads, max_distance=SNAP_METRES, distance_col="gap")
    return joined[~joined.index.duplicated()]


def risk(edges, crashes, mapped_share):
    """Expected recorded injury crashes a year on each road segment, one direction."""
    crashes = snap(crashes, edges)
    where = np.column_stack([crashes.geometry.x, crashes.geometry.y])
    middle = middle_points(edges)

    # Each road belongs to the police station of the crash nearest to it.
    _, nearest = cKDTree(where).query(middle)
    share = mapped_share.reindex(crashes["station"].to_numpy()[nearest]).to_numpy()
    km = edges["length"].to_numpy() / 1000
    seen_km = km * share * YEARS       # km-years of road whose crashes would show up on the map

    kinds, crash_kinds = edges["road_type"].to_numpy(), crashes["road_type"].to_numpy()
    expected_near, seen_near = np.zeros(len(edges)), np.zeros(len(edges))
    rate = {}
    for kind in config.PM_A:
        roads, hits = kinds == kind, crash_kinds == kind
        rate[kind] = hits.sum() / seen_km[roads].sum()                 # crashes per km per year
        if not hits.any():
            continue
        tree = cKDTree(middle[roads])
        groups = tree.query_ball_point(middle[roads], WINDOW_METRES)
        local = seen_km[roads]
        expected_near[roads] = rate[kind] * np.array([local[g].sum() for g in groups])
        seen_near[roads] = cKDTree(where[hits]).query_ball_point(middle[roads], WINDOW_METRES, return_length=True)

    # How far to trust local counts. If counts vary more than chance alone, trust them more (smaller k).
    extra = ((seen_near - expected_near) ** 2 - expected_near).sum()
    k = float((expected_near ** 2).sum() / max(extra, 1e-9))
    adjustment = (seen_near + k) / (expected_near + k)
    per_km = np.array([rate[kind] for kind in kinds])
    details = {"rate_per_km_year": {a: round(float(b), 3) for a, b in rate.items()}, "k": round(k, 2),
               "crashes_used": int(len(crashes))}
    return km * per_km * adjustment, details


def forecast_check(edges, crashes, mapped_share, train_until=2021):
    """Does risk learned up to 2021 point to where the 2022 and 2023 crashes happened?

    Returns the share of later crashes on the "riskiest" 2%, 5% and 10% of road length, for our model
    and for a simple guess that only knows the road type.
    """
    old, new = crashes[crashes["year"] <= train_until], crashes[crashes["year"] > train_until]
    learned, details = risk(edges, old, mapped_share)
    later = snap(new, edges)
    _, road = cKDTree(middle_points(edges)).query(np.column_stack([later.geometry.x, later.geometry.y]))
    metres = edges["length"].to_numpy()

    def caught(score, part):
        order = np.argsort(-score, kind="stable")
        top = np.zeros(len(edges), dtype=bool)
        top[order[np.cumsum(metres[order]) <= part * metres.sum()]] = True
        return float(top[road].mean())

    by_type = edges["road_type"].map(details["rate_per_km_year"]).to_numpy()
    tie_break = np.random.default_rng(42).random(len(edges)) * 1e-6
    guess = by_type + tie_break
    return {"later crashes": len(later),
            **{f"riskiest {part:.0%}": {"model": round(caught(learned / metres, part), 3),
                                        "road type only": round(caught(guess, part), 3)}
               for part in (0.02, 0.05, 0.10)}}


if __name__ == "__main__":
    from . import build                  # here and not at the top, because build uses this file
    roads_table = gpd.read_parquet(build.ROADS)
    reports = load()
    west, south, east, north = config.BOX
    in_box = reports[reports["lat"].between(south, north) & reports["lon"].between(west, east)]
    mapped, share = prepare(reports)
    _, facts = risk(roads_table, mapped, share)
    print(f"{len(reports):,} reports, {len(in_box):,} with coordinates in our map area")
    print(f"{len(mapped):,} left after keeping only road crashes with an injury and dropping placeholder points")
    print(f"{facts['crashes_used']:,} within {SNAP_METRES} m of a road we have")
    print("Injury crashes per km a year, one direction:", facts["rate_per_km_year"], "k =", facts["k"])
    print("Share of injury crashes with usable coordinates, by station:")
    near = mapped["station"].value_counts().head(10).index
    print(share[near].round(2).to_string())
    print("Learn from 2016-2021, then look at 2022-2023:")
    for name, value in forecast_check(roads_table, mapped, share).items():
        print(f"  {name}: {value}")
