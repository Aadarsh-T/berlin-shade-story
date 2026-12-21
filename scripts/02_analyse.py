"""Shade where it is needed? Street trees vs. heat-stressed residential blocks in Berlin.

Inputs: data_raw/ (see 01_download.sh). Outputs: data_out/ (CSV, JSON, GeoJSON used by the data story).
All data are in EPSG:25833 (ETRS89 / UTM 33N), so buffers and lengths are in metres.
"""
import glob
import json
import os
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "data_raw", ROOT / os.environ.get("OUT_DIR", "data_out")
OUT.mkdir(exist_ok=True)
CRS = "EPSG:25833"
BUFFER_M = int(os.environ.get("BUFFER_M", 50))         # street trees within 50 m of a block's edge count as "its" trees
RECENT_FROM = 2015     # "recent" planting = planting year 2015 or later
OLD_AGE = 80           # trees aged 80+ years (standalter) = likely replacement need soon
SURVEY_YEAR = 2026


def read(name):
    g = gpd.read_file(RAW / name)
    return g.set_crs(CRS, allow_override=True)


# ---- 1. street trees -------------------------------------------------------
trees = pd.concat([read(Path(f).name) for f in sorted(glob.glob(str(RAW / "strassenbaeume_*.json")))])
trees = trees.drop_duplicates("gisid")
n_all = len(trees)
trees = trees[trees.geometry.notna() & ~trees.geometry.is_empty]
trees["pflanzjahr"] = pd.to_numeric(trees["pflanzjahr"], errors="coerce")
trees["standalter"] = pd.to_numeric(trees["standalter"], errors="coerce")
trees.loc[(trees.pflanzjahr < 1700) | (trees.pflanzjahr > SURVEY_YEAR), "pflanzjahr"] = np.nan
trees["recent"] = trees.pflanzjahr >= RECENT_FROM
trees["old"] = trees.standalter >= OLD_AGE
tree_stats = {
    "trees_downloaded": int(n_all),
    "trees_with_geometry": int(len(trees)),
    "trees_with_planting_year": int(trees.pflanzjahr.notna().sum()),
    "trees_recent": int(trees.recent.sum()),
    "trees_old": int(trees.old.sum()),
}
plant_by_year = trees.pflanzjahr.dropna().astype(int).value_counts().sort_index()
plant_by_year[plant_by_year.index >= 1950].to_csv(OUT / "plantings_per_year.csv", header=["trees"])

# ---- 2. residential blocks: residents + age (2025) + bioclimate rating (2022) ---
blocks = read("ua_einwohnerdichte_2025.json")
bio = read("bj_ua_phk_biokl_siedl_2022.json")[["schl5", "phk_gesamt"]]
blocks = blocks.merge(bio, left_on="schluessel", right_on="schl5", how="left")
age65 = ["alter_65_u70", "alter_70_u75", "alter75_u80", "alter_80plus"]
for c in ["ew2025"] + age65:
    blocks[c] = pd.to_numeric(blocks[c], errors="coerce").fillna(0)
blocks["ew65"] = blocks[age65].sum(axis=1)
res = blocks[blocks.ew2025 > 0].copy()
block_stats = {
    "blocks_total": int(len(blocks)),
    "blocks_with_residents": int(len(res)),
    "residents_total": int(res.ew2025.sum()),
    "residents_65plus": int(res.ew65.sum()),
    "residents_in_rated_blocks": int(res.loc[res.phk_gesamt.notna(), "ew2025"].sum()),
    "rating_values": sorted(res.phk_gesamt.dropna().unique().tolist()),
}

# ---- 3. trees within 50 m of each residential block -------------------------
res["perim_km"] = res.geometry.length / 1000
buf = res[["schluessel", "geometry"]].copy()
buf["geometry"] = res.geometry.buffer(BUFFER_M)
hits = gpd.sjoin(trees[["gisid", "recent", "old", "geometry"]], buf, predicate="within")
cnt = hits.groupby("schluessel").agg(trees=("gisid", "size"), recent=("recent", "sum"), old=("old", "sum"))
res = res.merge(cnt, left_on="schluessel", right_index=True, how="left")
res[["trees", "recent", "old"]] = res[["trees", "recent", "old"]].fillna(0)

res[["schluessel", "ew2025", "ew65", "phk_gesamt", "perim_km", "trees", "recent", "old"]].to_csv(OUT / "blocks.csv", index=False)

# ---- 4. by heat class ------------------------------------------------------
def summarise(df):
    return pd.Series({
        "blocks": len(df),
        "residents": df.ew2025.sum(),
        "residents_65plus": df.ew65.sum(),
        "perimeter_km": df.perim_km.sum(),
        "trees_per_km": df.trees.sum() / df.perim_km.sum(),
        "recent_trees_per_km": df.recent.sum() / df.perim_km.sum(),
        "old_trees_per_km": df.old.sum() / df.perim_km.sum(),
        # resident-weighted: trees per km around the block the average resident lives in
        "trees_per_km_resident_weighted": np.average(df.trees / df.perim_km, weights=df.ew2025),
        "recent_per_km_resident_weighted": np.average(df.recent / df.perim_km, weights=df.ew2025),
    })

