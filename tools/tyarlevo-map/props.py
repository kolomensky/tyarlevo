"""Street furniture as rows of primitives: (x, z, yaw, model name, [Prim, ...]).

World position of a primitive: frame origin (x, z) plus its (x, z) rotated by the frame yaw,
see geom.axes. Lengths in studs (3 studs = 1 m), y is measured from the ground.
"""
import math
import random
import zlib

import geom
from houses import Prim, NOCOL, NOSHADOW, GLASS, MESH, DECOR

GATE_W = 10.5            # 3.5 m
GATE_SNAP = 6.0          # a gate belongs to a fence or driveway within 2 m
LAMP_OFFSET = 3.6        # lamp post stands 1.2 m off the road edge

LEAF = [(60, 120, 55), (75, 135, 60), (50, 105, 60), (90, 140, 70)]
STEEL = (150, 156, 160)
CONCRETE = (150, 150, 146)


def yaw_for(dx, dz):
    """Frame yaw whose local x axis points along (dx, dz)."""
    return math.atan2(-dz, dx)


def _seed(*vals):
    return zlib.crc32(repr(vals).encode())


def _fence_style(osm_id, kind):
    """(colour, material, height, thickness, flags, centre y or None for standing on the ground)."""
    rng = random.Random(osm_id)
    if kind == "wall":
        c, m = rng.choice([((170, 96, 70), "Brick"), ((190, 186, 176), "Concrete"), ((206, 196, 180), "Brick")])
        return c, m, 6.0, 0.9, 0, None
    if kind == "hedge":
        return (70, 120, 60), "Grass", 4.5, 3.0, 0, None
    if kind == "kerb":
        return (175, 172, 165), "Concrete", 0.75, 0.75, NOSHADOW, None
    if kind == "guard_rail":
        return (170, 174, 178), "Metal", 1.0, 0.3, 0, 2.2
    if kind != "fence":
        return None
    r = rng.random()
    if r < 0.5:                                                  # profiled metal sheet
        c = rng.choice([(96, 70, 56), (52, 92, 66), (96, 100, 106), (118, 44, 40), (70, 90, 120), (124, 104, 84)])
        return c, "Metal", rng.choice([5.7, 6.0]), 0.25, 0, None
    if r < 0.75:                                                 # wooden planks
        c = rng.choice([(150, 120, 84), (126, 92, 66), (150, 146, 136), (104, 134, 98)])
        return c, "WoodPlanks", rng.choice([4.5, 5.1]), 0.3, 0, None
    return STEEL, "Metal", 4.8, 0.12, MESH | NOSHADOW, None      # chain-link


def fence_rows(ways, gates):
    """ways: [(osm id, barrier kind, [(x, z), ...])]; gates: [(x, z)] that cut a passage."""
    rows = []
    for osm_id, kind, pts in ways:
        style = _fence_style(osm_id, kind)
        if style is None or len(pts) < 2:
            continue
        color, mat, h, th, flags, cy = style
        x0, z0 = pts[0]
        prims = []
        for p, q in zip(pts, pts[1:]):
            ln = math.dist(p, q)
            if ln < 0.3:
                continue
            dx, dz = (q[0] - p[0]) / ln, (q[1] - p[1]) / ln
            cuts = []
            for gx, gz in gates:
                t = (gx - p[0]) * dx + (gz - p[1]) * dz
                perp = abs((gx - p[0]) * dz - (gz - p[1]) * dx)
                if perp <= GATE_SNAP and -1.0 <= t <= ln + 1.0:
                    cuts.append(t)
            for a, b in geom.cut_gaps(ln, cuts, GATE_W / 2, min_len=1.0):
                a2 = a - (th / 2 if a == 0 else 0)               # close the corner at uncut ends
                b2 = b + (th / 2 if b == ln else 0)
                m = (a2 + b2) / 2
                prims.append(Prim("Panel", "B", p[0] + dx * m - x0, h / 2 if cy is None else cy, p[1] + dz * m - z0,
                                  b2 - a2, h, th, color, mat, flags, yaw_for(dx, dz), 0.0))
        if kind == "guard_rail":
            for x, z in pts:
                prims.append(Prim("Post", "B", x - x0, 1.1, z - z0, 0.4, 2.2, 0.4, color, mat, DECOR, 0.0, 0.0))
        if prims:
            rows.append((x0, z0, 0.0, kind.title().replace("_", ""), prims))
    return rows


