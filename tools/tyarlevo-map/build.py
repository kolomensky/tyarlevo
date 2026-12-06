"""OSM (Тярлево) -> Luau chunks that build a simple Roblox map.

Coordinates: local equirectangular projection around the village node,
X = east, Z = south, 1 m = S studs, whole map shifted east by OFFSET_X so
it does not overlap the existing 2048x2048 Baseplate at the origin.
"""
import json, math, os, random, zlib
import numpy as np

import geom
import houses
import luaout
import props

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "lua")
S = 3.0                       # studs per metre
LAT0, LON0 = 59.700985, 30.450851
KX = math.cos(math.radians(LAT0)) * 111320
KZ = 110540
CELL = 8                      # terrain raster cell, studs
MARGIN_M = 60

d = json.load(open(os.path.join(HERE, "osm", "data.json")))
els = d["elements"]
# fences, gates, lamps, poles, trees, benches... (osm/q_extra.txt); the map still builds without it
_extra = os.path.join(HERE, "osm", "extra.json")
extra = json.load(open(_extra))["elements"] if os.path.exists(_extra) else []


def proj(p):
    return ((p["lon"] - LON0) * KX * S, -(p["lat"] - LAT0) * KZ * S)


# ---------- extent ----------
bx, bz = [], []
for e in els:
    if e["type"] == "way" and "building" in e.get("tags", {}):
        for p in e["geometry"]:
            x, z = proj(p); bx.append(x); bz.append(z)
MINX = min(bx) - MARGIN_M * S; MAXX = max(bx) + MARGIN_M * S
MINZ = min(bz) - MARGIN_M * S; MAXZ = max(bz) + MARGIN_M * S
OFFSET_X = 1024 + 150 - MINX           # keep clear of the old baseplate
# snap ground rect to the raster grid in world coords
GX0 = math.floor((MINX + OFFSET_X) / CELL) * CELL
GZ0 = math.floor(MINZ / CELL) * CELL
NX = int(math.ceil((MAXX + OFFSET_X - GX0) / CELL))
NZ = int(math.ceil((MAXZ - GZ0) / CELL))


def W(p):
    x, z = proj(p)
    return (x + OFFSET_X, z)


def inside_ground(x, z, pad=0):
    return GX0 - pad <= x <= GX0 + NX * CELL + pad and GZ0 - pad <= z <= GZ0 + NZ * CELL + pad


def hid(i, n):
    return zlib.crc32(str(i).encode()) % n


# ---------- rings for (multi)polygons ----------
def join_rings(ways):
    """ways: list of point lists -> closed rings (best effort)."""
    ways = [w[:] for w in ways if len(w) >= 2]
    rings = []
    while ways:
        cur = ways.pop(0)
        changed = True
        while cur[0] != cur[-1] and changed:
            changed = False
            for i, w in enumerate(ways):
                if w[0] == cur[-1]:
                    cur += w[1:]
                elif w[-1] == cur[-1]:
                    cur += w[::-1][1:]
                elif w[-1] == cur[0]:
                    cur = w[:-1] + cur
                elif w[0] == cur[0]:
                    cur = w[::-1][:-1] + cur
                else:
                    continue
                ways.pop(i); changed = True; break
        rings.append(cur)
    return rings


def element_rings(e):
    if e["type"] == "way":
        return [[W(p) for p in e["geometry"]]]
    ws = [[W(p) for p in m["geometry"]] for m in e.get("members", [])
          if m.get("type") == "way" and m.get("geometry")]
    return join_rings(ws)


# ---------- terrain raster ----------
MAT = {"grass": 0, "wood": 1, "water": 2, "ground": 3, "concrete": 4, "asphalt": 5}
grid = np.zeros((NZ, NX), dtype=np.uint8)
cx = GX0 + (np.arange(NX) + 0.5) * CELL
cz = GZ0 + (np.arange(NZ) + 0.5) * CELL


