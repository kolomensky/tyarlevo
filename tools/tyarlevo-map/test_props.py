"""Tests for props.py: fences, gates, lamps, crossings and other street furniture as rows of primitives."""
import math
import unittest

import houses
import props
from houses import NOCOL, MESH


def named(prims, *names):
    return [p for p in prims if p.name in names]


def world(row, p):
    """World (x, z) of a primitive of a row (x, z, a, name, prims)."""
    x, z, a = row[0], row[1], row[2]
    return (x + p.x * math.cos(a) + p.z * math.sin(a), z - p.x * math.sin(a) + p.z * math.cos(a))


def covered(row, p):
    """World interval ends of a panel laid along its own x axis."""
    cx, cz = world(row, p)
    ang = row[2] + p.ry
    hx, hz = math.cos(ang) * p.sx / 2, -math.sin(ang) * p.sx / 2
    return (cx - hx, cz - hz), (cx + hx, cz + hz)


class Fences(unittest.TestCase):
    def test_one_panel_per_segment_along_the_segment(self):
        rows = props.fence_rows([(1, "fence", [(0, 0), (60, 0), (60, 30)])], [])
        self.assertEqual(len(rows), 1)
        panels = named(rows[0][4], "Panel")
        self.assertEqual(len(panels), 2)
        a, b = covered(rows[0], panels[0])
        self.assertAlmostEqual(a[1], 0, places=3); self.assertAlmostEqual(b[1], 0, places=3)
        self.assertGreaterEqual(abs(b[0] - a[0]), 60)
        a, b = covered(rows[0], panels[1])
        self.assertAlmostEqual(a[0], 60, places=3); self.assertAlmostEqual(b[0], 60, places=3)
        self.assertGreaterEqual(abs(b[1] - a[1]), 30)

    def test_panel_stands_on_the_ground(self):
        for p in named(props.fence_rows([(1, "fence", [(0, 0), (60, 0)])], [])[0][4], "Panel"):
            self.assertAlmostEqual(p.y - p.sy / 2, 0)

    def test_gate_cuts_a_gap_in_the_fence(self):
        rows = props.fence_rows([(1, "fence", [(0, 0), (60, 0)])], [(30, 0.5)])
        panels = named(rows[0][4], "Panel")
        self.assertEqual(len(panels), 2)
        for p in panels:
            (ax, _), (bx, _) = covered(rows[0], p)
            lo, hi = min(ax, bx), max(ax, bx)
            self.assertTrue(hi <= 30 - props.GATE_W / 2 + 0.01 or lo >= 30 + props.GATE_W / 2 - 0.01, (lo, hi))

    def test_gate_far_from_the_fence_leaves_it_whole(self):
        rows = props.fence_rows([(1, "fence", [(0, 0), (60, 0)])], [(30, 12)])
        self.assertEqual(len(named(rows[0][4], "Panel")), 1)

    def test_wall_is_thicker_and_kerb_is_low(self):
        def panel(kind):
            return named(props.fence_rows([(5, kind, [(0, 0), (60, 0)])], [])[0][4], "Panel")[0]
        self.assertGreater(panel("wall").sz, panel("fence").sz)
        self.assertLess(panel("kerb").sy, 1.0)
        self.assertGreater(panel("fence").sy, 4.0)

    def test_fences_vary_and_some_are_see_through_mesh(self):
        looks = set()
        mesh = 0
        for i in range(80):
            p = named(props.fence_rows([(i, "fence", [(0, 0), (60, 0)])], [])[0][4], "Panel")[0]
            looks.add((p.color, p.mat))
            mesh += bool(p.flags & MESH)
        self.assertGreaterEqual(len(looks), 6)
        self.assertGreater(mesh, 5)
        self.assertLess(mesh, 40)

    def test_same_way_id_gives_the_same_fence(self):
        w = [(77, "fence", [(0, 0), (60, 0)])]
        self.assertEqual(props.fence_rows(w, []), props.fence_rows(w, []))

    def test_unknown_barrier_kinds_are_skipped(self):
        self.assertEqual(props.fence_rows([(1, "bollard", [(0, 0), (9, 0)])], []), [])


class Gates(unittest.TestCase):
    def test_gate_is_aligned_with_the_fence_and_passable(self):
        rows = props.gate_rows([(30, 0.5)], [[(0, 0), (60, 0)]], [])
        self.assertEqual(len(rows), 1)
        leaf = named(rows[0][4], "Gate")[0]
        self.assertTrue(leaf.flags & NOCOL)
        (ax, az), (bx, bz) = covered(rows[0], leaf)
        self.assertAlmostEqual(az, 0, places=3); self.assertAlmostEqual(bz, 0, places=3)
        self.assertAlmostEqual((ax + bx) / 2, 30, places=3)
        self.assertAlmostEqual(abs(bx - ax), props.GATE_W, places=3)

    def test_gate_without_fence_stands_across_the_driveway(self):
        rows = props.gate_rows([(0, 30)], [], [[(0, 0), (0, 60)]])
        (ax, az), (bx, bz) = covered(rows[0], named(rows[0][4], "Gate")[0])
        self.assertAlmostEqual(az, 30, places=3); self.assertAlmostEqual(bz, 30, places=3)

    def test_gate_with_nothing_around_is_skipped(self):
        self.assertEqual(props.gate_rows([(0, 0)], [[(500, 0), (600, 0)]], []), [])