def gate_rows(gates, fence_lines, road_lines):
    """A gate is laid along the fence it sits on, else across the driveway; otherwise it is skipped."""
    rows = []
    for gx, gz in gates:
        near = geom.nearest_on_lines(gx, gz, fence_lines)
        if near and near[0] <= GATE_SNAP:
            _, cx, cz, dx, dz = near
        else:
            near = geom.nearest_on_lines(gx, gz, road_lines)
            if not near or near[0] > GATE_SNAP:
                continue
            cx, cz, dx, dz = gx, gz, -near[4], near[3]
        rng = random.Random(_seed(round(gx), round(gz)))
        color = rng.choice([(70, 74, 80), (96, 62, 42), (52, 92, 66), (118, 44, 40), (84, 92, 104)])
        post = rng.choice([((170, 96, 70), "Brick"), ((96, 100, 106), "Metal"), ((206, 196, 180), "Brick")])
        prims = [Prim("Gate", "B", 0, 2.9, 0, GATE_W, 5.6, 0.35, color, "Metal", NOCOL, 0.0, 0.0)]
        for s in (-1, 1):
            prims.append(Prim("GatePost", "B", s * (GATE_W / 2 + 0.4), 3.2, 0, 0.8, 6.4, 0.8, post[0], post[1], 0, 0.0, 0.0))
        rows.append((cx, cz, yaw_for(dx, dz), "Gate", prims))
    return rows


def synthetic_lamps(lit_ways, real_lamps, step=105.0, min_gap=75.0):
    """Lamp posts along lit streets where none is mapped: [(x, z, tx, tz)], (tx, tz) points at the road."""
    out = []
    taken = list(real_lamps)
    for pts, width in lit_ways:
        for x, z, dx, dz in geom.walk(pts, step, step / 2):
            nx, nz = -dz, dx
            off = width / 2 + LAMP_OFFSET
            px, pz = x + nx * off, z + nz * off
            if any(math.hypot(px - ox, pz - oz) < min_gap for ox, oz in taken):
                continue
            taken.append((px, pz))
            out.append((px, pz, -nx, -nz))
    return out


def lamp_row(x, z, tx, tz):
    prims = [
        Prim("Pole", "C", 0, 12, 0, 0.6, 24, 0.6, CONCRETE, "Concrete", 0, 0.0, 0.0),
        Prim("Arm", "B", 2.0, 23.6, 0, 4.5, 0.3, 0.3, STEEL, "Metal", DECOR, 0.0, 0.0),
        Prim("Lamp", "B", 4.0, 23.3, 0, 1.8, 0.4, 0.9, (250, 245, 225), "SmoothPlastic", DECOR, 0.0, 0.0),
    ]
    return (x, z, yaw_for(tx, tz), "StreetLamp", prims)


def pole_row(x, z, dx, dz):
    """Power pole; (dx, dz) is the direction of the line, the crossarm goes across it."""
    prims = [
        Prim("Pole", "C", 0, 13.5, 0, 0.9, 27, 0.9, CONCRETE, "Concrete", 0, 0.0, 0.0),
        Prim("Crossarm", "B", 0, 25.6, 0, 0.4, 0.4, 5.4, (110, 100, 90), "Metal", DECOR, 0.0, 0.0),
    ]
    return (x, z, yaw_for(dx, dz), "PowerPole", prims)


def wire_row(pts, y):
    x0, z0 = pts[0]
    prims = []
    for p, q in zip(pts, pts[1:]):
        ln = math.dist(p, q)
        if ln < 1:
            continue
        dx, dz = (q[0] - p[0]) / ln, (q[1] - p[1]) / ln
        for s in (-1, 1):
            cx = (p[0] + q[0]) / 2 - dz * s * 2.2
            cz = (p[1] + q[1]) / 2 + dx * s * 2.2
            prims.append(Prim("Wire", "B", cx - x0, y, cz - z0, ln, 0.12, 0.12, (40, 40, 44), "SmoothPlastic",
                              DECOR, yaw_for(dx, dz), 0.0))
    return (x0, z0, 0.0, "PowerLine", prims)