def raster(rings, code):
    mask = np.zeros((NZ, NX), dtype=bool)
    for iz, z in enumerate(cz):
        xs = []
        for r in rings:
            for (x1, z1), (x2, z2) in zip(r, r[1:] + r[:1]):
                if (z1 <= z < z2) or (z2 <= z < z1):
                    xs.append(x1 + (z - z1) * (x2 - x1) / (z2 - z1))
        xs.sort()
        for a, b in zip(xs[0::2], xs[1::2]):
            i0 = int(math.ceil((a - GX0) / CELL - 0.5)); i1 = int(math.floor((b - GX0) / CELL - 0.5))
            i0 = max(i0, 0); i1 = min(i1, NX - 1)
            if i1 >= i0:
                mask[iz, i0:i1 + 1] ^= True
    grid[mask] = code
    return mask


def area_kind(t):
    if t.get("natural") == "water" or t.get("landuse") == "reservoir":
        return "water"
    if t.get("natural") == "wood" or t.get("landuse") == "forest":
        return "wood"
    if t.get("landuse") in ("farmland", "allotments", "construction"):
        return "ground"
    if t.get("landuse") in ("industrial", "depot"):
        return "concrete"
    if t.get("amenity") == "parking":
        return "asphalt"
    return None


order = ["ground", "concrete", "asphalt", "wood", "water"]
wood_masks = []
for kind in order:
    for e in els:
        t = e.get("tags", {})
        if "building" in t or area_kind(t) != kind:
            continue
        rings = [r for r in element_rings(e) if len(r) >= 3]
        if not rings:
            continue
        m = raster(rings, MAT[kind])
        if kind == "wood":
            wood_masks.append(m)

runs = []
for iz in range(NZ):
    row = grid[iz]
    ix = 0
    while ix < NX:
        v = row[ix]
        j = ix
        while j < NX and row[j] == v:
            j += 1
        if v:
            runs.append((iz, ix, j - ix, int(v)))
        ix = j

# ---------- lines: roads, rails, waterways ----------
ROAD = {  # class: (width m, top y studs above the terrain surface, colour idx); wider and raised so they read well from the ground
    "secondary": (9, 0.70, 0), "secondary_link": (8, 0.70, 0), "tertiary": (8, 0.70, 0), "primary": (10, 0.70, 0),
    "residential": (6, 0.60, 1), "unclassified": (6, 0.60, 1), "living_street": (6, 0.60, 1),
    "service": (4, 0.50, 2), "track": (3.5, 0.45, 3),
    "footway": (2, 0.40, 4), "path": (1.8, 0.40, 4), "steps": (2, 0.40, 4), "pedestrian": (3, 0.40, 4), "cycleway": (2, 0.40, 4),
}
WATERW = {"stream": 2.5, "river": 6, "ditch": 1.2, "drain": 1.2, "canal": 4}


def clip_ok(p, q):
    return inside_ground(*p, pad=0) and inside_ground(*q, pad=0)


PAVED = ("asphalt", "concrete", "paved", "concrete:plates", "concrete:lanes")
STONES = ("paving_stones", "sett", "cobblestone", "unhewn_cobblestone")
LOOSE = ("compacted", "unpaved", "gravel", "fine_gravel", "pebblestone", "dirt", "earth", "ground", "sand", "mud")
DASH = 24                  # centre line period, studs (dash 9, gap 15)


def road_look(col, surface):
    """Look index for lua ROADCOL: 0-4 follow the road class, 5-8 follow the surface tag."""
    if surface in PAVED:
        return col if col in (0, 1) else 5
    if surface in STONES:
        return 7
    if surface in LOOSE:
        return 6 if col in (0, 1, 2) else (3 if col == 3 else 8)
    if surface == "grass":
        return 8
    return col


