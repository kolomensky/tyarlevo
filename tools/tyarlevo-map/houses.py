"""Layout of one building as primitives in its own frame.

Frame: x = u (long axis of the footprint), z = v, y up from the ground; lengths in studs (3 studs = 1 m).
A rect is (cu, cv, lu, lv); the first rect is the main body, the rest are annexes.
Primitive orientation is yaw `ry` about Y, then pitch `rx` about the yawed X axis.
Shapes: B block, W wedge (high side at +z before rotation), C vertical cylinder, S ball.
"""
import math
import random
from collections import namedtuple

Prim = namedtuple("Prim", "name shape x y z sx sy sz color mat flags ry rx")

NOCOL, NOSHADOW, GLASS, MESH = 1, 2, 4, 8          # flags: no collision, no shadow, 45% / 60% transparent
DECOR = NOCOL | NOSHADOW
MATERIALS = ["SmoothPlastic", "WoodPlanks", "Wood", "Brick", "Plaster", "Concrete", "Metal", "Slate",
             "RoofShingles", "ClayRoofTiles", "Glass", "Cobblestone", "Grass", "Neon", "Fabric"]

PLINTH_H = 1.5
MAX_GABLE_SPAN = 48.0        # wider than 16 m -> flat roof
SHED_AREA = 30.0             # m2: smaller "houses" are sheds and bathhouses

WOOD_PAINT = [(196, 160, 84), (104, 134, 98), (98, 132, 160), (126, 92, 66), (146, 78, 66),
              (150, 146, 136), (205, 196, 170), (88, 112, 120), (176, 120, 70), (120, 150, 140)]
LOG = [(176, 132, 84), (128, 96, 64), (150, 112, 76)]
BRICK = [(148, 78, 62), (170, 96, 70), (206, 196, 180), (196, 164, 112)]
SIDING = [(226, 216, 196), (206, 206, 200), (236, 226, 192), (192, 204, 182), (214, 196, 170), (188, 198, 210)]
ROOFS = [("Metal", (118, 44, 40)), ("Metal", (52, 92, 66)), ("Metal", (52, 72, 112)), ("Metal", (96, 100, 106)),
         ("Metal", (88, 60, 46)), ("Slate", (150, 150, 146)), ("RoofShingles", (72, 72, 78)),
         ("ClayRoofTiles", (160, 84, 60))]
DOORS = [(96, 62, 42), (70, 50, 40), (60, 84, 70), (110, 50, 44), (72, 82, 98)]
SHED_WALLS = [("WoodPlanks", (150, 146, 136)), ("WoodPlanks", (126, 92, 66)), ("WoodPlanks", (132, 122, 104)),
              ("Metal", (140, 146, 150)), ("WoodPlanks", (104, 134, 98)), ("Brick", (206, 196, 180))]
SHED_ROOFS = [("Slate", (150, 150, 146)), ("Metal", (96, 100, 106)), ("Metal", (88, 60, 46)), ("Metal", (118, 44, 40))]
UTIL_WALLS = [("Concrete", (165, 165, 160)), ("Metal", (150, 156, 162)), ("Brick", (206, 196, 180)),
              ("Concrete", (190, 186, 176)), ("Metal", (120, 130, 120))]
BLOCK_WALLS = [("Brick", (206, 196, 180)), ("Concrete", (200, 198, 190)), ("Brick", (170, 96, 70))]
WHITE = (240, 238, 230)
GLASS_COL = (88, 112, 140)
CONCRETE = (120, 118, 112)
CHIMNEY = (130, 70, 55)

SIDES = {"+u": (1, 0), "-u": (-1, 0), "+v": (0, 1), "-v": (0, -1)}
YAW = {"+v": 0.0, "-v": math.pi, "+u": math.pi / 2, "-u": -math.pi / 2}


def top(prims):
    """Highest point of the upright parts (labels are placed above it)."""
    return max(p.y + p.sy / 2 for p in prims if p.rx == 0)


def _shade(c, d):
    return tuple(max(0, min(255, v + d)) for v in c)


