import unittest
from repair_calculator import match_tariff, enrich
from repair_advisor import recommend


def rate(category, name, amount, **kwargs):
    return dict(
        category=category,
        operation_name=name,
        provider="Test",
        source_url="https://example.org",
        currency="BYN",
        price_kind="from",
        price_min=amount,
        price_max=None,
        unit_note=None,
        **kwargs
    )


class CalculatorTests(unittest.TestCase):
    def test_exact_paint_category(self):
        rows = [
            rate("Покраска автомобиля", "Крышка капота", 460),
            rate("Кузовные работы", "Замена капота", 63),
        ]
        self.assertEqual(
            match_tariff("hood", "paint", rows)["tariffs"][0]["price_min"], 460
        )

    def test_no_lock_substitution(self):
        self.assertEqual(
            match_tariff(
                "hood", "install", [rate("Кузовные работы", "Замена замка капота", 45)]
            )["chosen"],
            -1,
        )

    def test_no_rear_wing_install_substitution(self):
        self.assertEqual(
            match_tariff(
                "quarter-panel",
                "install",
                [rate("Кузовные работы", "Замена крыла", 63)],
            )["chosen"],
            -1,
        )

    def test_bumper_position(self):
        rows = [rate("Ремонт бамперов", "Ремонт переднего бампера", 150)]
        self.assertEqual(match_tariff("front-bumper", "plastic", rows)["chosen"], 0)
        self.assertEqual(match_tariff("back-bumper", "plastic", rows)["chosen"], -1)

    def test_missing_body(self):
        self.assertEqual(match_tariff("hood", "body", [])["chosen"], -1)

    def test_multi_price_not_arbitrary(self):
        rows = [
            rate("Покраска автомобиля", "Крышка капота", 460),
            rate("Покраска автомобиля", "Крышка капота", 500),
        ]
        self.assertEqual(match_tariff("hood", "paint", rows)["chosen"], -1)

    def test_duplicate_rows(self):
        row = rate("Покраска автомобиля", "Крышка капота", 460)
        self.assertEqual(match_tariff("hood", "paint", [row, row])["chosen"], 0)

    def test_currency_unit_and_invalid(self):
        row = rate("Покраска автомобиля", "Крышка капота", 460)
        for changes in (
            {"currency": "USD"},
            {"unit_note": "за узел"},
            {"price_min": "NaN"},
            {"price_kind": "range", "price_max": 100},
        ):
            self.assertEqual(
                match_tariff("hood", "paint", [dict(row, **changes)])["chosen"], -1
            )

    def test_recommend_integration(self):
        result = recommend(
            None,
            [
                {
                    "damages": [
                        {
                            "class_name": "dent",
                            "part_name": "Hood",
                            "damage_ratio": 0.1,
                            "part_coverage": 0.8,
                        }
                    ]
                }
            ],
        )
        self.assertEqual(result[0]["part_code"], "hood")
        ops = enrich(result, [rate("Покраска автомобиля", "Крышка капота", 460)])[0][
            "operations"
        ]
        self.assertEqual([o["chosen"] for o in ops], [-1, 0])

    def test_glass_missing(self):
        self.assertEqual(match_tariff("windshield", "install", [])["chosen"], -1)

    def test_glass_ignores_related_components(self):
        rows = [
            rate("Кузовные работы", "Замена стекла зеркала", 45),
            rate("Автостекла", "Замена лобового стекла", 100),
            dict(rate("Автостекла", "Замена лобового стекла", 110), provider="Other"),
        ]
        res = match_tariff("windshield", "install", rows)
        self.assertEqual(res["chosen"], 0)
        self.assertEqual([x["price_min"] for x in res["tariffs"]], [100, 110])
        self.assertEqual(match_tariff("back-windshield", "install", rows)["chosen"], -1)

    def test_glass_side_windows(self):
        rows = [rate("Автостекла", "Замена бокового стекла", 70)]
        for part in ("front-window", "back-window", "window"):
            self.assertEqual(match_tariff(part, "install", rows)["chosen"], 0)
            self.assertEqual(match_tariff(part, "paint", rows)["chosen"], -1)


class ExpandedCalculatorTests(unittest.TestCase):
    def test_generic_panel_not_other_part(self):
        rows = [
            rate("Кузовные работы", "Рихтовка элемента", 50),
            rate("Кузовные работы", "Рихтовка двери", 150),
        ]
        self.assertIn("Общий тариф", match_tariff("roof", "body", rows)["note"])
        self.assertEqual(
            match_tariff("roof", "body", rows)["tariffs"][0]["operation_name"],
            "Рихтовка элемента",
        )
        self.assertEqual(
            match_tariff("front-door", "body", rows)["tariffs"][0]["operation_name"],
            "Рихтовка двери",
        )

    def test_quarter_paint_not_generic_wing(self):
        rows = [
            rate("Покраска автомобиля", "Крылья", 390),
            rate("Покраска автомобиля", "Покраска заднего крыла", 360),
        ]
        self.assertEqual(
            match_tariff("quarter-panel", "paint", rows)["tariffs"][0]["price_min"], 360
        )

    def test_stale_price_warning(self):
        row = dict(
            rate("Кузовные работы", "Замена двери", 280),
            source_url="https://monoauto.by/services/avtokonstruktiv",
        )
        res = match_tariff("front-door", "install", [row])
        self.assertEqual(res["chosen"], 0)
        self.assertIn("05.10.2023", res["note"])

    def test_indexed_price_warning(self):
        row = dict(
            rate("Кузовные работы", "Рихтовка элемента", 50),
            source_url="https://avtomonstr.by/body-repair",
        )
        self.assertIn(
            "полный прайс не удалось открыть",
            match_tariff("trunk", "body", [row])["note"],
        )

    def test_no_pdr_automatic(self):
        row = rate("PDR", "Удаление вмятины до 3 см", 20)
        self.assertEqual(match_tariff("hood", "pdr", [row])["chosen"], -1)

    def test_no_unrelated_wheel_or_plate(self):
        for part in ("front-wheel", "back-wheel", "license-plate"):
            self.assertEqual(
                match_tariff(
                    part, "body", [rate("Кузовные работы", "Рихтовка элемента", 50)]
                )["chosen"],
                -1,
            )

    def test_minimum_across_providers(self):
        rows = [
            rate("Покраска автомобиля", "Крышка капота", 460),
            dict(rate("Покраска автомобиля", "Крышка капота", 540), provider="Other"),
        ]
        res = match_tariff("hood", "paint", rows)
        self.assertEqual(res["chosen"], 0)
        self.assertEqual(res["tariffs"][0]["price_min"], 460)
