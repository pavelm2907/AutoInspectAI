import unittest
from repair_advisor import recommend, PARTS


def photo(*ds):
    return {
        "damages": [
            dict(
                class_name=k,
                part_name=p,
                damage_ratio=r,
                part_coverage=c,
                part_instance=i,
            )
            for k, p, r, c, i in ds
        ]
    }


def d(k, p, r=0.12, c=0.9, i=0):
    return (k, p, r, c, i)


class AdvisorTests(unittest.TestCase):
    def test_all_model_classes(self):
        classes = [
            "Back-bumper",
            "Back-door",
            "Back-wheel",
            "Back-window",
            "Back-windshield",
            "Fender",
            "Front-bumper",
            "Front-door",
            "Front-wheel",
            "Front-window",
            "Grille",
            "Headlight",
            "Hood",
            "License-plate",
            "Mirror",
            "Quarter-panel",
            "Rocker-panel",
            "Roof",
            "Tail-light",
            "Trunk",
            "Windshield",
        ]
        for part in classes:
            with self.subTest(part=part):
                row = recommend(None, [photo(d("scratch", part))])[0]
                self.assertNotEqual(row["name"], "Деталь не определена")

    def test_dent_scratch_dedup(self):
        rows = recommend(
            "Bonnet dented",
            [
                photo(d("dent", "Hood"), d("scratch", "Hood", 0.03)),
                photo(d("dent", "Hood", 0.18)),
            ],
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["damage_ratio"], 0.18)
        self.assertEqual([o["code"] for o in rows[0]["operations"]], ["body", "paint"])

    def test_glass_replace(self):
        row = recommend(None, [photo(d("glass shatter", "Windshield"))])[0]
        self.assertEqual(row["action"], "replace")
        self.assertEqual([o["code"] for o in row["operations"]], ["install"])

    def test_paired_review(self):
        row = recommend(None, [photo(d("lamp broken", "Headlight"))])[0]
        self.assertEqual(row["action"], "replace")
        self.assertTrue(row["requires_confirmation"])

    def test_one_side_not_double_counted(self):
        rows = recommend("N/S/F wing dented", [photo(d("dent", "Fender"))])
        self.assertEqual(len(rows), 1)
        self.assertIn("слева", rows[0]["name"])
        self.assertTrue(rows[0]["requires_confirmation"])

    def test_two_sides_preserved(self):
        rows = recommend(
            "N/S/F wing dented, O/S/F wing dented", [photo(d("dent", "Fender"))]
        )
        self.assertEqual(len(rows), 3)
        self.assertEqual(sum("сторона не определена" in x["name"] for x in rows), 1)
        self.assertEqual(rows[-1]["action"], "")

    def test_two_instances_same_photo(self):
        row = recommend(
            None,
            [
                photo(
                    d("lamp broken", "Headlight", i=0),
                    d("lamp broken", "Headlight", i=1),
                )
            ],
        )[0]
        self.assertEqual(row["action"], "")
        self.assertTrue(row["requires_confirmation"])

    def test_tire_excluded(self):
        self.assertEqual(
            recommend("Flat tyre", [photo(d("tire flat", "Front-wheel"))]), []
        )

    def test_weak_overlap(self):
        row = recommend(None, [photo(d("dent", "Hood", c=0.15))])[0]
        self.assertEqual(row["action"], "")
        self.assertIsNone(row["damage_ratio"])

    def test_area_missing(self):
        row = recommend(None, [photo(d("dent", "Hood", r=None))])[0]
        self.assertIsNone(row["scale"])

    def test_large_dent_review(self):
        row = recommend(None, [photo(d("dent", "Hood", 0.45))])[0]
        self.assertEqual(row["action"], "")

    def test_small_scratch_no_false_depth(self):
        row = recommend(None, [photo(d("scratch", "Hood", 0.01))])[0]
        self.assertEqual([o["code"] for o in row["operations"]], ["paint"])
        self.assertIn("глубина", row["reason"])

    def test_cracked_bumper(self):
        row = recommend(None, [photo(d("crack", "Front-bumper", 0.05))])[0]
        self.assertEqual([o["code"] for o in row["operations"]], ["plastic", "paint"])

    def test_text_only_no_type(self):
        row = recommend("Front bumper damaged", [])[0]
        self.assertEqual(row["action"], "")

    def test_negated_text(self):
        self.assertEqual(recommend("No dent on bonnet", []), [])

    def test_inconsistent_class(self):
        row = recommend(None, [photo(d("glass shatter", "Hood"))])[0]
        self.assertEqual(row["action"], "")


if __name__ == "__main__":
    unittest.main()