def pick_style(rng, kind, area, levels):
    st = {"trim": WHITE, "door": rng.choice(DOORS), "pitch": rng.choice([0.34, 0.38, 0.42, 0.48]), "plinth": CONCRETE}
    d = rng.choice([-10, 0, 8])
    if kind == 1:
        st.update(wall=(215, 240, 225), wall_mat="Glass", roof=(215, 240, 225), roof_mat="Glass", pitch=0.3)
    elif kind == 2:
        m, c = rng.choice(UTIL_WALLS)
        st.update(wall=_shade(c, d), wall_mat=m, roof=rng.choice([(92, 94, 98), (110, 112, 116), (80, 78, 76)]),
                  roof_mat="Metal", door=rng.choice([(110, 114, 118), (84, 92, 104), (96, 70, 56)]))
    elif kind == 3:
        st.update(wall=(245, 242, 235), wall_mat="Plaster", roof=(60, 130, 90), roof_mat="Metal", pitch=0.48)
    elif levels >= 3:
        m, c = rng.choice(BLOCK_WALLS)
        st.update(wall=_shade(c, d), wall_mat=m, roof=(72, 72, 76), roof_mat="Concrete")
    elif area < SHED_AREA:
        m, c = rng.choice(SHED_WALLS)
        rm, rc = rng.choice(SHED_ROOFS)
        st.update(wall=_shade(c, d), wall_mat=m, roof=rc, roof_mat=rm, pitch=rng.choice([0.3, 0.38]))
    else:
        if area < 70:
            weights = (55, 15, 22, 8)          # painted planks, log, siding, brick
        elif area < 150:
            weights = (30, 10, 35, 25)
        else:
            weights = (10, 3, 42, 45)
        group = rng.choices(("paint", "log", "siding", "brick"), weights)[0]
        if group == "paint":
            st.update(wall=_shade(rng.choice(WOOD_PAINT), d), wall_mat="WoodPlanks",
                      trim=rng.choice([WHITE, WHITE, (190, 210, 225), (236, 226, 192)]))
        elif group == "log":
            st.update(wall=_shade(rng.choice(LOG), d), wall_mat="Wood")
        elif group == "siding":
            st.update(wall=_shade(rng.choice(SIDING), d), wall_mat="Plaster",
                      trim=rng.choice([WHITE, (96, 70, 56), (70, 74, 80)]))
        else:
            st.update(wall=_shade(rng.choice(BRICK), d), wall_mat="Brick", plinth=(105, 100, 96))
        rm, rc = rng.choice(ROOFS)
        st.update(roof=_shade(rc, rng.choice([-8, 0, 6])), roof_mat=rm)
    return st


def _inside(u, v, rects, skip=None, pad=0.05):
    return any(r is not skip and abs(u - r[0]) <= r[2] / 2 + pad and abs(v - r[1]) <= r[3] / 2 + pad for r in rects)


def _wall(rect, side):
    """Wall of a rect: (centre u, centre v, length, normal)."""
    cu, cv, lu, lv = rect
    nu, nv = SIDES[side]
    return cu + nu * lu / 2, cv + nv * lv / 2, (lv if nu else lu), (nu, nv)


def _exposed(rect, side, t, width, rects):
    """True when a facade item of `width` centred `t` along the wall has open air in front of it."""
    wu, wv, _, (nu, nv) = _wall(rect, side)
    for dt in (-width / 2, 0.0, width / 2):
        u = wu + (0 if nu else t + dt) + nu * 0.6
        v = wv + (t + dt if nu else 0) + nv * 0.6
        if _inside(u, v, rects, skip=rect):
            return False
    return True


def _facade(name, rect, side, t, y, width, height, depth, out_by, color, mat, flags=DECOR):
    """Thin block lying on a wall, centred `t` along it and sticking out by `out_by`."""
    wu, wv, _, (nu, nv) = _wall(rect, side)
    off = out_by - depth / 2
    if nu:
        return Prim(name, "B", wu + nu * off, y, wv + t, depth, height, width, color, mat, flags, 0.0, 0.0)
    return Prim(name, "B", wu + t, y, wv + nv * off, width, height, depth, color, mat, flags, 0.0, 0.0)


