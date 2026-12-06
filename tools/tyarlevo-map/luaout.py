"""Rows of primitives -> Luau source for lua_lib's prims(folder, clear, palette, names, rows).

Row: {x, z, yaw, "ModelName", {prim, ...}}
Prim: {shape, x, y, z, sx, sy, sz, palette idx, material idx, flags, name idx [, ry [, rx]]}
Indices are 0-based; shape 0 block, 1 wedge, 2 vertical cylinder, 3 ball.
"""
from houses import MATERIALS

SHAPES = {"B": 0, "W": 1, "C": 2, "S": 3}


def num(v, digits=2):
    s = ("%.*f" % (digits, v)).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _body(folder, clear, rows):
    pal, names, out = {}, {}, []
    for x, z, a, model, prims in rows:
        ps = []
        for p in prims:
            f = [str(SHAPES[p.shape]), num(p.x), num(p.y), num(p.z), num(p.sx), num(p.sy), num(p.sz),
                 str(pal.setdefault(tuple(p.color), len(pal))), str(MATERIALS.index(p.mat)), str(p.flags),
                 str(names.setdefault(p.name, len(names)))]
            if abs(p.ry) > 1e-9 or abs(p.rx) > 1e-9:
                f.append(num(p.ry, 4))
            if abs(p.rx) > 1e-9:
                f.append(num(p.rx, 4))
            ps.append("{" + ",".join(f) + "}")
        out.append('{%s,%s,%s,"%s",{%s}}' % (num(x), num(z), num(a, 4), model, ",".join(ps)))
    pal_src = "{" + ",".join("{%d,%d,%d}" % c for c in pal) + "}"
    names_src = "{" + ",".join('"%s"' % n for n in names) + "}"
    return 'return prims("%s",%s,%s,%s,{\n%s\n})' % (folder, "true" if clear else "false", pal_src, names_src, ",\n".join(out))


def prim_chunks(folder, rows, max_prims=2500):
    """Split rows into Luau chunk bodies; the first one clears the folder."""
    groups, cur, n = [], [], 0
    for r in rows:
        if cur and n + len(r[4]) > max_prims:
            groups.append(cur)
            cur, n = [], 0
        cur.append(r)
        n += len(r[4])
    groups.append(cur)
    return [_body(folder, i == 0, g) for i, g in enumerate(groups)]
