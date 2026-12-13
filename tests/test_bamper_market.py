import unittest
from bamper_market import (
    offers_from_html,
    search_parts,
    part_spec,
    vehicle,
    CatalogHTTPError,
)


def card(
    i, price, year=2014, note="Хорошее состояние", part="Капот", model="Skoda Yeti"
):
    return f'<article><a href="/zapchast_kapot/208591-{i}/"><h5>{part} к {model}, {year} г.</h5></a><p>{note}</p><p>Артикул: {i}</p><p>Номер запчасти: 5L0823031</p><p>Минск 100%</p><h2>{price} р.</h2><p>~200 $</p></article>'


def page(*cards):
    return ("<html><body>" + "".join(cards) + "</body></html>").encode()


class TestBamper(unittest.TestCase):
    def test_filters_and_price(self):
        raw = page(
            card(1, "781<sup>50</sup>"),
            card(2, "1 200"),
            card(3, "500", 2013),
            card(4, "100", note="царапины"),
            card(5, "200", note="Под заказ"),
            card(6, "300", part="Обшивка капота"),
            card(7, "300", model="Skoda Fabia"),
            card(8, "800", note="без дефектов"),
        )
        offers, n, rejected = offers_from_html(raw, "Капот", "skoda yeti", 2014)
        self.assertEqual(sorted(x["price_byn"] for x in offers), [781.5, 800, 1200])
        self.assertEqual(n, 6)
        self.assertEqual(
            rejected, {"other_or_unknown_year": 1, "condition_or_availability": 2}
        )

    def test_live_output_regression(self):
        # Recreate the five seller texts from the user's live JSON (not live HTML).
        raw = page(
            card("1XSD20018A", "755", note="Капот ШКОДА ЙЕТИ с 2014г - * SD20018A"),
            card(
                "S24-SD20020A",
                "1 095",
                note="Описание: Капот SKODA SUPERB 2013-2015 | TYG / Тайвань. Запчасть аналог-заменитель. Не Оригинал.",
            ),
            card(
                "018216", "1 425", note="Рестайлинг. Из Шотландии. Хорошее состояние."
            ),
            card(
                "TBS28658",
                "2 201",
                note="Запчасть НА ЗАКАЗ со склада в Европе. Доставка - около 2 недель. Отдельно ничего не продается.",
            ),
            card(
                "APB3380",
                "8 613",
                note="Запчасть НА ЗАКАЗ со склада в Европе. Доставка - около 2 недель.",
            ),
        )
        offers, n, rejected = offers_from_html(raw, "Капот", "skoda yeti", 2014)
        self.assertEqual(sorted(x["price_byn"] for x in offers), [755, 1425])
        self.assertEqual(
            rejected, {"description_model_conflict": 1, "condition_or_availability": 2}
        )
        r = search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, lambda u: raw)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["median_byn"], 1090)
        self.assertEqual((r["min_byn"], r["max_byn"]), (755, 1425))

    def test_availability_variants(self):
        raw = page(
            card(1, 100, note="На заказ"),
            card(2, 200, note="НА-ЗАКАЗ"),
            card(3, 300, note="подзаказ"),
            card(4, 400, note="Отдельно ничего не продаётся"),
            card(5, 500, note="В наличии, без повреждений"),
        )
        offers, _, rejected = offers_from_html(raw, "Капот", "skoda yeti", 2014)
        self.assertEqual([x["price_byn"] for x in offers], [500])
        self.assertEqual(rejected, {"condition_or_availability": 4})

    def test_model_description(self):
        raw = page(
            card(1, 100, note="Описание: Капот Шкода Суперб"),
            card(2, 200, note="Капот SKODA YETI рестайлинг"),
            card(3, 300, note="Капот SKODA оригинал"),
        )
        offers, _, rejected = offers_from_html(raw, "Капот", "skoda yeti", 2014)
        self.assertEqual(sorted(x["price_byn"] for x in offers), [200, 300])
        self.assertEqual(rejected, {"description_model_conflict": 1})

    def test_median_and_dedup(self):
        raw = page(card(1, 100), card(2, 200), card(3, 300), card(1, 100))
        r = search_parts(
            "Skoda Yeti", "2014 SKODA YETI OUTDOOR", "hood", None, lambda u: raw
        )
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["count"], 3)
        self.assertEqual(r["median_byn"], 200)

    def test_one_offer(self):
        r = search_parts(
            "Skoda Yeti", "2014 SKODA YETI", "hood", None, lambda u: page(card(1, 100))
        )
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["median_byn"], 100)
        self.assertEqual((r["min_byn"], r["max_byn"]), (100, 100))

    def test_no_side(self):
        r = search_parts(
            "Skoda Yeti",
            "2014 SKODA YETI",
            "headlight",
            None,
            lambda u: self.fail("unexpected network call"),
        )
        self.assertEqual(r["status"], "unsupported")

    def test_no_price(self):
        r = search_parts(
            "Skoda Yeti",
            "2014 SKODA YETI",
            "hood",
            None,
            lambda u: page(card(1, "Договорная")),
        )
        self.assertIsNone(r["median_byn"])
        self.assertEqual(r["count"], 0)

    def test_dynamic_category(self):
        cat = '<a href="/zchbu/zapchast_dver-perednyaya-levaya/marka_skoda/model_yeti/">Дверь передняя левая</a>'.encode()
        r = search_parts(
            "Skoda Yeti",
            "2014 SKODA YETI",
            "front-door",
            "left",
            lambda u: (
                cat
                if "/catalog/" in u
                else page(card(1, 500, part="Дверь передняя левая"))
            ),
        )
        self.assertEqual(r["count"], 1)

    def test_wrong_model(self):
        self.assertRaises(ValueError, vehicle, "Skoda Fabia", "2014 SKODA YETI")

    def test_source_error(self):
        def fail(u):
            raise OSError("blocked")

        self.assertEqual(
            search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, fail)["status"],
            "source_unavailable",
        )

    def test_second_page_404_preserves_offers(self):
        def fetch(url):
            if "PAGEN_1=" in url:
                raise CatalogHTTPError(404)
            return page(
                card(1, 755),
                card(2, 1425),
                card(3, 1095, note="Капот SKODA SUPERB"),
                card(4, 2201, note="НА ЗАКАЗ"),
            )

        r = search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, fetch)
        self.assertEqual(r["status"], "partial_results")
        self.assertEqual(r["count"], 2)
        self.assertEqual(r["median_byn"], 1090)
        self.assertEqual(r["pages_read"], 1)
        self.assertEqual(r["pagination_error"]["page"], 2)
        self.assertEqual(r["pagination_error"]["http_status"], 404)
        self.assertEqual(sorted(o["price_byn"] for o in r["offers"]), [755, 1425])

    def test_first_page_404_reports_correct_page(self):
        def fetch(url):
            raise CatalogHTTPError(404)

        r = search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, fetch)
        self.assertEqual(r["status"], "source_unavailable")
        self.assertEqual(r["pages_read"], 0)
        self.assertEqual(r["page_error"]["page"], 1)
        self.assertEqual(r["page_error"]["http_status"], 404)

    def test_later_timeout_preserves_offers_and_median(self):
        def fetch(url):
            if "PAGEN_1=" in url:
                raise TimeoutError("timeout")
            return page(card(1, 100), card(2, 200), card(3, 300))

        r = search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, fetch)
        self.assertEqual(r["status"], "partial_results")
        self.assertEqual(r["count"], 3)
        self.assertEqual(r["median_byn"], 200)
        self.assertEqual(r["pagination_error"]["page"], 2)

    def test_no_eligible_offers(self):
        r = search_parts(
            "Skoda Yeti",
            "2014 SKODA YETI",
            "hood",
            None,
            lambda u: page(card(1, 100, note="На заказ")),
        )
        self.assertEqual(r["status"], "no_verified_cards")
        self.assertEqual(r["count"], 0)
        self.assertIsNone(r["median_byn"])
        self.assertIsNone(r["min_byn"])
        self.assertIsNone(r["max_byn"])

    def test_partial_one_offer(self):
        def fetch(url):
            if "PAGEN_1=" in url:
                raise CatalogHTTPError(404)
            return page(card(1, 755))

        r = search_parts("Skoda Yeti", "2014 SKODA YETI", "hood", None, fetch)
        self.assertEqual(r["status"], "partial_results")
        self.assertEqual(r["median_byn"], 755)


if __name__ == "__main__":
    unittest.main()