def _slope(cu, cv, y0, width, dep, rise, high, st, attic=True, flags=0, slab=True):
    """One roof plane over a rectangle centred (cu, cv): `dep` along the slope, rising towards side `high`."""
    ry = YAW[high]
    c, s = math.cos(ry), math.sin(ry)
    out = []
    if attic:
        out.append(Prim("Gable", "W", cu, y0 + rise / 2, cv, width, rise, dep, st["wall"], st["wall_mat"], flags, ry, 0.0))
    if slab:
        t, ov_e, ov_g = 0.5, 1.2, 0.8
        th = math.atan2(rise, dep)
        sl = math.hypot(dep, rise)
        mid = (sl - ov_e) / 2                                  # slab runs from below the eave up to the ridge
        y = y0 + math.sin(th) * mid + math.cos(th) * t / 2
        z = -dep / 2 + math.cos(th) * mid - math.sin(th) * t / 2
        out.append(Prim("Roof", "B", cu + z * s, y, cv + z * c, width + 2 * ov_g, t, sl + ov_e,
                        st["roof"], st["roof_mat"], 0, ry, -th))
    return out


def _gable(rect, y0, roof_h, st, flags=0, slab=True):
    cu, cv, lu, lv = rect
    if lu >= lv:
        return (_slope(cu, cv - lv / 4, y0, lu, lv / 2, roof_h, "+v", st, flags=flags, slab=slab)
                + _slope(cu, cv + lv / 4, y0, lu, lv / 2, roof_h, "-v", st, flags=flags, slab=slab))
    return (_slope(cu - lu / 4, cv, y0, lv, lu / 2, roof_h, "+u", st, flags=flags, slab=slab)
            + _slope(cu + lu / 4, cv, y0, lv, lu / 2, roof_h, "-u", st, flags=flags, slab=slab))


def _flat(rect, y0, st):
    cu, cv, lu, lv = rect
    return [Prim("Roof", "B", cu, y0 + 0.4, cv, lu + 1.0, 0.8, lv + 1.0, st["roof"], st["roof_mat"], 0, 0.0, 0.0)]


def _towards_main(rect, main):
    """Side of an annex that faces the main body."""
    cu, cv, lu, lv = rect
    gap_v = abs(cv - main[1]) - (lv + main[3]) / 2
    gap_u = abs(cu - main[0]) - (lu + main[2]) / 2
    if gap_v > gap_u:
        return "-v" if cv > main[1] else "+v"
    return "-u" if cu > main[0] else "+u"


