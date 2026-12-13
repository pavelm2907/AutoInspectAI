import unittest
from unittest.mock import patch
from nlp_runtime import decode
from nlp_analyzer import analyze_report, sizes
from repair_advisor import recommend


class HybridTests(unittest.TestCase):
    def test_four_wheels(self):
        text = "Передний левый\nLeft Front Wheel-Curb Rash (9 To 10 Inches)\nПередний правый\nRight Front Wheel-Curb Rash (> 12 Inches)\nЗадний левый\nLeft Rear Wheel-Curb Rash (5 To 6 Inches)\nЗадний правый\nRight Rear Wheel-Curb Rash (3 To 4 Inches)"
        d = analyze_report(text)
        self.assertEqual(
            [(x["part"], x["side"]) for x in d["findings"]],
            [
                ("front-wheel", "left"),
                ("front-wheel", "right"),
                ("back-wheel", "left"),
                ("back-wheel", "right"),
            ],
        )
        self.assertEqual(d["findings"][1]["measurements"][0]["min_cm"], 30.48)
        self.assertIsNone(d["findings"][1]["measurements"][0]["max_cm"])
        self.assertTrue(all(x["requires_confirmation"] for x in recommend(text, [])))

    def test_ru(self):
        r = recommend(
            "На передней левой двери вмятина. Капот без повреждений. Заднее правое крыло ранее покрашено.",
            [],
        )
        self.assertEqual([x["part_code"] for x in r], ["front-door", "quarter-panel"])
        self.assertTrue(r[0]["requires_confirmation"])
        self.assertEqual(r[1]["action"], "")

    def test_decimals(self):
        self.assertEqual(sizes("1,5 см")[0]["min_cm"], 1.5)
        f = analyze_report("На капоте царапина 1,5 см")["findings"]
        self.assertEqual(f[0]["measurements"][0]["min_cm"], 1.5)

    def test_raw2k(self):
        f = analyze_report("n /s rear quarter, o/s front wing, clutch high")["findings"]
        self.assertEqual(
            [(x["part"], x["side"]) for x in f],
            [("quarter-panel", "left"), ("fender", "right"), ("clutch", None)],
        )
        self.assertTrue(all(x["status"] == "uncertain" for x in f))

    def test_neural_context(self):
        text = "Bonnet gouged"
        ent = {
            "text": "gouged",
            "label": "DAMAGE",
            "start": 7,
            "end": 13,
            "confidence": 0.95,
        }
        with patch(
            "nlp_analyzer.infer",
            return_value={"mode": "hybrid", "message": "test", "entities": [ent]},
        ):
            f = analyze_report(text)["findings"][0]
            self.assertEqual(f["kinds"], ("scratch",))
            self.assertEqual(f["status"], "damage")

    def test_neural_history_blocks_billing(self):
        text = "Bonnet dented last year"
        ent = {
            "text": "last year",
            "label": "HISTORY",
            "start": 14,
            "end": 23,
            "confidence": 0.95,
        }
        with patch(
            "nlp_analyzer.infer",
            return_value={"mode": "hybrid", "message": "test", "entities": [ent]},
        ):
            self.assertEqual(recommend(text, [])[0]["action"], "")

    def test_decode(self):
        e = decode(
            "left wheel",
            [(0, 0), (0, 4), (5, 7), (7, 10), (0, 0)],
            ["O", "B-LOCATION", "B-PART", "I-PART", "O"],
            [1, 0.9, 0.8, 1, 1],
        )
        self.assertEqual(
            [(x["text"], x["label"]) for x in e],
            [("left", "LOCATION"), ("wheel", "PART")],
        )
        self.assertEqual(e[1]["confidence"], 0.9)

    def test_absence_does_not_confirm(self):
        d = analyze_report("Rear bumper")
        self.assertEqual(d["findings"][0]["status"], "uncertain")


if __name__ == "__main__":
    unittest.main()
