"""Tests for houses.py: layout of one building as a list of primitives in the building frame."""
import unittest

import houses
from houses import NOCOL, GLASS

RECT = [(0, 0, 30, 18)]                                   # 10 x 6 m house
L_HOUSE = [(0, 0, 30, 18), (9, 15, 12, 12)]               # main body + annex on the +v side
SHED = [(0, 0, 12, 9)]                                    # 4 x 3 m


def inside(u, v, rects, pad=0.0):
    return any(abs(u - cu) <= lu / 2 + pad and abs(v - cv) <= lv / 2 + pad for cu, cv, lu, lv in rects)


def named(prims, *names):
    return [p for p in prims if p.name in names]


def house(rects=RECT, h=9.0, levels=1, kind=0, area=60.0, seed=7, door_dir=(0, 1)):
    return houses.build_house(rects, h, levels, kind, area, seed, door_dir)


def on_outer_boundary(p, rects):
    """A thin facade part: one side of it is inside the footprint, the other outside."""
    if p.sx < p.sz:
        a, b = (p.x - 0.8, p.z), (p.x + 0.8, p.z)
    else:
        a, b = (p.x, p.z - 0.8), (p.x, p.z + 0.8)
    return inside(*a, rects) != inside(*b, rects)


class Walls(unittest.TestCase):
    def test_one_wall_block_per_rect_with_its_size(self):
        walls = named(house(L_HOUSE), "Walls")
        self.assertEqual(len(walls), 2)
        self.assertEqual((walls[0].sx, walls[0].sy, walls[0].sz), (30, 9.0, 18))
        self.assertEqual((walls[0].x, walls[0].y, walls[0].z), (0, 4.5, 0))

    def test_small_annex_is_lower_than_the_main_body(self):
        walls = named(house(L_HOUSE), "Walls")
        self.assertLess(walls[1].sy, walls[0].sy)


class Roof(unittest.TestCase):
    def test_house_gets_a_gable_two_attic_wedges_and_two_slabs(self):
        ps = house()
        self.assertEqual(len(named(ps, "Gable")), 2)
        self.assertEqual(len(named(ps, "Roof")), 2)
        self.assertTrue(all(p.shape == "W" for p in named(ps, "Gable")))

    def test_ridge_runs_along_the_long_side(self):
        g = named(house(), "Gable")
        self.assertEqual({round(p.x, 3) for p in g}, {0})              # both halves centred on u
        self.assertEqual(sorted(round(p.z, 3) for p in g), [-4.5, 4.5])   # split across v
        self.assertEqual({p.sx for p in g}, {30})

    def test_roof_slabs_overhang_the_walls(self):
        for p in named(house(), "Roof"):
            self.assertGreaterEqual(p.sx, 30 + 1.0)

    def test_attic_wedges_start_at_the_wall_top(self):
        for p in named(house(h=9.0), "Gable"):
            self.assertAlmostEqual(p.y - p.sy / 2, 9.0)

    def test_wide_building_gets_a_flat_roof(self):
        ps = house([(0, 0, 90, 60)], h=18.0, levels=2, area=600.0)
        self.assertEqual(named(ps, "Gable"), [])
        roof = named(ps, "Roof")
        self.assertEqual(len(roof), 1)
        self.assertAlmostEqual(roof[0].y - roof[0].sy / 2, 18.0)
        self.assertEqual(roof[0].rx, 0)

    def test_tall_building_gets_a_flat_roof(self):
        self.assertEqual(named(house([(0, 0, 60, 36)], h=45.0, levels=5, area=240.0), "Gable"), [])

    def test_small_annex_has_a_lean_to_below_the_main_ridge(self):
        ps = house(L_HOUSE)
        gables = named(ps, "Gable")
        self.assertEqual(len(gables), 3)                    # 2 for the main body, 1 for the annex
        tops = sorted(p.y + p.sy / 2 for p in gables)
        self.assertLess(tops[0], tops[-1])

    def test_annex_lean_to_rises_towards_the_main_body(self):
        annex = min(named(house(L_HOUSE), "Gable"), key=lambda p: p.sx * p.sz)
        # annex is on the +v side of the main body, so its high side must face -v
        self.assertAlmostEqual(abs(annex.ry), 3.14159265, places=4)


