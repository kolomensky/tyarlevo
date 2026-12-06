"""Pure 2D geometry for the map builder. Points are (x, z) in studs.

A building frame is (x0, z0, a): origin in world coordinates and yaw `a`, matching
Roblox `CFrame.new(x0, y, z0) * CFrame.Angles(0, a, 0)`. Local axis u (Roblox X) is
the long axis of the footprint, v (Roblox Z) the short one.
A rect is (cu, cv, lu, lv): centre and size in that frame.
"""
import math


def poly_area(r):
    return abs(sum(x1 * z2 - x2 * z1 for (x1, z1), (x2, z2) in zip(r, r[1:] + r[:1]))) / 2


def point_in_ring(x, z, ring):
    inside = False
    for (x1, z1), (x2, z2) in zip(ring, ring[1:] + ring[:1]):
        if (z1 > z) != (z2 > z) and x < x1 + (z - z1) * (x2 - x1) / (z2 - z1):
            inside = not inside
    return inside


def axes(a):
    """Unit vectors of the frame's u and v axes in world (x, z)."""
    ux, uz = math.cos(a), -math.sin(a)
    return ux, uz, -uz, ux


def to_world(x0, z0, a, lu, lv):
    ux, uz, vx, vz = axes(a)
    return (x0 + lu * ux + lv * vx, z0 + lu * uz + lv * vz)


def to_local(x0, z0, a, x, z):
    ux, uz, vx, vz = axes(a)
    dx, dz = x - x0, z - z0
    return (dx * ux + dz * uz, dx * vx + dz * vz)


def hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def min_rect(pts):
    """Minimum-area bounding rectangle: (x, z, L, W, a) with L >= W."""
    h = hull(pts)
    best = None
    for (x1, z1), (x2, z2) in zip(h, h[1:] + h[:1]):
        ln = math.hypot(x2 - x1, z2 - z1)
        if ln < 1e-6:
            continue
        ux, uz = (x2 - x1) / ln, (z2 - z1) / ln
        vx, vz = -uz, ux
        us = [px * ux + pz * uz for px, pz in h]
        vs = [px * vx + pz * vz for px, pz in h]
        area = (max(us) - min(us)) * (max(vs) - min(vs))
        if best is None or area < best[0]:
            cu = (max(us) + min(us)) / 2
            cv = (max(vs) + min(vs)) / 2
            best = (area, cu * ux + cv * vx, cu * uz + cv * vz, max(us) - min(us), max(vs) - min(vs), ux, uz)
    _, x, z, du, dv, ux, uz = best
    if dv > du:                       # make u the long axis
        du, dv = dv, du
        ux, uz = -uz, ux
    return x, z, du, dv, math.atan2(-uz, ux)


def clean_ring(pts, min_edge=0.3, collinear_deg=12.0):
    """Drop the closing point, near-duplicate points and vertices on an (almost) straight line."""
    ring = []
    for p in pts:
        if not ring or math.dist(p, ring[-1]) >= min_edge:
            ring.append(p)
    while len(ring) > 1 and math.dist(ring[0], ring[-1]) < min_edge:
        ring.pop()
    changed = True
    while changed and len(ring) > 3:
        changed = False
        for i in range(len(ring)):
            ax, az = ring[i - 1]
            bx, bz = ring[i]
            cx, cz = ring[(i + 1) % len(ring)]
            v1 = (bx - ax, bz - az)
            v2 = (cx - bx, cz - bz)
            turn = abs(math.degrees(math.atan2(v1[0] * v2[1] - v1[1] * v2[0], v1[0] * v2[0] + v1[1] * v2[1])))
            if turn < collinear_deg:
                ring.pop(i)
                changed = True
                break
    return ring


def _dominant_angle(ring):
    """Length-weighted mean direction of the edges, modulo 90 degrees."""
    sx = sz = 0.0
    for (x1, z1), (x2, z2) in zip(ring, ring[1:] + ring[:1]):
        ln = math.hypot(x2 - x1, z2 - z1)
        th = math.atan2(z2 - z1, x2 - x1)
        sx += ln * math.cos(4 * th)
        sz += ln * math.sin(4 * th)
    return math.atan2(sz, sx) / 4


