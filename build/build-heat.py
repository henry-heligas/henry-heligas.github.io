#!/usr/bin/env python3
"""Write the two density grids drawn under the home page's cover: where Chicago's residents live and where its jobs
are, per hectare, from the urban-morpho-engine's building-by-building estimates.

Asked for by the owner on 2026-12-15: "a population density, economic activity, or other such heatmap with
building-scale data", then "Do both, as an overlay analysis", each colour at half value so the two add up where both
are high. This script only gathers and grids the engine's numbers; drw draws each grid by a declared ramp
(build/cover/drawings), and the page adds the two images together.

Where the numbers come from (the engine's SQL stage, knowledge_base/execution_configs/core_global):
  * residents: task 01 (dasymetric_buildings_<site>.est_population), each 2020 census block's population spread
    over its dwellings by volume, plus task 01b's residents held at a block with no habitable building
    (dasymetric_blocks_<site>.held_population), put at the block's inside point;
  * jobs: task 05 (buildings_dynamic_densities_<site>.lodes_daytime_workers), each LODES block's jobs spread over its
    workplaces by volume, or over all its buildings where none is classed a workplace. Jobs of a block with no
    building at all are put at the block's inside point.

The engine's Chicago sites overlap, and a site's harvest reaches past its boundary, so a block can appear in several
sites, the ones near their edges cut short. Each block is taken from one site only: the one whose boundary holds the
block's inside point deepest. Only blocks whose inside point lies within the City of Chicago are kept (the engine's
boundaries/chicago_city_limits.geojson). The sums are checked against the census and LODES block totals and printed.

The grid is the cover's frame (catchment/city.js's board plus the cover's 10-unit margin, in Illinois State Plane
East, EPSG:3435, US survey feet) in 20 m cells, drw's cell at 1:100,000 (iso-metric raster.cell_mm 0.2). Each
building's count goes to the cell under its inside point, and the grid is blurred by a Gaussian of SIGMA_M so it
reads as a heatmap rather than a dot map; the blur keeps every total. Values are people per hectare.

Run from the site root, with the engine's database up (docker, morpho_db):
    uv run --no-project --with numpy --with scipy --with shapely --with pyproj --with rasterio python3 build/build-heat.py
"""
import argparse
import csv
import glob
import io
import json
import os
import re
import subprocess
import sys
import warnings
from collections import defaultdict

import numpy as np
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter
from shapely import prepare
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union

warnings.filterwarnings("ignore", category=DeprecationWarning)

ENGINE = os.path.expanduser("~/code/urban-morpho-engine")
ap = argparse.ArgumentParser()
ap.add_argument("--out", default="build/cover/data")
ap.add_argument("--sigma-m", type=float, default=40.0, help="the blur, metres")
args = ap.parse_args()

MINX, MAXY = 1091093.53046407, 1952023.75705579  # EPSG:3435 ft: the board's origin (build/build-basemap.py)
PAD = 10  # the cover's margin round the board, in units of 100 ft (index.html)
FT = 1200 / 3937  # metres in a US survey foot
CELL = 20 / FT  # 20 m in US survey feet
SIGMA_M = args.sigma_m

city_js = open("catchment/city.js", encoding="utf8").read()
W, H = (int(re.search(rf'"{k}":(\d+)', city_js).group(1)) for k in ("w", "h"))
X0, X1 = MINX - PAD * 100, MINX + (W + PAD) * 100  # the cover's frame
Y0, Y1 = MAXY - (H + PAD) * 100, MAXY + PAD * 100
NX, NY = int(np.ceil((X1 - X0) / CELL)), int(np.ceil((Y1 - Y0) / CELL))


def safe(name):  # utils/naming.py safe_identifier, the engine's one rule for schema names
    return re.sub(r"[^a-z0-9_]", "_", name.strip().lower())


def sql(query):
    """Rows of a query on the engine's database, through psql's CSV output."""
    out = subprocess.run(["docker", "exec", "morpho_db", "psql", "-U", "postgres", "-d", "morpho", "-v", "ON_ERROR_STOP=1",
                          "-c", f"COPY ({query}) TO STDOUT WITH (FORMAT csv)"], capture_output=True, text=True)
    if out.returncode:
        sys.exit(f"psql failed: {out.stderr.strip()}\n  in: {query}")
    return list(csv.reader(io.StringIO(out.stdout)))


to_sp = Transformer.from_crs(4326, 3435, always_xy=True).transform


def boundary(path):
    d = json.load(open(path, encoding="utf8"))
    feats = d["features"] if "features" in d else [d]
    return transform(to_sp, unary_union([shape(f["geometry"]) for f in feats if f.get("geometry")]).buffer(0))


city = boundary(os.path.join(ENGINE, "boundaries", "chicago_city_limits.geojson"))
prepare(city)
bounds = {safe(os.path.basename(p)[:-8]): p for p in glob.glob(os.path.join(ENGINE, "boundaries", "*.geojson"))}

# The sites with both estimates, in Cook County, with a boundary file
have = defaultdict(set)
for schema, table in sql("select table_schema, table_name from information_schema.tables where table_schema not like 'pg_%'"):
    have[schema].add(table)