def _windows(rect, side, rects, levels, wall_h, kind, shed, door_span, cap):
    """Window parts for one wall. door_span: (t0, t1) along this wall taken by the door, or None."""
    _, _, length, _ = _wall(rect, side)
    out = []
    if length < 6.5:
        return out
    if kind == 2:
        n, ww, wh = min(int(length // 21), cap), 5.4, 2.7
    elif kind == 3:                                              # tall church windows
        n, ww, wh = min(int(length // 15), cap), 2.7, 8.0
    else:                                                        # one window per 4 m of wall
        n, ww, wh = min(max(1 if length >= 9 else 0, int(length // 12)), cap), 3.3, 4.0
    sh = wall_h / levels
    for k in range(levels):
        if kind == 2:
            hh = min(wh, sh * 0.3)
            y = k * sh + sh * 0.68
        elif k == 0:
            hh = min(wh, (sh - PLINTH_H) * 0.55)
            y = PLINTH_H + (sh - PLINTH_H) * 0.55
        else:
            hh = min(wh, sh * 0.48)
            y = k * sh + sh * 0.5 + 0.3
        for i in range(n):
            t = -length / 2 + length * (i + 0.5) / n
            if k == 0 and door_span and t + ww / 2 + 0.8 > door_span[0] and t - ww / 2 - 0.8 < door_span[1]:
                continue
            if not _exposed(rect, side, t, ww + 0.5, rects):
                continue
            out.append(_facade("Frame", rect, side, t, y, ww + 0.5, hh + 0.5, 0.14, 0.14, WHITE if shed else None, "SmoothPlastic"))
            out.append(_facade("Glass", rect, side, t, y, ww, hh, 0.2, 0.2, GLASS_COL, "Glass"))
    return out


def build_house(rects, h, levels, kind, area, seed, door_dir):
    """Primitives of a building. kind: 0 house, 1 greenhouse, 2 utility, 3 church. area in m2.

    door_dir: (du, dv) direction from the building to the nearest street, in the building frame.
    """
    rng = random.Random(seed)
    levels = 1 if kind == 3 else max(1, int(levels))            # a church is one tall hall
    st = pick_style(rng, kind, area, levels)
    main = rects[0]
    shed = kind == 0 and area < SHED_AREA
    dwelling = kind in (0, 3) and not shed
    sh = h / levels
    span = min(main[2], main[3])
    flat = kind == 2 or (kind != 3 and (levels >= 3 or span > MAX_GABLE_SPAN))
    roof_h = min(0.36 * span, 22.0) if kind == 3 else min(st["pitch"] * span, 13.5)
    P = []

    # ---- volumes: walls, plinth, roof per rect ----
    heights = []
    for i, r in enumerate(rects):
        cu, cv, lu, lv = r
        big = i == 0 or lu * lv >= 0.5 * main[2] * main[3] or min(lu, lv) >= 15
        if big or kind in (1, 2):
            hi, lv_i = h, levels
        else:
            lv_i = max(1, levels - 1)
            hi = lv_i * sh - (0.17 * sh if levels == 1 else 0)
        heights.append((hi, lv_i))
        gflag = GLASS | NOSHADOW if kind == 1 else 0
        P.append(Prim("Walls", "B", cu, hi / 2, cv, lu, hi, lv, st["wall"], st["wall_mat"], gflag, 0.0, 0.0))
        if dwelling and i == 0:
            P.append(Prim("Plinth", "B", cu, PLINTH_H / 2, cv, lu + 0.5, PLINTH_H, lv + 0.5, st["plinth"], "Concrete", 0, 0.0, 0.0))
        if kind == 1:
            P += _gable(r, hi, min(0.3 * min(lu, lv), 4.0), st, flags=gflag, slab=False)
        elif flat:
            P += _flat(r, hi, st)
        elif big:
            if shed and rng.random() < 0.6:                     # lean-to sheds
                hs = rng.choice(["+v", "-v"]) if lu >= lv else rng.choice(["+u", "-u"])
                dep = lv if lu >= lv else lu
                P += _slope(cu, cv, hi, max(lu, lv), dep, min(0.25 * dep, 3.5), hs, st)
            else:
                P += _gable(r, hi, roof_h if i == 0 else min(st["pitch"] * min(lu, lv), roof_h), st)
        else:
            hs = _towards_main(r, main)
            dep = lv if hs in ("+v", "-v") else lu
            rise = max(0.6, min(0.3 * dep, 4.5, h - 0.2 - hi))
            P += _slope(cu, cv, hi, lu if hs in ("+v", "-v") else lv, dep, rise, hs, st)
    if kind == 1:
        return P

    # ---- door: outermost exposed wall facing the street ----
    door = None                                             # (rect, side, t, width)
    dw = 8.4 if kind == 2 else (2.7 if shed else 3.0)
    for side in sorted(SIDES, key=lambda s: -(SIDES[s][0] * door_dir[0] + SIDES[s][1] * door_dir[1])):
        nu, nv = SIDES[side]
        cands = []
        for i, r in enumerate(rects):
            wu, wv, length, _ = _wall(r, side)
            cands.append((-(wu * nu + wv * nv), -length, i))
        for _, neg_len, i in sorted(cands):
            length, r = -neg_len, rects[i]
            w = dw if length >= dw + 3 else 3.0
            if length < w + 1.5:
                continue
            off = rng.choice([-1, 1]) * 0.22 * length if length >= 15 and kind != 2 else 0.0
            for t in (off, 0.0, -off):
                if _exposed(r, side, t, w + 0.8, rects):
                    door = (i, side, t, w)
                    break
            if door:
                break
        if door:
            break
    door_span = None
    if door:
        i, side, t, w = door
        r, (hi, _) = rects[i], heights[i]
        base = PLINTH_H if dwelling else 0.0
        if kind == 2 and w > 4:
            dh = min(7.5, hi - 1.2)
            P.append(_facade("Door", r, side, t, dh / 2, w, dh, 0.25, 0.12, st["door"], "Metal"))
        else:
            dh = min(6.3, hi - base - 0.3)
            if not shed:
                P.append(_facade("DoorFrame", r, side, t, base + (dh + 0.35) / 2, w + 0.7, dh + 0.35, 0.14, 0.08, st["trim"], "SmoothPlastic"))
            P.append(_facade("Door", r, side, t, base + dh / 2, w, dh, 0.25, 0.16, st["door"], "WoodPlanks"))
        if dwelling:
            P.append(_facade("Porch", r, side, t, PLINTH_H / 2, w + 2.4, PLINTH_H, 3.6, 3.6, st["plinth"], "Concrete", 0))
            if rng.random() < 0.5:
                cy = base + dh + 1.0
                P.append(_facade("Canopy", r, side, t, cy, w + 2.8, 0.3, 4.0, 4.0, st["roof"], st["roof_mat"], NOCOL))
                for s in (-1, 1):
                    P.append(_facade("Post", r, side, t + s * (w / 2 + 1.0), (PLINTH_H + cy) / 2, 0.35, cy - PLINTH_H, 0.35, 3.6,
                                     st["trim"], "WoodPlanks", DECOR))
        door_span = (t - w / 2, t + w / 2)

    # ---- windows ----
    cap = 4 if kind == 2 else (8 if levels >= 3 else 5)          # windows per wall and level
    win = []
    for i, r in enumerate(rects):
        hi, lv_i = heights[i]
        for side in SIDES:
            if shed and not (door and side == door[1] and i == door[0]):
                continue
            if kind == 2 and area < 40:
                continue
            span_here = door_span if door and door[0] == i and door[1] == side else None
            win += _windows(r, side, rects, lv_i, hi, kind, shed, span_here, cap)
    if shed:
        win = win[:2]                                       # one small window next to the door
    for p in win:
        if p.color is None:
            p = p._replace(color=st["trim"])
        P.append(p)

    # ---- attic windows, chimney ----
    if dwelling and not flat and roof_h >= 6.5:                 # one attic window, on the gable end nearer the street
        ends = ["+u", "-u"] if main[2] >= main[3] else ["+v", "-v"]
        rng.shuffle(ends)
        ends.sort(key=lambda s: -(SIDES[s][0] * door_dir[0] + SIDES[s][1] * door_dir[1]))
        side = next((s for s in ends if _exposed(main, s, 0.0, 3.4, rects)), None)
        if side:
            y = h + roof_h * 0.38
            P.append(_facade("AtticFrame", main, side, 0.0, y, 3.2, 3.2, 0.14, 0.14, st["trim"], "SmoothPlastic"))
            P.append(_facade("AtticGlass", main, side, 0.0, y, 2.7, 2.7, 0.2, 0.2, GLASS_COL, "Glass"))
    if kind == 0 and dwelling and not flat and rng.random() < 0.75:
        along = rng.choice([-1, 1]) * 0.22 * max(main[2], main[3])
        across = 0.18 * span
        cu, cv = (main[0] + along, main[1] + across) if main[2] >= main[3] else (main[0] + across, main[1] + along)
        y0, y1 = h + 0.3 * roof_h, h + roof_h + 2.4
        P.append(Prim("Chimney", "B", cu, (y0 + y1) / 2, cv, 1.8, y1 - y0, 1.8, CHIMNEY, "Brick", NOCOL, 0.0, 0.0))
    if kind == 3:
        ridge = h + roof_h
        gold = (230, 185, 60)
        d = max(7.0, 0.3 * span)                                 # drum diameter
        drum_top = ridge - 0.25 * roof_h + 0.9 * d               # the drum is sunk into the roof
        dome = 1.15 * d
        P.append(Prim("Drum", "C", main[0], drum_top - 0.45 * d, main[1], d, 0.9 * d, d, WHITE, "Plaster", NOCOL, 0.0, 0.0))
        P.append(Prim("Dome", "S", main[0], drum_top + 0.3 * dome, main[1], dome, dome, dome, gold, "Metal", NOCOL, 0.0, 0.0))
        cy = drum_top + 0.8 * dome + 2.2
        P.append(Prim("Cross", "B", main[0], cy, main[1], 0.3, 4.5, 0.3, gold, "Metal", DECOR, 0.0, 0.0))
        P.append(Prim("Cross", "B", main[0], cy + 0.8, main[1], 2.2, 0.3, 0.3, gold, "Metal", DECOR, 0.0, 0.0))
    return P