segs, rails, streams = [], [], []
street_lines = []          # (name, width studs, [points]) for named drivable streets
road_ways = []             # (points, width studs, top y, class idx, tags) for every drawn highway
for e in els:
    t = e.get("tags", {})
    if e["type"] != "way":
        continue
    pts = [W(p) for p in e["geometry"]]
    hw = t.get("highway")
    if hw in ROAD:
        w, y, col = ROAD[hw]
        if t.get("name") and hw not in ("footway", "path", "steps", "service", "track"):
            street_lines.append((t["name"], w * S, pts))
        road_ways.append((pts, w * S, y, col, t))
        look = road_look(col, t.get("surface"))
        lanes = int(t["lanes"]) if t.get("lanes", "").isdigit() else 0
        marked = t.get("lane_markings") != "no" and look in (0, 1, 5) and col in (0, 1)
        flags = (1 if marked and (col == 0 or lanes >= 2) else 0) + (2 if marked and col == 0 else 0)
        acc = 0.0
        for p, q in zip(pts, pts[1:]):
            if clip_ok(p, q):
                # x1, z1, x2, z2, width, top, class (minimap colour), dash phase, marking flags, look
                segs.append((round(p[0], 1), round(p[1], 1), round(q[0], 1), round(q[1], 1), round(w * S, 1), y, col,
                             round(acc % DASH, 1), flags, look))
            acc += math.dist(p, q)
    elif t.get("railway") == "rail":
        for p, q in zip(pts, pts[1:]):
            if clip_ok(p, q):
                rails.append((round(p[0], 1), round(p[1], 1), round(q[0], 1), round(q[1], 1)))
    elif t.get("waterway") in WATERW:
        w = WATERW[t["waterway"]]
        for p, q in zip(pts, pts[1:]):
            if clip_ok(p, q):
                streams.append((round(p[0], 1), round(p[1], 1), round(q[0], 1), round(q[1], 1), round(w * S, 1)))

# static street-name signs: one every ~SIGN_STEP studs along each named street,
# plate parallel to the road, alternating sides; no two signs of one street closer than SIGN_GAP
SIGN_STEP, SIGN_FIRST, SIGN_GAP = 450, 60, 300
signs, placed = [], {}
for nm, w, pts in sorted(street_lines, key=lambda r: -sum(math.dist(a, b) for a, b in zip(r[2], r[2][1:]))):
    nxt, acc, side = SIGN_FIRST, 0.0, 1
    for p, q in zip(pts, pts[1:]):
        ln = math.dist(p, q)
        if ln < 1e-6:
            continue
        while acc + ln >= nxt:
            f = (nxt - acc) / ln
            x, z = p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f
            nx, nz = -(q[1] - p[1]) / ln, (q[0] - p[0]) / ln
            sx, sz = x + nx * side * (w / 2 + 5), z + nz * side * (w / 2 + 5)
            if inside_ground(sx, sz) and all(math.dist((sx, sz), o) > SIGN_GAP for o in placed.get(nm, [])):
                signs.append((round(sx, 1), round(sz, 1), round(nx, 3), round(nz, 3), nm))
                placed.setdefault(nm, []).append((sx, sz))
                side = -side
            nxt += SIGN_STEP
        acc += ln
# streets too short for the step still get one sign at their middle
for nm, w, pts in street_lines:
    if nm in placed:
        continue
    p, q = max(zip(pts, pts[1:]), key=lambda pq: math.dist(*pq))
    ln = math.dist(p, q)
    if ln < 1e-6:
        continue
    nx, nz = -(q[1] - p[1]) / ln, (q[0] - p[0]) / ln
    sx, sz = (p[0] + q[0]) / 2 + nx * (w / 2 + 5), (p[1] + q[1]) / 2 + nz * (w / 2 + 5)
    signs.append((round(sx, 1), round(sz, 1), round(nx, 3), round(nz, 3), nm))
    placed[nm] = [(sx, sz)]