def _sweep(verts):
    """Rectilinear polygon (vertex list) -> rects (u0, u1, v0, v1) by vertical slabs, merged along u."""
    us = sorted({round(u, 6) for u, _ in verts})
    edges = list(zip(verts, verts[1:] + verts[:1]))
    done, live = [], {}
    for ua, ub in zip(us, us[1:]):
        um = (ua + ub) / 2
        vs = sorted(p[1] for p, q in edges if abs(p[1] - q[1]) < 1e-9 and min(p[0], q[0]) < um < max(p[0], q[0]))
        nxt = {}
        for v0, v1 in zip(vs[0::2], vs[1::2]):
            key = (round(v0, 6), round(v1, 6))
            nxt[key] = [live[key][0], ub] if key in live else [ua, ub]
        done += [(s[0], s[1], k[0], k[1]) for k, s in live.items() if k not in nxt]
        live = nxt
    done += [(s[0], s[1], k[0], k[1]) for k, s in live.items()]
    return done


def _greedy(verts):
    """Rectilinear polygon -> rects (u0, u1, v0, v1): repeatedly take the largest rectangle that still fits."""
    us = sorted({round(u, 6) for u, _ in verts})
    vs = sorted({round(v, 6) for _, v in verts})
    nu, nv = len(us) - 1, len(vs) - 1
    free = [[point_in_ring((us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2, verts) for j in range(nv)]
            for i in range(nu)]
    out = []
    while True:
        best = None
        for i0 in range(nu):
            for j0 in range(nv):
                if not free[i0][j0]:
                    continue
                j_max = nv                           # rows usable for every column taken so far
                for i1 in range(i0, nu):
                    j = j0
                    while j < j_max and free[i1][j]:
                        j += 1
                    j_max = j
                    if j_max == j0:
                        break
                    area = (us[i1 + 1] - us[i0]) * (vs[j_max] - vs[j0])
                    if best is None or area > best[0] + 1e-9:
                        best = (area, i0, i1, j0, j_max)
        if best is None:
            return out
        _, i0, i1, j0, j1 = best
        for i in range(i0, i1 + 1):
            for j in range(j0, j1):
                free[i][j] = False
        out.append((us[i0], us[i1 + 1], vs[j0], vs[j1]))


def rect_decompose(pts, tol_deg=15.0, min_jog=1.5, min_side=1.5):
    """Split a right-angled footprint into rectangles.

    Returns (x0, z0, a, [rect, ...]) or None when the outline is not rectilinear.
    """
    ring = clean_ring(pts)
    if len(ring) < 4:
        return None
    th = _dominant_angle(ring)
    ux, uz = math.cos(th), math.sin(th)
    for _ in range(2):                              # second pass after making u the long axis
        vx, vz = -uz, ux
        loc = [(x * ux + z * uz, x * vx + z * vz) for x, z in ring]
        lo_u, hi_u = min(p[0] for p in loc), max(p[0] for p in loc)
        lo_v, hi_v = min(p[1] for p in loc), max(p[1] for p in loc)
        if hi_u - lo_u >= hi_v - lo_v:
            break
        ux, uz = vx, vz
    cu0, cv0 = (lo_u + hi_u) / 2, (lo_v + hi_v) / 2
    loc = [(u - cu0, v - cv0) for u, v in loc]

    # classify edges: [kind, coordinate, length, direction sign]
    E = []
    for (u1, v1), (u2, v2) in zip(loc, loc[1:] + loc[:1]):
        du, dv = u2 - u1, v2 - v1
        ang = math.degrees(math.atan2(abs(dv), abs(du)))
        ln = math.hypot(du, dv)
        if ang < tol_deg:
            E.append(["H", (v1 + v2) / 2, ln, 1 if du > 0 else -1])
        elif ang > 90 - tol_deg:
            E.append(["V", (u1 + u2) / 2, ln, 1 if dv > 0 else -1])
        else:
            return None

    def merge_same_kind():
        i = 0
        while len(E) > 1 and i < len(E):
            a, b = E[i - 1], E[i]
            if a is not b and a[0] == b[0]:
                if a[3] != b[3]:
                    return False                    # zero-width spike
                tot = a[2] + b[2]
                a[1] = (a[1] * a[2] + b[1] * b[2]) / tot
                a[2] = tot
                E.pop(i)
                i = 0
            else:
                i += 1
        return True

    if not merge_same_kind():
        return None
    # remove small jogs: a short edge between two edges running the same way
    while True:
        n = len(E)
        if n < 4:
            return None
        hit = next((i for i in range(n) if E[i][2] < min_jog and E[i - 1][3] == E[(i + 1) % n][3]), None)
        if hit is None:
            break
        a, b = E[hit - 1], E[(hit + 1) % n]
        tot = a[2] + b[2]
        a[1] = (a[1] * a[2] + b[1] * b[2]) / tot
        a[2] = tot
        for e in (E[hit], b):
            E.remove(e)
        if not merge_same_kind():
            return None
    n = len(E)
    if n < 4 or n % 2 or any(E[i][0] == E[i - 1][0] for i in range(n)):
        return None

    verts = []
    for i in range(n):
        prev, cur = E[i - 1], E[i]
        verts.append((prev[1], cur[1]) if cur[0] == "H" else (cur[1], prev[1]))

    by_u = _sweep(verts)
    by_v = [(u0, u1, v0, v1) for v0, v1, u0, u1 in _sweep([(v, u) for u, v in verts])]

    def score(rs):
        return (len(rs), -max((r[1] - r[0]) * (r[3] - r[2]) for r in rs)) if rs else (10 ** 9, 0)

    raw = min((by_u, by_v, _greedy(verts)), key=score)       # fewest pieces, then the biggest main body
    rects = [((u0 + u1) / 2, (v0 + v1) / 2, u1 - u0, v1 - v0) for u0, u1, v0, v1 in raw
             if u1 - u0 >= min_side and v1 - v0 >= min_side]
    if not rects:
        return None
    rects.sort(key=lambda r: -r[2] * r[3])
    area = poly_area(ring)
    if not 0.85 * area <= sum(r[2] * r[3] for r in rects) <= 1.15 * area:
        return None
    x0 = cu0 * ux + cv0 * vx
    z0 = cu0 * uz + cv0 * vz
    return x0, z0, math.atan2(-uz, ux), rects


def footprint(pts, max_rects=8):
    """Frame and rectangles for a building outline; irregular or too complex -> bounding rectangle."""
    res = rect_decompose(pts)
    if res is None or len(res[3]) > max_rects:
        x, z, L, W, a = min_rect(pts)
        return x, z, a, [(0, 0, L, W)]
    return res


def walk(pts, step, first):
    """Points every `step` along a polyline starting at distance `first`: [(x, z, dx, dz)]."""
    out, acc, nxt = [], 0.0, first
    for p, q in zip(pts, pts[1:]):
        ln = math.dist(p, q)
        if ln < 1e-9:
            continue
        dx, dz = (q[0] - p[0]) / ln, (q[1] - p[1]) / ln
        while nxt <= acc + ln + 1e-9:
            f = nxt - acc
            out.append((p[0] + dx * f, p[1] + dz * f, dx, dz))
            nxt += step
        acc += ln
    return out


def cut_gaps(length, centers, half, min_len=0.0):
    """Intervals of [0, length] left after removing [c - half, c + half] around each centre."""
    cuts = sorted((max(0.0, c - half), min(float(length), c + half)) for c in centers)
    out, pos = [], 0.0
    for a, b in cuts:
        if b <= a:
            continue
        if a - pos > max(min_len, 1e-9):
            out.append((pos, a))
        pos = max(pos, b)
    if length - pos > max(min_len, 1e-9):
        out.append((pos, length))
    return out


def nearest_on_lines(x, z, lines):
    """Closest point on a set of polylines: (distance, px, pz, dx, dz) with the segment's unit direction."""
    best = None
    for pts in lines:
        for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
            ex, ez = x2 - x1, z2 - z1
            l2 = ex * ex + ez * ez
            if l2 < 1e-12:
                continue
            t = max(0.0, min(1.0, ((x - x1) * ex + (z - z1) * ez) / l2))
            px, pz = x1 + ex * t, z1 + ez * t
            d = math.hypot(x - px, z - pz)
            if best is None or d < best[0]:
                ln = math.sqrt(l2)
                best = (d, px, pz, ex / ln, ez / ln)
    return best