class Windows(unittest.TestCase):
    def test_every_window_sits_on_the_outer_boundary(self):
        for rects in (RECT, L_HOUSE):
            glass = named(house(rects), "Glass")
            self.assertGreater(len(glass), 3)
            for p in glass:
                self.assertTrue(on_outer_boundary(p, rects), f"window at {p.x},{p.z}")

    def test_window_spans_only_exposed_wall(self):
        for p in named(house(L_HOUSE), "Glass"):
            half = max(p.sx, p.sz) / 2
            ends = [(p.x - half, p.z), (p.x + half, p.z)] if p.sx > p.sz else [(p.x, p.z - half), (p.x, p.z + half)]
            for (u, v) in ends:
                q = houses.Prim("probe", "B", u, p.y, v, p.sx, p.sy, p.sz, p.color, p.mat, 0, 0, 0)
                self.assertTrue(on_outer_boundary(q, L_HOUSE))

    def test_wall_without_door_has_one_window_per_four_metres(self):
        glass = named(house(door_dir=(0, 1)), "Glass")
        back = [p for p in glass if abs(p.z + 9) < 0.5]          # the -v long wall, 30 studs = 10 m
        side = [p for p in glass if abs(p.x - 15) < 0.5]         # a short wall, 18 studs = 6 m
        self.assertEqual(len(back), 2)
        self.assertEqual(len(side), 1)

    def test_second_level_doubles_the_windows_on_a_doorless_wall(self):
        glass = named(house(h=18.0, levels=2), "Glass")
        back = [p for p in glass if abs(p.z + 9) < 0.5]
        self.assertEqual(len(back), 4)
        self.assertEqual(len({round(p.y, 2) for p in back}), 2)

    def test_long_wall_of_a_house_has_at_most_five_windows_per_level(self):
        glass = named(house([(0, 0, 150, 30)], area=500.0), "Glass")
        back = [p for p in glass if abs(p.z + 15) < 0.5]
        self.assertEqual(len(back), 5)

    def test_a_window_is_two_parts(self):
        ps = house()
        self.assertEqual(named(ps, "Mullion"), [])

    def test_single_attic_window_faces_the_street(self):
        for d, sign in (((1, 0), 1), ((-1, 0), -1)):
            hits = 0
            for seed in range(12):
                attic = named(house(seed=seed, door_dir=d), "AtticGlass")
                self.assertLessEqual(len(attic), 1)
                for p in attic:
                    hits += 1
                    self.assertGreater(p.x * sign, 14)             # on the gable end towards the street
            self.assertGreater(hits, 0)

    def test_annex_has_no_plinth_of_its_own(self):
        self.assertEqual(len(named(house(L_HOUSE), "Plinth")), 1)

    def test_each_window_has_a_frame_behind_it(self):
        ps = house()
        self.assertEqual(len(named(ps, "Frame")), len(named(ps, "Glass")))

    def test_windows_fit_under_the_eaves(self):
        for p in named(house(h=9.0), "Glass", "Frame"):
            self.assertLess(p.y + p.sy / 2, 9.0)
            self.assertGreater(p.y - p.sy / 2, houses.PLINTH_H)

    def test_decor_does_not_collide(self):
        for p in named(house(L_HOUSE), "Glass", "Frame", "Mullion", "Door", "DoorFrame"):
            self.assertTrue(p.flags & NOCOL, p.name)


class Door(unittest.TestCase):
    def test_door_is_on_the_outermost_wall_facing_the_street(self):
        for d, pick in (((0, 1), lambda p: p.z), ((0, -1), lambda p: -p.z), ((1, 0), lambda p: p.x), ((-1, 0), lambda p: -p.x)):
            doors = named(house(L_HOUSE, door_dir=d), "Door")
            self.assertEqual(len(doors), 1)
            far = max(pick(houses.Prim("c", "B", cu + su * lu / 2, 0, cv + sv * lv / 2, 0, 0, 0, None, None, 0, 0, 0))
                      for cu, cv, lu, lv in L_HOUSE for su in (-1, 1) for sv in (-1, 1))
            self.assertAlmostEqual(pick(doors[0]), far, delta=0.3)
            self.assertTrue(on_outer_boundary(doors[0], L_HOUSE))

    def test_no_window_overlaps_the_door(self):
        for seed in range(20):
            ps = house(seed=seed, door_dir=(0, 1))
            door = named(ps, "Door")[0]
            for p in named(ps, "Glass"):
                if abs(p.z - door.z) < 0.5 and p.y - p.sy / 2 < door.y + door.sy / 2:
                    self.assertGreater(abs(p.x - door.x), (p.sx + door.sx) / 2 + 0.5)

    def test_door_stands_on_the_plinth(self):
        door = named(house(), "Door")[0]
        self.assertAlmostEqual(door.y - door.sy / 2, houses.PLINTH_H)