def zebra_row(px, pz, dx, dz, width, top):
    """Pedestrian crossing at a point of a road running along (dx, dz); top is the road surface height."""
    n = int((width - 0.6) // 2.4)
    prims = [Prim("Zebra", "B", 0, top + 0.05, (i - (n - 1) / 2) * 2.4, 12, 0.1, 1.2, (245, 245, 240),
                  "SmoothPlastic", DECOR, 0.0, 0.0) for i in range(n)]
    return (px, pz, yaw_for(dx, dz), "Crossing", prims)


def tree_row(x, z, seed, needle=False):
    rng = random.Random(seed)
    s = rng.uniform(0.9, 1.5)
    if needle:
        prims = [Prim("Trunk", "C", 0, 3 * s, 0, 1.2 * s, 6 * s, 1.2 * s, (95, 70, 50), "Wood", 0, 0.0, 0.0)]
        for i, (d, hh) in enumerate(((9, 6), (6.5, 6), (3.5, 5))):
            prims.append(Prim("Crown", "C", 0, (7 + i * 4.5) * s, 0, d * s, hh * s, d * s, (40, 90, 60), "Grass", NOCOL, 0.0, 0.0))
    else:
        th = 10 * s
        prims = [Prim("Trunk", "C", 0, th / 2, 0, 1.6 * s, th, 1.6 * s, (105, 75, 50), "Wood", 0, 0.0, 0.0),
                 Prim("Crown", "S", 0, th + 3.5 * s, 0, 11 * s, 11 * s, 11 * s, rng.choice(LEAF), "Grass", NOCOL, 0.0, 0.0)]
    return (x, z, 0.0, "Tree", [p._replace(**{k: round(getattr(p, k), 2) for k in ("y", "sx", "sy", "sz")}) for p in prims])


def bench_row(x, z, fx, fz):
    """Bench facing (fx, fz)."""
    wood, mat = (150, 110, 70), "WoodPlanks"
    prims = [Prim("Seat", "B", 0, 1.5, 0, 1.5, 0.4, 5.4, wood, mat, 0, 0.0, 0.0),
             Prim("Back", "B", -0.75, 2.4, 0, 0.3, 1.6, 5.4, wood, mat, NOCOL, 0.0, 0.0)]
    for s in (-1, 1):
        prims.append(Prim("Leg", "B", 0, 0.65, s * 2.2, 1.2, 1.3, 0.3, (60, 60, 64), "Metal", DECOR, 0.0, 0.0))
    return (x, z, yaw_for(fx, fz), "Bench", prims)


def well_row(x, z):
    prims = [Prim("Ring", "C", 0, 1.2, 0, 3.6, 2.4, 3.6, (130, 128, 122), "Cobblestone", 0, 0.0, 0.0),
             Prim("Roof", "B", 0, 5.9, 0, 4.6, 0.35, 3.4, (96, 62, 42), "WoodPlanks", NOCOL, 0.0, 0.0)]
    for s in (-1, 1):
        prims.append(Prim("Post", "B", s * 1.5, 4.1, 0, 0.35, 3.4, 0.35, (126, 92, 66), "WoodPlanks", DECOR, 0.0, 0.0))
    return (x, z, random.Random(_seed(round(x), round(z))).uniform(0, math.pi), "Well", prims)


def tap_row(x, z):
    blue = (70, 100, 140)
    return (x, z, 0.0, "WaterTap", [Prim("Post", "C", 0, 1.5, 0, 0.7, 3.0, 0.7, blue, "Metal", 0, 0.0, 0.0),
                                   Prim("Spout", "B", 0.6, 2.6, 0, 1.1, 0.25, 0.25, blue, "Metal", DECOR, 0.0, 0.0)])


def bus_sign_row(x, z, tx, tz):
    return (x, z, yaw_for(tx, tz), "BusStopSign",
            [Prim("Pole", "C", 0, 4.25, 0, 0.3, 8.5, 0.3, STEEL, "Metal", 0, 0.0, 0.0),
             Prim("Plate", "B", 0, 7.4, 0, 0.15, 2.0, 2.0, (250, 200, 40), "SmoothPlastic", DECOR, 0.0, 0.0)])


def shelter_row(x, z, a, ou, ov):
    """Bus shelter with its long axis along the frame's u; (ou, ov) is the local direction of the open side."""
    side = 1 if ov >= 0 else -1
    glass = (150, 190, 200)
    prims = [Prim("Back", "B", 0, 3.3, -side * 1.6, 9.6, 6.6, 0.25, glass, "Glass", GLASS, 0.0, 0.0),
             Prim("Roof", "B", 0, 6.9, 0, 10.4, 0.3, 4.4, (96, 100, 106), "Metal", 0, 0.0, 0.0),
             Prim("Bench", "B", 0, 1.5, -side * 0.9, 6.6, 0.4, 1.2, (150, 110, 70), "WoodPlanks", 0, 0.0, 0.0)]
    for s in (-1, 1):
        prims.append(Prim("Side", "B", s * 4.8, 3.3, 0, 0.25, 6.6, 3.2, glass, "Glass", GLASS, 0.0, 0.0))
    return (x, z, a, "BusShelter", prims)
