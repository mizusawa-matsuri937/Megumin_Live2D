"""Regression probes only. All mutations are temporary in-memory copies of E02-F01 samples."""
import unittest
import numpy as np

from audit import HERE, audit_side, bilateral, load, local, topology, triangle_validation, unit
from web_relax import setup, constrain, brief
from web_check import intersections


class PatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = {s: load("work/", s) for s in "LR"}
        cls.fit = {s: load("work/fine", s) for s in "LR"}
        cls.g = cls.base["L"]

    def setUp(self):
        self.cur = dict(self.fit["L"])
        for field in ("q", "f", "ids", "parent", "faces"):
            self.cur[field] = self.g[field].copy()
        f = self.cur["f"]
        v = self.cur["v"].astype("f8")
        p = v[f]
        normal_sum = np.zeros_like(v)
        norm = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        np.add.at(normal_sum, f, norm[:, None, :])
        self.cur["vn"] = unit(normal_sum)
        for key in ("Basis", "half", "rod"):
            self.cur[key] = self.cur["v"].copy()

    def test_simulated_readback_interface(self):
        result = audit_side("L", self.g, self.cur, self.fit["L"], True)
        self.assertEqual(result["topology"]["fixed_vertices_at_top"], 1824)
        self.assertEqual(result["toes"]["plate_islands"], 5)
        self.assertEqual(result["verified_local_key_coordinates"]["rod"], 22385)

    def test_reversed_triangle(self):
        self.cur["f"][0] = self.cur["f"][0, ::-1]
        with self.assertRaisesRegex(ValueError, "Reversed"):
            triangle_validation(self.g, self.cur)

    def test_reverse_normals(self):
        self.cur["vn"] *= -1
        with self.assertRaisesRegex(ValueError, "normal conflict"):
            triangle_validation(self.g, self.cur)

    def test_alternative_diagonal(self):
        a, b, c, d = self.g["q"][0]
        self.cur["f"][:2] = [[b, c, d], [b, d, a]]
        self.assertEqual(triangle_validation(self.g, self.cur)["changed_diagonals"], 1)

    def test_replaced_quad(self):
        self.cur["q"][47] = self.cur["q"][40]
        v = local(self.g["v"], "L")
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            topology(self.cur["q"], len(v), v, v)

    def test_cut_offset(self):
        old, new = local(self.g["v"], "L"), local(self.cur["v"], "L")
        new[old[:, 2].argmax(), 0] += .00002
        with self.assertRaisesRegex(ValueError, "Cut-off"):
            topology(self.g["q"], len(old), old, new)

    def test_asymmetric_edit(self):
        self.cur["v"] = self.cur["v"].copy()
        self.cur["v"][12, 0] += .000002
        with self.assertRaisesRegex(ValueError, "Asymmetric"):
            bilateral(self.base, dict(self.fit, L=self.cur))

    def test_desynchronized_key(self):
        self.cur["half"][1200, 0] += .00001
        with self.assertRaisesRegex(ValueError, "half"):
            audit_side("L", self.g, self.cur, self.fit["L"], True)

    def test_missing_shape_key(self):
        del self.cur["rod"]
        with self.assertRaisesRegex(ValueError, "Missing reopened shape keys"):
            audit_side("L", self.g, self.cur, self.fit["L"], True)

    def test_changed_nail(self):
        self.cur["nail"] = np.zeros_like(self.cur["nail"])
        with self.assertRaisesRegex(ValueError, "nail"):
            audit_side("L", self.g, self.cur, self.fit["L"], True)


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = load("work/", "L")
        cls.cur = load("work/fine", "L")
        cls.o, cls.v, cls.free, cls.e, cls.adj, cls.common, cls.rows = setup(cls.g, cls.cur, "L")
        cls.lateral = np.load(HERE.parent / "06-contact/lateral.npz")["L"]
        cls.free &= (cls.lateral == 0).all(1)

    def test_analytic_gradient(self):
        q = self.g["q"]
        springs = np.vstack((self.e, q[:, [0, 2]], q[:, [1, 3]]))
        _, fn, bounds = constrain(self.v*1000, self.free, springs, q, self.adj, fidelity=.1,
                                  weight=7., hinge=24., weight_warp=9., fidelity_edge=5.5)
        rng = np.random.default_rng(748)
        x = rng.normal(size=len(bounds))*.01
        direction = rng.normal(size=len(x))
        direction /= np.linalg.norm(direction)
        fd = (fn(x+direction*1.e-6)[0] - fn(x-direction*1.e-6)[0]) / 2.e-6
        self.assertAlmostEqual(float(fd), float(fn(x)[1] @ direction), delta=2.e-6)

    def test_locked_web_preserves_support(self):
        d = np.load(HERE / "web_locked.npz")["L"]
        self.assertFalse(d[~self.free].any())
        old = brief(self.g, self.o, self.v, self.adj, self.common, self.rows)
        new = brief(self.g, self.o, self.v+d, self.adj, self.common, self.rows)
        for k in ("global_hinge", "global_warp", "web_hinge_p99", "web_warp"):
            self.assertLess(new[k], old[k])

    def test_intersection_on_nonshared_faces(self):
        f = np.arange(6).reshape(2,3)
        p = np.array([[0,0,0],[1,0,0],[0,1,0],[.2,.2,-1],[.2,.2,1],[.3,.3,1]], float)
        changed = np.ones(6, bool)
        with self.assertRaisesRegex(ValueError, "Possible self contact"):
            intersections(p,f,changed)
        p[3:] = [[.1,.1,0],[.3,.1,0],[.1,.3,0]]
        with self.assertRaisesRegex(ValueError, "Possible self contact"):
            intersections(p,f,changed)
        p[3:] += [.5,.5,0]
        self.assertEqual(intersections(p,f,changed)["possible_contacts"],0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