by_heat = res.groupby(res.phk_gesamt.fillna("nicht bewertet")).apply(summarise)
by_heat["share_residents"] = by_heat.residents / by_heat.residents.sum()
by_heat["share_65plus"] = by_heat.residents_65plus / by_heat.residents_65plus.sum()
by_heat.to_csv(OUT / "by_heat_class.csv")

# ---- 5. by planning area (LOR Planungsraum 2021) ----------------------------
plr = read("lor_plr_2021.json")
plr_id = [c for c in plr.columns if c.lower() in ("plr_id", "plr_id_2021", "schluessel")][0]
plr_name = [c for c in plr.columns if "name" in c.lower() and "bez" not in c.lower()][0]
cent = res.copy()
cent["geometry"] = res.geometry.representative_point()
cent = gpd.sjoin(cent, plr[[plr_id, plr_name, "bez", "stadtraum_name", "geometry"]], predicate="within")
hot_labels = [v for v in block_stats["rating_values"] if v.startswith("ungünstig") or v.startswith("sehr ungünstig")]
cent["hot"] = cent.phk_gesamt.isin(hot_labels)
# robustness: same comparison inside the inner city only (similar dense urban form)
inner = cent[cent.stadtraum_name == "Innere Stadt"]
by_heat_inner = inner.groupby(inner.phk_gesamt.fillna("nicht bewertet")).apply(summarise)
by_heat_inner.to_csv(OUT / "by_heat_class_inner_city.csv")
# by district (Bezirk)
def dist(d):
    h = d[d.hot]
    return pd.Series({"residents": d.ew2025.sum(), "residents_hot": h.ew2025.sum(),
                      "residents_65plus_hot": h.ew65.sum(),
                      "trees_per_km_hot": h.trees.sum() / h.perim_km.sum() if len(h) else np.nan,
                      "recent_per_km_hot": h.recent.sum() / h.perim_km.sum() if len(h) else np.nan,
                      "trees_per_km_all": d.trees.sum() / d.perim_km.sum()})
by_district = cent.groupby("bez").apply(dist)
by_district["share_hot"] = by_district.residents_hot / by_district.residents
by_district.to_csv(OUT / "by_district.csv")
g = cent.groupby([plr_id, plr_name, "bez"])
area = pd.DataFrame({
    "residents": g.ew2025.sum(),
    "residents_65plus": g.ew65.sum(),
    "residents_hot": g.apply(lambda d: d.loc[d.hot, "ew2025"].sum()),
    "residents_65plus_hot": g.apply(lambda d: d.loc[d.hot, "ew65"].sum()),
    "trees_per_km_hot": g.apply(lambda d: d.loc[d.hot, "trees"].sum() / d.loc[d.hot, "perim_km"].sum() if d.hot.any() else np.nan),
    "recent_per_km_hot": g.apply(lambda d: d.loc[d.hot, "recent"].sum() / d.loc[d.hot, "perim_km"].sum() if d.hot.any() else np.nan),
    "trees_per_km_all": g.trees.sum() / g.perim_km.sum(),
}).reset_index()
med = (res.trees.sum() / res.perim_km.sum())
area["share_hot"] = area.residents_hot / area.residents
# Shade gap: older residents in heat-stressed blocks whose streets have fewer trees than the city average
area["shade_gap_65plus"] = np.where(area.trees_per_km_hot < med, area.residents_65plus_hot, 0)
area = area.sort_values("shade_gap_65plus", ascending=False)
area.to_csv(OUT / "by_planning_area.csv", index=False)

m = plr[[plr_id, plr_name, "geometry"]].merge(area.drop(columns=[plr_name, "bez"]), on=plr_id, how="left")
m["geometry"] = m.geometry.simplify(25)
m.to_crs("EPSG:4326").to_file(OUT / "planning_areas.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)

summary = {"trees": tree_stats, "blocks": block_stats, "city_trees_per_km": med, "hot_labels": hot_labels,
           "params": {"buffer_m": BUFFER_M, "recent_from": RECENT_FROM, "old_age": OLD_AGE}}
json.dump(summary, open(OUT / "summary.json", "w"), ensure_ascii=False, indent=1, default=float)
print(json.dumps(summary, ensure_ascii=False, indent=1, default=float))
print(by_heat.round(2).to_string())
print(by_heat_inner.round(2).to_string())
print(by_district.round(2).to_string())
print(area.head(15).round(1).to_string())
# Sensitivity (buffer 30 m / 100 m) was produced with:
#   BUFFER_M=30 OUT_DIR=sens_30 python3 scripts/02_analyse.py ; BUFFER_M=100 OUT_DIR=sens_100 python3 scripts/02_analyse.py
# and summarised in data_out/sensitivity_buffer.csv (ranking of heat classes unchanged).
