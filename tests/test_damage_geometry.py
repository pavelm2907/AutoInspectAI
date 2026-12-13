"""Exercise the actual predict_damage function with synthetic model outputs."""

import ast
from pathlib import Path
from types import SimpleNamespace as NS
from threading import Lock
import unittest
import numpy as np


class Tensor:
    def __init__(self, x):
        self.x = x

    def cpu(self):
        return self

    def numpy(self):
        return np.asarray(self.x)

    def item(self):
        return self.x

    def __iter__(self):
        return iter(Tensor(x) for x in self.x)


class FakeModel:
    def __init__(self, result):
        self.result = result

    def predict(self, image, **kwargs):
        self.options = kwargs
        return [self.result]


class GeometryTests(unittest.TestCase):
    def test_overlap_and_part_area_are_different(self):
        mask = np.zeros((4, 4), bool)
        mask[0, :] = True
        part = np.zeros((4, 4), bool)
        part[:3, :3] = True
        box = NS(cls=Tensor(0), conf=Tensor(0.9))
        damage = FakeModel(
            NS(
                boxes=[box],
                masks=NS(data=Tensor([mask]), xy=[np.array([[0, 0], [3, 0], [3, 1]])]),
                names={0: "dent"},
            )
        )
        parts = FakeModel(
            NS(
                boxes=NS(cls=[Tensor(0)]),
                masks=NS(data=Tensor([part])),
                names={0: "Hood"},
            )
        )
        tree = ast.parse(
            (Path(__file__).resolve().parents[1] / "backend" / "api.py").read_text()
        )
        func = next(
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "predict_damage"
        )
        ns = {
            "damage_model": damage,
            "parts_model": parts,
            "model_lock": Lock(),
            "Image": NS(Image=object),
        }
        exec(compile(ast.Module(body=[func], type_ignores=[]), "api.py", "exec"), ns)
        out = ns["predict_damage"](None)[0]
        self.assertAlmostEqual(out["part_coverage"], 0.75)
        self.assertAlmostEqual(out["damage_ratio"], 1 / 3, places=5)
        self.assertEqual(out["part_instance"], 0)
        self.assertEqual(damage.options["classes"], [0, 1, 2, 3, 4])
