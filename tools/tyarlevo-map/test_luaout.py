"""Tests for luaout.py: rows of primitives -> Luau source for lua_lib's prims()."""
import unittest

import luaout
from houses import Prim, MATERIALS

RED, BLUE = (200, 10, 10), (10, 10, 200)


def row(n=2, x=100.0, z=-50.0, a=0.5):
    prims = [Prim("Walls", "B", 0, 4.5, 0, 30, 9, 18, RED, "Brick", 0, 0.0, 0.0)]
    prims += [Prim("Glass", "B", 1.25, 5.6, 9.1, 3.3, 4, 0.2, BLUE, "Glass", 3, 0.0, 0.0) for _ in range(n - 1)]
    return (x, z, a, "House", prims)


class PrimChunks(unittest.TestCase):
    def test_one_chunk_calls_prims_with_folder_and_clear(self):
        chunks = luaout.prim_chunks("Buildings", [row()])
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0].startswith('return prims("Buildings",true,'))

    def test_palette_lists_each_colour_once(self):
        body = luaout.prim_chunks("Buildings", [row(5), row(5)])[0]
        self.assertEqual(body.count("{200,10,10}"), 1)
        self.assertEqual(body.count("{10,10,200}"), 1)

    def test_primitive_is_shape_pos_size_colour_material_flags_name(self):
        body = luaout.prim_chunks("Buildings", [row(2)])[0]
        brick, glass = MATERIALS.index("Brick"), MATERIALS.index("Glass")
        self.assertIn("{0,0,4.5,0,30,9,18,0,%d,0,0}" % brick, body)          # walls: palette 0, name 0
        self.assertIn("{0,1.25,5.6,9.1,3.3,4,0.2,1,%d,3,1}" % glass, body)   # glass: palette 1, name 1
        self.assertIn('{"Walls","Glass"}', body)

    def test_rotation_is_appended_only_when_needed(self):
        p = Prim("Roof", "B", 0, 10, 0, 30, 0.5, 12, RED, "Metal", 0, 3.14159265, -0.5236)
        w = Prim("Gable", "W", 0, 10, 0, 30, 4, 9, RED, "Brick", 0, 1.5708, 0.0)
        body = luaout.prim_chunks("B", [(0, 0, 0, "House", [p, w])])[0]
        metal, brick = MATERIALS.index("Metal"), MATERIALS.index("Brick")
        self.assertIn("{0,0,10,0,30,0.5,12,0,%d,0,0,3.1416,-0.5236}" % metal, body)
        self.assertIn("{1,0,10,0,30,4,9,0,%d,0,1,1.5708}" % brick, body)

    def test_row_carries_frame_and_model_name(self):
        body = luaout.prim_chunks("Buildings", [row(1, x=1234.56, z=-78.9, a=0.123456)])[0]
        self.assertIn('{1234.56,-78.9,0.1235,"House",{', body)

    def test_rows_are_split_by_primitive_budget_and_only_the_first_clears(self):
        chunks = luaout.prim_chunks("Buildings", [row(40) for _ in range(10)], max_prims=100)
        self.assertEqual(len(chunks), 5)                                     # 2 rows of 40 fit under 100
        self.assertTrue(chunks[0].startswith('return prims("Buildings",true,'))
        self.assertTrue(all(c.startswith('return prims("Buildings",false,') for c in chunks[1:]))

    def test_no_rows_still_clears_the_folder(self):
        chunks = luaout.prim_chunks("Fences", [])
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0].startswith('return prims("Fences",true,'))

    def test_numbers_have_no_float_noise(self):
        p = Prim("Walls", "B", 0.1 + 0.2, 1 / 3, -0.0, 2.0, 1e-9 + 3, 5, RED, "Brick", 0, 0.0, 0.0)
        body = luaout.prim_chunks("B", [(0.30000000000000004, 0, 0, "House", [p])])[0]
        self.assertIn("{0,0.3,0.33,0,2,3,5,", body)
        self.assertNotIn("0000", body)
        self.assertNotIn("-0,", body)


if __name__ == "__main__":
    unittest.main()