# ---------- buildings: footprint -> rectangles -> walls, roofs, windows, doors ----------
car_lines = [w[0] for w in road_ways if w[3] in (0, 1, 2)]       # streets and driveways: doors face them
all_lines = [w[0] for w in road_ways]
LEVEL = 3.0 * S
building_rows, mm_buildings, labels = [], [], []
for e in els:
    t = e.get("tags", {})
    if "building" not in t:
        continue
    rings = element_rings(e)
    if not rings or len(rings[0]) < 3:
        continue
    pts = rings[0]
    bx_, bz_, L, Wd, ba = geom.min_rect(pts)                     # bounding rectangle, for the minimap
    if L < 1 or Wd < 1:
        continue
    x, z, a, rects = geom.footprint(pts)
    area_m2 = geom.poly_area(pts) / (S * S)
    b = t["building"]
    kind = 0                                # house
    if b == "greenhouse": kind = 1
    elif b in ("industrial", "hangar", "service", "commercial", "garage", "garages", "roof", "construction"): kind = 2
    if t.get("amenity") == "place_of_worship" or b in ("church", "chapel"): kind = 3
    lv = t.get("building:levels")
    try:
        lv = float(lv.split(";")[0])
    except Exception:
        lv = None
    if kind == 1:
        h, lv = 2.5 * S, 1
    else:
        if lv is None:
            if area_m2 < 25: lv = 0.85
            elif area_m2 > 300 or kind == 2: lv = 1.3 if kind == 2 else 2
            else: lv = 1
        h = max(lv, 0.8) * LEVEL
    near = geom.nearest_on_lines(x, z, car_lines)
    door_dir = geom.to_local(0, 0, a, near[1] - x, near[2] - z) if near else (0, 1)
    prims = houses.build_house(rects, round(h, 1), max(1, round(lv)), kind, area_m2, hid(e["id"], 2 ** 31), door_dir)
    name = (kind == 1 and "Greenhouse") or (kind == 2 and "Shed") or (kind == 3 and "Church") or "House"
    building_rows.append((x, z, a, name, prims))
    mm_buildings.append((round(bx_, 1), round(bz_, 1), round(L, 1), round(Wd, 1), round(ba, 4), kind))
    if t.get("name"):
        # fuel brands are third-party trademarks: the public game shows a neutral label instead
        label = "АЗС" if t.get("amenity") == "fuel" else t["name"].split(" в память")[0]
        labels.append((round(x, 1), round(houses.top(prims) + 6, 1), round(z, 1), round(a, 4), label))

# ---------- street furniture from OSM: fences, gates, lamps, poles, trees, benches, crossings ----------
def node_xz(e):
    return W(e)


def to_road(x, z, lines, reach):
    """Unit vector from a point to the nearest line within reach, or None."""
    near = geom.nearest_on_lines(x, z, lines)
    if not near or near[0] > reach:
        return None
    if near[0] < 0.5:                                    # standing on the line: face across it
        return (-near[4], near[3])
    return ((near[1] - x) / near[0], (near[2] - z) / near[0])


fence_ways, power_lines, tree_pts, gate_pts = [], [], [], []
lamp_pts, pole_pts, bench_pts, well_pts, tap_pts, stop_pts, cross_pts = [], [], [], [], [], [], []
for e in extra:
    t = e.get("tags", {})
    if e["type"] == "way":
        pts = [W(p) for p in e.get("geometry", [])]
        if len(pts) < 2 or not any(inside_ground(*p) for p in pts):
            continue
        if "barrier" in t:
            fence_ways.append((e["id"], t["barrier"], pts))
        elif t.get("natural") == "tree_row":
            needle = t.get("leaf_type") == "needleleaved"
            tree_pts += [(p[0], p[1], needle) for p in geom.walk(pts, 8 * S, 2 * S)]
        elif t.get("power") == "minor_line":
            power_lines.append(pts)
    elif e["type"] == "node":
        x, z = node_xz(e)
        if not inside_ground(x, z):
            continue
        if t.get("barrier") in ("gate", "sliding_gate", "swing_gate"): gate_pts.append((x, z))
        elif t.get("highway") == "street_lamp": lamp_pts.append((x, z))
        elif t.get("highway") == "crossing": cross_pts.append((x, z))
        elif t.get("highway") == "bus_stop": stop_pts.append((x, z))
        elif t.get("natural") == "tree": tree_pts.append((x, z, t.get("leaf_type") == "needleleaved"))
        elif t.get("power") == "pole": pole_pts.append((x, z))
        elif t.get("amenity") == "bench": bench_pts.append((x, z))
        elif t.get("man_made") == "water_well": well_pts.append((x, z))
        elif t.get("amenity") == "drinking_water" or t.get("man_made") == "water_tap": tap_pts.append((x, z))

fence_rows = props.fence_rows(fence_ways, gate_pts)
fence_lines = [w[2] for w in fence_ways if w[1] in ("fence", "wall")]
prop_rows = props.gate_rows(gate_pts, fence_lines, car_lines)
n_gates = len(prop_rows)

