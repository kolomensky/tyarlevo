"""Tests for geom.py. Run: python3 -m unittest discover -s tools/tyarlevo-map -p 'test_*.py'"""
import math
import unittest

import geom


def rot(pts, deg, ox=0.0, oz=0.0):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(ox + x * c - z * s, oz + x * s + z * c) for x, z in pts]


def rect_area(rects):
    return sum(lu * lv for _, _, lu, lv in rects)


def world_corners(frame, rect):
    x0, z0, a = frame
    cu, cv, lu, lv = rect
    return [geom.to_world(x0, z0, a, cu + su * lu / 2, cv + sv * lv / 2)
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


L_SHAPE = [(0, 0), (30, 0), (30, 12), (12, 12), (12, 24), (0, 24)]          # area 504
T_SHAPE = [(0, 0), (30, 0), (30, 10), (20, 10), (20, 30), (10, 30), (10, 10), (0, 10)]   # area 500


class RectDecompose(unittest.TestCase):
    def test_axis_aligned_rectangle_is_one_rect_of_same_size(self):
        x0, z0, a, rects = geom.rect_decompose([(0, 0), (30, 0), (30, 18), (0, 18)])
        self.assertEqual(len(rects), 1)
        cu, cv, lu, lv = rects[0]
        self.assertAlmostEqual(lu, 30, places=3)
        self.assertAlmostEqual(lv, 18, places=3)
        self.assertAlmostEqual(x0 + 0, 15, places=3)
        self.assertAlmostEqual(z0 + 0, 9, places=3)

    def test_long_axis_is_u(self):
        _, _, _, rects = geom.rect_decompose([(0, 0), (10, 0), (10, 40), (0, 40)])
        self.assertAlmostEqual(rects[0][2], 40, places=3)
        self.assertAlmostEqual(rects[0][3], 10, places=3)

    def test_rotated_rectangle_maps_back_to_its_corners(self):
        src = rot([(0, 0), (30, 0), (30, 18), (0, 18)], 33, 500, -200)
        x0, z0, a, rects = geom.rect_decompose(src)
        self.assertEqual(len(rects), 1)
        got = world_corners((x0, z0, a), rects[0])
        for p in src:
            self.assertLess(min(math.dist(p, q) for q in got), 0.01, f"corner {p} not reproduced")

    def test_l_shape_is_two_rects_with_the_polygon_area(self):
        _, _, _, rects = geom.rect_decompose(L_SHAPE)
        self.assertEqual(len(rects), 2)
        self.assertAlmostEqual(rect_area(rects), 504, places=2)

    def test_l_shape_rects_lie_inside_the_polygon(self):
        src = rot(L_SHAPE, -20, 100, 100)
        x0, z0, a, rects = geom.rect_decompose(src)
        for r in rects:
            cx, cz = geom.to_world(x0, z0, a, r[0], r[1])
            self.assertTrue(geom.point_in_ring(cx, cz, src))
            for qx, qz in world_corners((x0, z0, a), (r[0], r[1], r[2] - 0.2, r[3] - 0.2)):
                self.assertTrue(geom.point_in_ring(qx, qz, src))

    def test_t_shape_uses_the_sweep_with_fewer_rects(self):
        _, _, _, rects = geom.rect_decompose(T_SHAPE)
        self.assertEqual(len(rects), 2)
        self.assertAlmostEqual(rect_area(rects), 500, places=2)

    def test_main_body_is_the_largest_inscribed_rectangle(self):
        # 40x20 body, a 44x6 strip on top of it (4 wider on the right), and two small wings
        stepped = [(0, 0), (24, 0), (24, -8), (36, -8), (36, 0), (40, 0), (40, 20), (44, 20), (44, 26),
                   (16, 26), (16, 34), (4, 34), (4, 26), (0, 26)]
        _, _, _, rects = geom.rect_decompose(stepped)
        self.assertEqual(len(rects), 4)
        self.assertAlmostEqual(max(r[2] * r[3] for r in rects), 40 * 26, places=2)
        self.assertAlmostEqual(rect_area(rects), geom.poly_area(stepped), places=2)

    def test_rects_are_sorted_largest_first(self):
        _, _, _, rects = geom.rect_decompose(L_SHAPE)
        areas = [r[2] * r[3] for r in rects]
        self.assertEqual(areas, sorted(areas, reverse=True))

    def test_noisy_right_angles_are_snapped(self):
        noisy = [(0, 0.4), (30.3, 0), (29.8, 12.2), (12.3, 11.7), (11.8, 24.2), (0.2, 23.8)]
        res = geom.rect_decompose(rot(noisy, 57))
        self.assertIsNotNone(res)
        self.assertEqual(len(res[3]), 2)
        self.assertLess(abs(rect_area(res[3]) - 504) / 504, 0.05)

    def test_collinear_and_duplicate_points_are_ignored(self):
        pts = [(0, 0), (15, 0.05), (30, 0), (30, 0), (30, 18), (0, 18), (0, 9)]
        _, _, _, rects = geom.rect_decompose(pts)
        self.assertEqual(len(rects), 1)
        self.assertAlmostEqual(rect_area(rects), 540, delta=3)

    def test_closed_ring_with_repeated_first_point_is_accepted(self):
        _, _, _, rects = geom.rect_decompose([(0, 0), (30, 0), (30, 18), (0, 18), (0, 0)])
        self.assertEqual(len(rects), 1)

    def test_polygon_with_a_diagonal_edge_is_rejected(self):
        self.assertIsNone(geom.rect_decompose([(0, 0), (30, 0), (30, 10), (15, 25), (0, 10)]))

    def test_triangle_is_rejected(self):
        self.assertIsNone(geom.rect_decompose([(0, 0), (30, 0), (0, 30)]))

    def test_tiny_jog_does_not_create_a_sliver_rect(self):
        jog = [(0, 0), (30, 0), (30, 18), (20, 18), (20, 18.6), (0, 18.6)]
        _, _, _, rects = geom.rect_decompose(jog)
        self.assertEqual(len(rects), 1)
        self.assertGreater(min(rects[0][2], rects[0][3]), 17.9)


class Footprint(unittest.TestCase):
    def test_irregular_polygon_falls_back_to_its_bounding_rect(self):
        x0, z0, a, rects = geom.footprint([(0, 0), (30, 0), (30, 10), (15, 25), (0, 10)])
        self.assertEqual(len(rects), 1)
        self.assertEqual(rects[0][:2], (0, 0))

    def test_too_many_pieces_fall_back_to_bounding_rect(self):
        comb = [(0, 0)]
        for i in range(8):                       # comb with 8 teeth -> 9+ rects
            comb += [(i * 10 + 6, 0), (i * 10 + 6, 20), (i * 10 + 10, 20), (i * 10 + 10, 0)]
        comb += [(80, 0), (80, -10), (0, -10)]
        _, _, _, rects = geom.footprint(comb, max_rects=6)
        self.assertEqual(len(rects), 1)


class Walk(unittest.TestCase):
    def test_points_are_placed_every_step_from_first(self):
        got = geom.walk([(0, 0), (100, 0)], step=30, first=10)
        self.assertEqual([round(p[0], 6) for p in got], [10, 40, 70, 100])
        self.assertTrue(all(abs(p[1]) < 1e-9 for p in got))

    def test_direction_is_the_unit_vector_of_the_segment(self):
        got = geom.walk([(0, 0), (0, 50), (50, 50)], step=40, first=20)
        self.assertEqual(len(got), 3)                 # at 20, 60, 100
        self.assertAlmostEqual(got[0][2], 0); self.assertAlmostEqual(got[0][3], 1)
        self.assertAlmostEqual(got[1][0], 10); self.assertAlmostEqual(got[1][1], 50)
        self.assertAlmostEqual(got[1][2], 1); self.assertAlmostEqual(got[1][3], 0)

    def test_short_line_gives_nothing(self):
        self.assertEqual(geom.walk([(0, 0), (5, 0)], step=30, first=10), [])


class CutGaps(unittest.TestCase):
    def test_no_gaps_keeps_the_whole_segment(self):
        self.assertEqual(geom.cut_gaps(40, [], 5), [(0, 40)])

    def test_gap_in_the_middle_splits_in_two(self):
        self.assertEqual(geom.cut_gaps(40, [20], 5), [(0, 15), (25, 40)])

    def test_gap_at_the_end_is_clipped(self):
        self.assertEqual(geom.cut_gaps(40, [38], 5), [(0, 33)])

    def test_overlapping_gaps_merge(self):
        self.assertEqual(geom.cut_gaps(40, [18, 22], 5), [(0, 13), (27, 40)])

    def test_leftover_shorter_than_min_len_is_dropped(self):
        self.assertEqual(geom.cut_gaps(40, [5.5], 5, min_len=1), [(10.5, 40)])


class NearestOnLines(unittest.TestCase):
    def test_returns_closest_point_and_segment_direction(self):
        lines = [[(0, 50), (100, 50)], [(200, 0), (200, 100)]]
        d, px, pz, dx, dz = geom.nearest_on_lines(30, 20, lines)
        self.assertAlmostEqual(d, 30)
        self.assertAlmostEqual(px, 30); self.assertAlmostEqual(pz, 50)
        self.assertAlmostEqual(abs(dx), 1); self.assertAlmostEqual(dz, 0)

    def test_no_lines_gives_none(self):
        self.assertIsNone(geom.nearest_on_lines(0, 0, []))


if __name__ == "__main__":
    unittest.main()
