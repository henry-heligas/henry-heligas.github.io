#!/usr/bin/env python3
"""Write assets/ground.js: the near-invisible ground under the Chicago drawings (the home page's cover and the
Games page's board), the ground of Figure 1 of the city-connectivity paper.

Asked for by the owner on 2026-12-15: "our 99% invisible basemap underneath it", "basically the inverse of what is used
for figure 1". On the light page the ground is Figure 1's own (city_connectivity/article/maps/maps.py, F1): the lake
and inland water #F2F5F7, the urban area #FAFAF8, parks and forest preserves #F4F7F2, rivers #E7ECF0, white land. On the
dark page it is the inverse: each tint as far above the dark paper in OKLab lightness as Figure 1's is below white,
with the same hue (printed below, set in assets/site.css as --g-*). Figure 1's hillshade (4% on land) is left out:
Chicago is flat, and at the drawings' size it adds nothing a reader could see.

The drawings' coordinates are catchment/city.js's: Illinois State Plane East feet (EPSG:3435) from a local origin,
y flipped for SVG, in hundreds of feet. The origin is the lower left of the board's vertices, as
catchment/tools/build_network.py computes it (minx, maxy); it is not stored in city.js, so it is set here, found by
running that script's own vertex construction (its 765 vertices match data/network.json exactly).

The layers are the paper's (city_connectivity/article/maps/layers, written by layers.py from its recorded sources):
land.geojson, the Census 1:500k states clipped to the shoreline; urban_area.geojson, the Census 2020 urban area
(TIGER/Line 2023); osm_green, osm_water and osm_rivers.geojson, from the study's OpenStreetMap extracts (ODbL).
Each is clipped to the drawings' frame, simplified to 0.8 units (80 ft) and rounded to whole units, and areas under
4 square units (0.37 ha) are dropped: on screen a unit is about a third of a pixel.

Run from the site root:
    uv run --no-project --with shapely --with pyproj python3 build/build-basemap.py [--layers DIR]
"""
import argparse
import json
import math
import os
import re

from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import box, mapping, shape
from shapely import transform as shapely_transform
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("--layers", default=os.path.expanduser("~/code/city_connectivity/article/maps/layers"))
ap.add_argument("--out", default="assets/ground.js")
args = ap.parse_args()

MINX, MAXY = 1091093.53046407, 1952023.75705579  # EPSG:3435 ft: build_network.py's origin (see above)
PAD = 40  # the widest margin round the board among the drawings, in units: games/index.html 40, index.html 10
TOL = 0.8  # simplification, in units of 100 ft
MIN_AREA = 4.0  # square units: smaller polygons are dropped

city = open("catchment/city.js", encoding="utf8").read()
W, H = (int(re.search(rf'"{k}":(\d+)', city).group(1)) for k in ("w", "h"))
FRAME = box(-PAD - 2, -PAD - 2, W + PAD + 2, H + PAD + 2)
to_sp = Transformer.from_crs("EPSG:4326", "EPSG:3435", always_xy=True)


def local_xy(xy):
    """lon, lat (n x 2) to the drawings' units."""
    x, y = to_sp.transform(xy[:, 0], xy[:, 1])
    out = xy.copy()
    out[:, 0], out[:, 1] = (x - MINX) / 100.0, (MAXY - y) / 100.0
    return out


def read(name):
    with open(os.path.join(args.layers, name + ".geojson"), encoding="utf8") as f:
        feats = json.load(f)["features"]
    geoms = [shapely_transform(make_valid(shape(f["geometry"])), local_xy) for f in feats if f.get("geometry")]
    return unary_union([g.intersection(FRAME) for g in geoms if g.intersects(FRAME)])


def n(v):
    return str(round(v))


def path(geom):
    """SVG path data: polygons as closed rings (even-odd fill keeps their holes), lines as open runs."""
    geom = geom.simplify(TOL, preserve_topology=True)
    out = []

    def ring(coords, close):
        pts = [(n(x), n(y)) for x, y in coords]
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
        if len(pts) < (3 if close else 2):
            return
        out.append("M" + "L".join(f"{x} {y}" for x, y in pts) + ("Z" if close else ""))

    def walk(g):
        if g.is_empty:
            return
        t = g.geom_type
        if t == "Polygon":
            if g.area < MIN_AREA:
                return
            ring(g.exterior.coords[:-1], True)
            for h in g.interiors:
                ring(h.coords[:-1], True)
        elif t == "LineString":
            ring(g.coords, False)
        else:
            for part in getattr(g, "geoms", []):
                walk(part)

    walk(geom)
    return "".join(out)


ground = {name: path(read(src)) for name, src in (("land", "land"), ("urban", "urban_area"), ("green", "osm_green"),
                                                     ("inland", "osm_water"), ("rivers", "osm_rivers"))}
about = ("The ground of Figure 1 of the city-connectivity paper, in catchment/city.js's units (EPSG:3435, hundreds of "
         "feet from a local origin, y down). Land: US Census Bureau states, 1:500k, to the shoreline. Urban area: US "
         "Census Bureau, 2020 urban areas (TIGER/Line 2023). Parks, forest preserves, inland water and rivers: "
         "© OpenStreetMap contributors, openstreetmap.org/copyright; these layers are a derived database, available "
         "under the Open Database License 1.0. Written by build/build-basemap.py.")
with open(args.out, "w", encoding="utf8") as f:
    f.write("// " + about + "\n")
    f.write("window.CHICAGO_GROUND = " + json.dumps({"about": about, **ground}, separators=(",", ":")) + ";\n")
print(f"{args.out}: {os.path.getsize(args.out) / 1024:.0f} KB;",
      ", ".join(f"{k} {len(v) / 1024:.0f} KB" for k, v in ground.items()))


# ---- the dark page's tints: Figure 1's, mirrored about the paper in OKLab lightness --------------------------------
def to_lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def to_srgb(c):
    c = max(0.0, min(1.0, c))
    return round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))


def oklab(hexc):
    r, g, b = (to_lin(int(hexc[i:i + 2], 16)) for i in (1, 3, 5))
    l, m, s = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
               0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    l, m, s = (math.copysign(abs(v) ** (1 / 3), v) for v in (l, m, s))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def hexof(L, a, b):
    l, m, s = (L + 0.3963377774 * a + 0.2158037573 * b, L - 0.1055613458 * a - 0.0638541728 * b, L - 0.0894841775 * a - 1.2914855480 * b)
    l, m, s = l ** 3, m ** 3, s ** 3
    r, g, bb = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
    return "#" + "".join(f"{to_srgb(v):02x}" for v in (r, g, bb))


WHITE, DARK = oklab("#ffffff"), oklab("#121211")
for name, light in (("water", "#f2f5f7"), ("urban", "#fafaf8"), ("green", "#f4f7f2"), ("river", "#e7ecf0")):
    L, a, b = oklab(light)
    print(f"--g-{name}: light {light}, dark {hexof(DARK[0] + (WHITE[0] - L), a, b)}")