class Kinds(unittest.TestCase):
    def test_greenhouse_is_glass_without_windows_or_door(self):
        ps = house([(0, 0, 18, 9)], h=7.5, kind=1, area=18.0)
        self.assertEqual(named(ps, "Glass", "Door", "Chimney", "Plinth"), [])
        self.assertTrue(all(p.flags & GLASS for p in named(ps, "Walls", "Gable")))

    def test_shed_is_cheap(self):
        ps = house(SHED, h=7.65, area=12.0)
        self.assertLessEqual(len(ps), 8)
        self.assertEqual(named(ps, "Chimney", "Porch"), [])
        self.assertLessEqual(len(named(ps, "Glass")), 1)

    def test_dwelling_has_plinth_porch_and_usually_a_chimney(self):
        with_chimney = 0
        for seed in range(40):
            ps = house(seed=seed)
            self.assertEqual(len(named(ps, "Plinth")), 1)
            self.assertEqual(len(named(ps, "Porch")), 1)
            with_chimney += len(named(ps, "Chimney"))
        self.assertGreater(with_chimney, 20)
        self.assertLess(with_chimney, 40)

    def test_chimney_rises_above_the_ridge(self):
        for seed in range(40):
            ps = house(seed=seed)
            ridge = max(p.y + p.sy / 2 for p in named(ps, "Gable"))
            for c in named(ps, "Chimney"):
                self.assertGreater(c.y + c.sy / 2, ridge + 1)
                self.assertTrue(inside(c.x, c.z, RECT))

    def test_utility_building_has_flat_roof_and_no_chimney(self):
        ps = house([(0, 0, 60, 30)], h=11.7, kind=2, area=200.0)
        self.assertEqual(named(ps, "Gable", "Chimney", "Porch"), [])
        self.assertEqual(len(named(ps, "Roof")), 1)

    def test_wide_church_still_has_a_pitched_roof(self):
        ps = house([(0, 0, 66, 60)], h=18.0, levels=2, kind=3, area=440.0)
        self.assertEqual(len(named(ps, "Gable")), 2)

    def test_church_dome_scales_with_the_building(self):
        small = named(house([(0, 0, 30, 18)], h=18.0, levels=2, kind=3, area=60.0), "Dome")[0]
        big = named(house([(0, 0, 66, 60)], h=18.0, levels=2, kind=3, area=440.0), "Dome")[0]
        self.assertGreater(big.sx, small.sx * 1.5)
        self.assertGreaterEqual(big.sx, 0.3 * 60)

    def test_church_dome_sits_above_the_ridge(self):
        ps = house([(0, 0, 66, 60)], h=18.0, levels=2, kind=3, area=440.0)
        ridge = max(p.y + p.sy / 2 for p in named(ps, "Gable"))
        dome = named(ps, "Dome")[0]
        self.assertGreater(dome.y - dome.sy / 2, ridge - 1)
        drum = named(ps, "Drum")[0]
        self.assertLess(drum.y - drum.sy / 2, ridge)              # drum is sunk into the roof, no gap

    def test_church_windows_are_tall(self):
        glass = named(house([(0, 0, 66, 60)], h=18.0, levels=2, kind=3, area=440.0), "Glass")
        self.assertGreater(len(glass), 4)
        self.assertTrue(all(p.sy >= 7 for p in glass))
        self.assertEqual(len({round(p.y, 2) for p in glass}), 1)   # one row of tall windows, not two floors

    def test_church_has_a_dome(self):
        ps = house([(0, 0, 45, 24)], h=18.0, levels=2, kind=3, area=120.0)
        self.assertEqual(len(named(ps, "Dome")), 1)
        self.assertEqual(named(ps, "Dome")[0].shape, "S")


class Style(unittest.TestCase):
    def test_same_seed_gives_the_same_house(self):
        self.assertEqual(house(seed=123), house(seed=123))

    def test_seeds_give_variety_of_wall_and_roof_colours(self):
        walls = {named(house(seed=s), "Walls")[0].color for s in range(60)}
        roofs = {named(house(seed=s), "Roof")[0].color for s in range(60)}
        self.assertGreaterEqual(len(walls), 8)
        self.assertGreaterEqual(len(roofs), 5)

    def test_colours_and_materials_are_well_formed(self):
        for kind, rects, area in ((0, RECT, 60.0), (0, SHED, 12.0), (1, SHED, 12.0), (2, RECT, 60.0), (3, RECT, 60.0)):
            for p in house(rects, kind=kind, area=area):
                self.assertEqual(len(p.color), 3)
                self.assertTrue(all(0 <= c <= 255 for c in p.color))
                self.assertIn(p.mat, houses.MATERIALS)
                self.assertIn(p.shape, "BWCS")

    def test_parts_stay_near_the_footprint(self):
        for rects in (RECT, L_HOUSE, SHED):
            for seed in range(10):
                ps = house(rects, seed=seed)
                top = max(p.y + p.sy / 2 for p in named(ps, "Walls", "Gable"))
                for p in ps:
                    self.assertTrue(inside(p.x, p.z, rects, pad=5.0), f"{p.name} at {p.x},{p.z}")
                    self.assertGreaterEqual(p.y - p.sy / 2, -0.01, p.name)
                    self.assertLess(p.y, top + 5, p.name)

    def test_top_reports_the_highest_point(self):
        ps = house()
        self.assertAlmostEqual(houses.top(ps), max(p.y + p.sy / 2 for p in ps if p.rx == 0))


if __name__ == "__main__":
    unittest.main()