need = ("dasymetric_buildings_{s}", "buildings_dynamic_densities_{s}", "census_blocks_{s}", "lodes_daytime_pop_{s}")
sites = sorted(s for s, t in have.items() if all(n.format(s=s) in t for n in need) and s in bounds)
outline = {s: boundary(bounds[s]) for s in sites}
sites = [s for s in sites if outline[s].intersects(city)]  # the sites in Chicago

# Each block's inside point, and how deep inside each site's boundary it lies
depth, point = {}, {}
for s in sites:
    rows = sql(f"select geoid20, st_x(p), st_y(p) from (select geoid20, st_transform(st_pointonsurface(geometry), 3435) p "
               f"from {s}.census_blocks_{s} where countyfp20 = '031') q")
    if not rows:
        continue
    b = outline[s]
    edge = b.boundary
    prepare(b)
    for g, x, y in rows:
        p = Point(float(x), float(y))
        if g not in point:
            if not city.contains(p):
                point[g] = None
                continue
            point[g] = (p.x, p.y)
        if point[g] is None:
            continue
        d = edge.distance(p) * (1 if b.contains(p) else -1)
        if d > depth.get(g, (None, -1e18))[1]:
            depth[g] = (s, d)
chosen = {g: s for g, (s, d) in depth.items() if d > 0}  # a block outside every boundary is not trusted
by_site = defaultdict(set)
for g, s in chosen.items():
    by_site[s].add(g)

grid = {"residents": np.zeros((NY, NX)), "jobs": np.zeros((NY, NX))}
check = defaultdict(float)


def put(layer, x, y, v):
    i, j = int((Y1 - y) / CELL), int((x - X0) / CELL)
    if 0 <= i < NY and 0 <= j < NX:
        grid[layer][i, j] += v
        return v
    return 0.0


for s, blocks in sorted(by_site.items()):
    for g, x, y, v in sql(f"select geoid20, st_x(p), st_y(p), est_population from (select geoid20, est_population, "
                          f"st_transform(st_pointonsurface(geometry), 3435) p from {s}.dasymetric_buildings_{s} "
                          f"where est_population > 0) q"):
        if g in blocks:
            check["residents placed"] += put("residents", float(x), float(y), float(v))
    if f"dasymetric_blocks_{s}" in have[s]:
        for g, v in sql(f"select geoid20, held_population from {s}.dasymetric_blocks_{s} where held_population > 0"):
            if g in blocks:
                check["residents held at a block"] += put("residents", *point[g], float(v))
    for g, v in sql(f"select geoid20, total_pop_block from {s}.census_blocks_{s}"):
        if g in blocks:
            check["residents, census blocks"] += float(v or 0)
    placed = defaultdict(float)
    for g, x, y, v in sql(f"select l.geoid20, st_x(st_transform(x.c, 3435)), st_y(st_transform(x.c, 3435)), x.w from "
                          f"(select st_centroid(geometry) c, lodes_daytime_workers w from {s}.buildings_dynamic_densities_{s} "
                          f"where lodes_daytime_workers > 0) x join {s}.lodes_daytime_pop_{s} l on st_intersects(x.c, l.geometry)"):
        if g in blocks:
            placed[g] += put("jobs", float(x), float(y), float(v))
    for g, v in sql(f"select geoid20, total_daytime_workers from {s}.lodes_daytime_pop_{s}"):
        if g in blocks:
            v = float(v or 0)
            check["jobs, LODES blocks"] += v
            if v > 0 and placed[g] == 0:
                check["jobs of blocks with no building, at the block"] += put("jobs", *point[g], v)
    check["jobs placed in buildings"] += sum(placed.values())

os.makedirs(args.out, exist_ok=True)
ha = (CELL * FT) ** 2 / 1e4  # hectares in a cell
transform_ = from_origin(X0, Y1, CELL, CELL)
summary = {"sigma_m": SIGMA_M, "cell_m": 20, "grid": [NX, NY], "frame_epsg3435": [X0, Y0, X1, Y1], "sites": len(by_site),  # a count: the engine holds client and private sites, which this public file must not name
           "blocks_in_city": sum(1 for v in point.values() if v), "blocks_taken": len(chosen),
           "checks": {k: round(v) for k, v in check.items()}}
for layer, g in grid.items():
    dens = gaussian_filter(g, SIGMA_M / 20, mode="constant") / ha
    nz = dens[dens > 0.01]
    summary[layer] = {"total": round(float(g.sum())), "per_ha_max": round(float(dens.max()), 1),
                      "per_ha_p50_p90_p99_p999": [round(float(q), 1) for q in np.percentile(nz, [50, 90, 99, 99.9])] if nz.size else []}
    path = os.path.join(args.out, f"{layer}.tif")
    with rasterio.open(path, "w", driver="GTiff", width=NX, height=NY, count=1, dtype="float32", crs="EPSG:3435",
                       transform=transform_, compress="deflate", predictor=3, tiled=True) as ds:
        ds.write(dens.astype("float32"), 1)
        ds.update_tags(1, units="per hectare", meaning=layer)
with open(os.path.join(args.out, "summary.json"), "w", encoding="utf8") as f:
    json.dump(summary, f, indent=1)
print(json.dumps(summary, indent=1))