lit_ways = [(w[0], w[1]) for w in road_ways if w[4].get("lit") == "yes"]
lamps = [(x, z, *(to_road(x, z, all_lines, 20 * S) or (1, 0))) for x, z in lamp_pts]
lamps += [l for l in props.synthetic_lamps(lit_ways, lamp_pts) if inside_ground(l[0], l[1])]
prop_rows += [props.lamp_row(*l) for l in lamps]
for x, z in pole_pts:
    near = geom.nearest_on_lines(x, z, power_lines) or geom.nearest_on_lines(x, z, all_lines)
    prop_rows.append(props.pole_row(x, z, near[3], near[4]) if near else props.pole_row(x, z, 1, 0))
prop_rows += [props.wire_row(pts, 26.0) for pts in power_lines]
for x, z in bench_pts:
    prop_rows.append(props.bench_row(x, z, *(to_road(x, z, all_lines, 15 * S) or (1, 0))))
prop_rows += [props.well_row(x, z) for x, z in well_pts] + [props.tap_row(x, z) for x, z in tap_pts]
for x, z in stop_pts:
    prop_rows.append(props.bus_sign_row(x, z, *(to_road(x, z, car_lines, 15 * S) or (1, 0))))
for e in els:                                            # bus stop platforms mapped as areas with a shelter
    t = e.get("tags", {})
    if e["type"] == "way" and t.get("highway") == "bus_stop" and t.get("shelter") == "yes":
        x, z, _, _, a = geom.min_rect([W(p) for p in e["geometry"]])
        near = geom.nearest_on_lines(x, z, car_lines)
        ou, ov = geom.to_local(0, 0, a, near[1] - x, near[2] - z) if near else (0, 1)
        prop_rows.append(props.shelter_row(x, z, a, ou, ov))
tree_rows = [props.tree_row(x, z, hid((round(x), round(z)), 2 ** 31), needle) for x, z, needle in tree_pts]

mark_rows = []
for x, z in cross_pts:
    best = None
    for pts, w, y, col, _ in road_ways:
        if col > 2:
            continue
        near = geom.nearest_on_lines(x, z, [pts])
        if near and (best is None or near[0] < best[0][0]):
            best = (near, w, y)
    if best and best[0][0] < 3 * S:
        (_, px, pz, dx, dz), w, y = best
        mark_rows.append(props.zebra_row(px, pz, dx, dz, w, y))

# ---------- trees in woods ----------
rng = random.Random(42)
trees = []
woodmask = grid == MAT["wood"]
step_cells = 2                         # one candidate per 16 studs (~5 m)
for iz in range(0, NZ, step_cells):
    for ix in range(0, NX, step_cells):
        if woodmask[iz, ix] and rng.random() < 0.55:
            trees.append((round(cx[ix] + rng.uniform(-6, 6), 1), round(cz[iz] + rng.uniform(-6, 6), 1),
                          round(rng.uniform(0.8, 1.4), 2), rng.randrange(4)))
rng.shuffle(trees)
trees = trees[:3000]

# ---------- spawn: nearest residential road point to the village node ----------
vx, vz = OFFSET_X, 0.0
best = None
for s in segs:
    if s[6] != 1: continue
    mx, mz = (s[0] + s[2]) / 2, (s[1] + s[3]) / 2
    dd = (mx - vx) ** 2 + (mz - vz) ** 2
    if best is None or dd < best[0]: best = (dd, mx, mz)
spawn = (round(best[1], 1), round(best[2], 1))

# ---------- emit Luau ----------
def lua_val(v):
    if isinstance(v, str):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def lua_rows(rows):
    return "{\n" + ",\n".join("{" + ",".join(lua_val(v) for v in r) + "}" for r in rows) + "\n}"


PRE = open(os.path.join(HERE, "lua_lib.lua")).read()

for f in os.listdir(OUT):
    if f.startswith("chunk_"):
        os.remove(os.path.join(OUT, f))

chunks = []
def emit(name, body):
    chunks.append(name)
    with open(os.path.join(OUT, name), "w") as fh:
        fh.write(PRE + "\n" + body)

emit("chunk_000_setup.lua", f"""
return setup({{gx0={GX0}, gz0={GZ0}, nx={NX}, nz={NZ}, cell={CELL}, spawn={{{spawn[0]},{spawn[1]}}}}})
""")
for i in range(0, len(runs), 1500):
    emit(f"chunk_010_terrain_{i//1500:02d}.lua",
         f"return terrainRuns({GX0},{GZ0},{CELL}," + lua_rows(runs[i:i + 1500]) + ")")
