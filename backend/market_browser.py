"""Read public av.by pages in one ordinary Chromium session per valuation."""

from urllib.error import HTTPError
from urllib.parse import urlsplit

from avby_market import market_estimate
from kufar_market import with_kufar
from model_guide import build_guide


def estimate_listing(title):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return unavailable("Установите playwright и Chromium.")

    try:
        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            try:
                page = browser.new_page(locale="ru-BY")

                def read_page(url, limit):
                    try:
                        response = page.goto(
                            url, wait_until="domcontentloaded", timeout=25000
                        )
                    except Error as exc:
                        raise OSError(
                            "Не удалось загрузить страницу каталога."
                        ) from exc
                    if (
                        response is None
                        or urlsplit(page.url).hostname != urlsplit(url).hostname
                    ):
                        raise ValueError("Не получена страница каталога av.by.")
                    if response.status >= 400:
                        raise HTTPError(
                            url, response.status, response.status_text, {}, None
                        )
                    data = page.content().encode("utf-8")
                    if len(data) > limit:
                        raise ValueError("Страница превышает допустимый размер.")
                    return data

                return compare_years(title, read_page)
            finally:
                browser.close()
    except Error as exc:
        return unavailable(str(exc).splitlines()[0])


def unavailable(message):
    return {
        "status": "source_unavailable",
        "stage": "market_browser",
        "error": message,
        "median_byn": None,
        "count": 0,
        "offers": [],
    }


def compare_years(title, fetch):
    pages = {}

    def cached(url, limit):
        if url not in pages:
            pages[url] = fetch(url, limit)
        return pages[url]

    def search(radius):
        primary = market_estimate(title, cached, radius)
        return with_kufar(primary, title, cached, radius)

    strict = search(1)
    if strict["status"] != "too_few_offers" or not strict.get("years"):
        return strict
    expanded = search(2)
    result = strict
    if expanded["count"] >= strict["count"]:
        result = dict(
            expanded,
            match_mode="expanded_years",
            strict_count=strict["count"],
            strict_years=strict["years"],
        )
    if result["status"] == "too_few_offers":
        result["model_guide"] = build_guide(title, result, pages)
    return result
