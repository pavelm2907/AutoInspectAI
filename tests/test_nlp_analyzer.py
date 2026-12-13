import unittest
from nlp_analyzer import analyze
from repair_advisor import recommend
from repair_calculator import RULES, enrich


class NLPTests(unittest.TestCase):
    def test_multi_clause(self):
        rows = recommend(
            "Bonnet dented and front bumper cracked; N/S headlamp broken. Engine starts.",
            [],
        )
        self.assertEqual(
            [x["part_code"] for x in rows], ["hood", "front-bumper", "headlight"]
        )
        self.assertEqual([o["code"] for o in rows[0]["operations"]], ["body", "paint"])
        self.assertEqual(
            [o["code"] for o in rows[1]["operations"]], ["plastic", "paint"]
        )
        self.assertEqual(rows[2]["action"], "replace")
        self.assertIn("слева", rows[2]["name"])

    def test_side_rear(self):
        f = analyze("N/S/R wing dented")[0]
        self.assertEqual((f.part, f.side), ("quarter-panel", "left"))

    def test_door_glass(self):
        f = analyze("O/S front door glass smashed")[0]
        self.assertEqual(
            (f.part, f.side, f.kinds), ("front-window", "right", ("glass shatter",))
        )

    def test_explicit_replacement(self):
        r = recommend("Front bumper requires replacement", [])[0]
        self.assertEqual(
            (r["action"], [x["code"] for x in r["operations"]]),
            ("replace", ["install", "paint"]),
        )

    def test_negated_and_uncertain(self):
        self.assertEqual(
            recommend("No damage to bonnet. Airbags not deployed. Engine starts.", []),
            [],
        )
        self.assertEqual(recommend("Possible gearbox damage", [])[0]["action"], "")

    def test_mechanical(self):
        rows = recommend(
            "Engine does not start; radiator leaking coolant; airbags deployed", []
        )
        self.assertEqual(
            [x["part_code"] for x in rows], ["engine", "radiator", "airbag"]
        )
        self.assertTrue(
            all(x["unresolved_repair"] and x["requires_confirmation"] for x in rows)
        )
        self.assertEqual([o["code"] for o in rows[0]["operations"]], ["diagnostic"])
        self.assertEqual(rows[2]["operations"], [])

    def test_cooling_dedup(self):
        rows = recommend("Radiator leaking; cooling system damaged", [])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["part_code"], "cooling-system")

    def test_photo_fusion(self):
        photos = [
            {
                "damages": [
                    {
                        "part_name": "Headlight",
                        "class_name": "lamp broken",
                        "part_coverage": 0.9,
                    }
                ]
            }
        ]
        rows = recommend("N/S headlight broken", photos)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["sources"], ["NLP", "YOLO"])
        self.assertEqual(rows[0]["action"], "replace")
        self.assertTrue(rows[0]["requires_confirmation"])

    def test_negative_conflict(self):
        rows = recommend(
            "No dent on bonnet",
            [
                {
                    "damages": [
                        {
                            "part_name": "Hood",
                            "class_name": "dent",
                            "part_coverage": 0.9,
                        }
                    ]
                }
            ],
        )
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["requires_confirmation"])

    def test_subcomponent(self):
        self.assertEqual(
            recommend("Bonnet lock needs replacement", [])[0]["action"], ""
        )

    def test_tariff_integration(self):
        rows = recommend("Engine does not start", [])
        cat, name = RULES[("engine", "diagnostic")]
        enrich(
            rows,
            [
                dict(
                    category=cat,
                    operation_name=name,
                    provider="test",
                    currency="BYN",
                    price_min=50,
                    price_max=130,
                    price_kind="range",
                )
            ],
        )
        self.assertEqual(rows[0]["operations"][0]["chosen"], 0)
        self.assertTrue(rows[0]["unresolved_repair"])

    def test_tire(self):
        self.assertEqual(recommend("Flat tyre", []), [])


if __name__ == "__main__":
    unittest.main()