emit("chunk_020_roads.lua", "return roads(" + lua_rows(segs) + ")")
emit("chunk_021_rails.lua", "return rails(" + lua_rows(rails) + ")")
emit("chunk_022_streams.lua", "return streams(" + lua_rows(streams) + ")")
for prefix, folder, rows in (("030_buildings", "Buildings", building_rows), ("035_fences", "Fences", fence_rows),
                             ("036_props", "Props", prop_rows), ("037_street_trees", "StreetTrees", tree_rows),
                             ("038_road_marks", "RoadMarks", mark_rows)):
    for i, body in enumerate(luaout.prim_chunks(folder, rows)):
        emit(f"chunk_{prefix}_{i:02d}.lua", body)
for i in range(0, len(trees), 1000):
    emit(f"chunk_040_trees_{i//1000:02d}.lua", "return trees(" + lua_rows(trees[i:i + 1000]) + ")")
emit("chunk_050_signs.lua", "return signs(" + lua_rows(signs) + "," + lua_rows(labels) + ")")

# ---------- minimap: data ModuleScript + client LocalScript ----------
def ri(v):
    return int(round(v))

street_names = {}
for x, z, nx, nz, nm in signs:              # one map label per street: its first sign, moved onto the road
    if nm not in street_names:
        street_names[nm] = (ri(x), ri(z))
mm = {
    "bounds": [GX0, GZ0, NX * CELL, NZ * CELL],
    "cell": CELL,
    "runs": [[r[0], r[1], r[2], r[3]] for r in runs],
    "roads": [[ri(s_[0]), ri(s_[1]), ri(s_[2]), ri(s_[3]), ri(s_[4]), s_[6]] for s_ in segs],
    "rails": [[ri(r[0]), ri(r[1]), ri(r[2]), ri(r[3])] for r in rails],
    "water": [[ri(r[0]), ri(r[1]), ri(r[2]), ri(r[3]), ri(r[4])] for r in streams],
    "buildings": [[ri(b[0]), ri(b[1]), ri(b[2]), ri(b[3]), round(-math.degrees(b[4]), 1), b[5]] for b in mm_buildings],
    "streets": [[x, z, nm] for nm, (x, z) in street_names.items()],
    "spawn": [ri(spawn[0]), ri(spawn[1])],
}

def lua_any(v):
    if isinstance(v, dict):
        return "{" + ",".join(f"{k}={lua_any(x)}" for k, x in v.items()) + "}"
    if isinstance(v, (list, tuple)):
        return "{" + ",".join(lua_any(x) for x in v) + "}"
    return lua_val(v)

module_src = "-- generated by tools/tyarlevo-map/build.py from OpenStreetMap data\nreturn " + lua_any(mm) + "\n"
client_src = open(os.path.join(HERE, "minimap_client.lua")).read()
assert "]===]" not in module_src and "]===]" not in client_src
emit("chunk_060_minimap.lua", "return minimap([===[" + module_src + "]===], [===[" + client_src + "]===])")

print(json.dumps({
    "studs_per_m": S, "ground_studs": [NX * CELL, NZ * CELL], "ground_m": [round(NX * CELL / S), round(NZ * CELL / S)],
    "offset_x": round(OFFSET_X, 1), "gx0": GX0, "gz0": GZ0,
    "runs": len(runs), "buildings": len(building_rows), "roads": len(segs), "rails": len(rails),
    "streams": len(streams), "trees": len(trees), "signs": len(signs), "labels": labels, "spawn": spawn,
    "parts": {"buildings": sum(len(r[4]) for r in building_rows), "fences": sum(len(r[4]) for r in fence_rows),
              "props": sum(len(r[4]) for r in prop_rows), "street_trees": sum(len(r[4]) for r in tree_rows),
              "road_marks": sum(len(r[4]) for r in mark_rows)},
    "props": {"fence_ways": len(fence_rows), "gates": n_gates, "lamps": len(lamps), "poles": len(pole_pts),
              "benches": len(bench_pts), "wells": len(well_pts), "taps": len(tap_pts), "bus_stops": len(stop_pts),
              "crossings": len(mark_rows), "street_trees": len(tree_rows)},
    "chunks": len(chunks)}, ensure_ascii=False, indent=1))