class Lamps(unittest.TestCase):
    def test_synthetic_lamps_every_step_beside_the_road(self):
        got = props.synthetic_lamps([([(0, 0), (420, 0)], 18.0)], [], step=105)
        self.assertEqual(len(got), 4)
        for x, z, tx, tz in got:
            self.assertAlmostEqual(abs(z), 18.0 / 2 + props.LAMP_OFFSET)
            self.assertAlmostEqual(tx, 0, places=6)
            self.assertAlmostEqual(tz, -z / abs(z))             # arm points back at the road

    def test_no_synthetic_lamp_next_to_a_mapped_one(self):
        got = props.synthetic_lamps([([(0, 0), (420, 0)], 18.0)], [(160, 8)], step=105)
        self.assertEqual(len(got), 3)

    def test_two_lit_ways_do_not_double_up_at_a_junction(self):
        ways = [([(0, 0), (210, 0)], 18.0), ([(52.5, 0), (52.5, 120)], 18.0)]
        got = props.synthetic_lamps(ways, [], step=105)
        self.assertEqual(len(got), 2)

    def test_lamp_head_hangs_over_the_road_side(self):
        row = props.lamp_row(100, 50, 0, -1)                    # road is towards -z
        head = named(row[4], "Lamp")[0]
        pole = named(row[4], "Pole")[0]
        self.assertEqual(pole.shape, "C")
        hx, hz = world(row, head)
        self.assertAlmostEqual(hx, 100, places=3)
        self.assertLess(hz, 50 - 2)
        self.assertGreater(head.y, 18)


class Crossing(unittest.TestCase):
    def test_zebra_stripes_span_the_road_width(self):
        row = props.zebra_row(0, 0, 1, 0, 27.0, 0.7)            # road along x, 9 m wide
        stripes = named(row[4], "Zebra")
        self.assertGreaterEqual(len(stripes), 8)
        for p in stripes:
            x, z = world(row, p)
            self.assertLessEqual(abs(z) + p.sz / 2, 27.0 / 2 + 0.01)
            self.assertAlmostEqual(x, 0, places=3)
            self.assertAlmostEqual(p.y - p.sy / 2, 0.7, places=3)
            self.assertTrue(p.flags & NOCOL)

    def test_stripes_run_along_the_road(self):
        row = props.zebra_row(0, 0, 0, 1, 27.0, 0.7)            # road along z
        for p in named(row[4], "Zebra"):
            (ax, az), (bx, bz) = covered(row, p)
            self.assertAlmostEqual(ax, bx, places=3)
            self.assertGreater(abs(bz - az), 8)


class Wires(unittest.TestCase):
    def test_wire_spans_between_consecutive_poles(self):
        row = props.wire_row([(0, 0), (90, 0), (90, 120)], 26.0)
        wires = named(row[4], "Wire")
        self.assertEqual(len(wires), 4)                         # two wires per span
        lengths = sorted(round(p.sx) for p in wires)
        self.assertEqual(lengths, [90, 90, 120, 120])
        for p in wires:
            self.assertAlmostEqual(p.y, 26.0)
            self.assertTrue(p.flags & NOCOL)


class WellFormed(unittest.TestCase):
    def test_every_generator_emits_valid_primitives(self):
        rows = [props.lamp_row(0, 0, 1, 0), props.pole_row(0, 0, 1, 0), props.tree_row(0, 0, 5),
                props.tree_row(0, 0, 6, needle=True), props.bench_row(0, 0, 0, 1), props.well_row(0, 0),
                props.tap_row(0, 0), props.bus_sign_row(0, 0, 1, 0), props.shelter_row(0, 0, 0.3, 0, 1),
                props.zebra_row(0, 0, 1, 0, 18, 0.6), props.wire_row([(0, 0), (50, 0)], 26)]
        rows += props.fence_rows([(1, k, [(0, 0), (30, 0)]) for k in ("fence", "wall", "hedge", "kerb", "guard_rail")], [])
        rows += props.gate_rows([(15, 0)], [[(0, 0), (30, 0)]], [])
        for x, z, a, name, prims in rows:
            self.assertTrue(name)
            self.assertGreater(len(prims), 0, name)
            for p in prims:
                self.assertIn(p.mat, houses.MATERIALS, name)
                self.assertIn(p.shape, "BWCS", name)
                self.assertEqual(len(p.color), 3)
                self.assertGreater(min(p.sx, p.sy, p.sz), 0, name)
                self.assertGreaterEqual(p.y - p.sy / 2, -0.01, f"{name}/{p.name} is below ground")

    def test_tree_trunk_is_under_its_crown(self):
        for needle in (False, True):
            _, _, _, _, prims = props.tree_row(0, 0, 3, needle=needle)
            trunk = named(prims, "Trunk")[0]
            crown = named(prims, "Crown")
            self.assertGreater(min(c.y for c in crown), trunk.y)


if __name__ == "__main__":
    unittest.main()
