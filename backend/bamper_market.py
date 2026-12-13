"""Preliminary part price search; exact donor year, no compatibility guarantee."""

import re
from statistics import median
from urllib.parse import urljoin, urlsplit, urlencode
from datetime import datetime, timezone
from lxml import html

BASE = "https://bamper.by"
PARTS = {
    "hood": ("Капот", "kapot"),
    "front-bumper": ("Бампер передний", "bamper-peredniy"),
    "back-bumper": ("Бампер задний", "bamper-zadniy"),
    "windshield": ("Стекло лобовое", "steklo-lobovoe"),
    "back-windshield": ("Стекло заднее", None),
    "grille": ("Решетка радиатора", None),
    "trunk": ("Крышка багажника", None),
    "roof": ("Крыша", None),
    "radiator": ("Радиатор охлаждения", None),
    "ac-radiator": ("Радиатор кондиционера", None),
}
PAIRED = {
    "headlight": ("Фара левая", "Фара правая", "fara-levaya", "fara-pravaya"),
    "tail-light": (
        "Фонарь задний левый",
        "Фонарь задний правый",
        "fonar-zadniy-levyy",
        "fonar-zadniy-pravyy",
    ),
    "fender": ("Крыло переднее левое", "Крыло переднее правое", None, None),
    "quarter-panel": ("Крыло заднее левое", "Крыло заднее правое", None, None),
    "front-door": ("Дверь передняя левая", "Дверь передняя правая", None, None),
    "back-door": ("Дверь задняя левая", "Дверь задняя правая", None, None),
    "front-window": (
        "Стекло двери передней левой",
        "Стекло двери передней правой",
        None,
        None,
    ),
    "back-window": (
        "Стекло двери задней левой",
        "Стекло двери задней правой",
        None,
        None,
    ),
    "mirror": ("Зеркало наружное левое", "Зеркало наружное правое", None, None),
    "rocker-panel": ("Порог левый", "Порог правый", None, None),
}
# Do not assume ambiguous assemblies (SRS, gearbox, wheels, suspension) are single parts.
BRANDS = {
    "mercedes benz": "mercedes-benz",
    "mercedes": "mercedes-benz",
    "land rover": "land-rover",
    "alfa romeo": "alfa-romeo",
    "rolls royce": "rolls-royce",
    "great wall": "great-wall",
}
LINK = re.compile(r"^/zapchast_[a-z0-9-]+/[^/?#]+/?$", re.I)
MONEY = re.compile(
    r"(?<![\d.,])([1-9]\d{0,8}(?:[ \xa0]\d{3})*(?:[.,]\d{2})?)\s*(?:р\.|BYN|бел\.\s*руб\.)",
    re.I,
)
BAD = re.compile(
    r"\b(?:под|на)[\s\-–—]*заказ\b|\bотдельно\s+ничего\s+не\s+прода[её]тся\b|заказн\w* позици|нет в наличии|не в наличии|цена (?:от\b|за (?:комплект|пару|часть))|по запчастям|на запчасти|на ремонт|неисправ|царапин|трещин|вмятин|ржавчин|коррози|скол|сломан|разбит|поврежден|дефект|загнут|отлом|без креплен|без блок|без ламп|английск\w* свет|праворуль",
    re.I,
)
NEG = re.compile(
    r"без (?:видимых )?(?:дефектов|повреждений|царапин|трещин|вмятин|сколов|ржавчины)|(?:царапин|трещин|вмятин|сколов|дефектов|повреждений) нет",
    re.I,
)


def norm(s):
    return " ".join(re.findall(r"[^\W_]+", str(s).casefold().replace("ё", "е")))


def slug(s):
    return re.sub(r"[^a-z0-9]", "", s.casefold())


def vehicle(model, title):
    model = norm(model)
    title = norm(title)
    y = re.match(r"^(19\d{2}|20\d{2})\b", title)
    if not y:
        raise ValueError("Не удалось определить год из начала заголовка.")
    # Model from av.by, or explicit user input. Do not guess from trim.
    if (
        not model
        or not title[len(y[0]) :].strip().startswith(model + " ")
        and title[len(y[0]) :].strip() != model
    ):
        # Manual input may use a normalized spelling different from the title; require explicit match instead of guessing.
        raise ValueError(
            "Укажи марку и модель латиницей точно как в заголовке автомобиля."
        )
    for brand in sorted(BRANDS, key=len, reverse=True):
        if model.startswith(brand + " "):
            return BRANDS[brand], slug(model[len(brand) :]), int(y[0]), model
    words = model.split(" ", 1)
    if len(words) != 2 or not all(re.fullmatch(r"[a-z0-9 ]+", w) for w in words):
        raise ValueError("Марка и модель должны быть указаны латиницей.")
    # BMW market labels may include the word series; Bamper uses series number.
    m = words[1].removesuffix(" series") if words[0] == "bmw" else words[1]
    return slug(words[0]), slug(m), int(y[0]), model


def part_spec(code, side):
    if code in PARTS:
        return PARTS[code]
    if code in PAIRED:
        if side not in ("left", "right"):
            raise ValueError("Укажи левую или правую сторону детали.")
        a, b, c, d = PAIRED[code]
        return (a, c) if side == "left" else (b, d)
    raise ValueError("Для этой детали нужен ручной подбор конкретного узла.")


def text(el):
    # Superscript kopecks must not be interpreted as thousands.
    return " ".join(" ".join(el.itertext()).split())


def safe_url(href):
    u = urlsplit(urljoin(BASE, href))
    return (
        u.scheme == "https"
        and u.hostname in ("bamper.by", "www.bamper.by")
        and not u.username
        and not u.password
        and not u.port
    )


def catalog_path(doc, part, brand, model):
    for a in doc.xpath("//a[@href]"):
        if norm(text(a)) != norm(part):
            continue
        href = a.get("href")
        p = urlsplit(urljoin(BASE, href)).path
        if safe_url(href) and re.fullmatch(
            r"/zchbu/zapchast_[a-z0-9-]+/marka_"
            + re.escape(brand)
            + r"/model_"
            + re.escape(model)
            + r"/?",
            p,
        ):
            return p.rstrip("/") + "/"
    return None


# The catalogue title is not enough: sellers sometimes describe a different model.
# Only inspect explicit part + make + model phrases, not every mention of a car.
# This is a conservative screening heuristic, not a VIN/OEM compatibility check.
MAKE_ALIASES = {
    "skoda": ("skoda", "шкода"),
    "volkswagen": ("volkswagen", "vw", "фольксваген"),
    "bmw": ("bmw", "бмв"),
    "audi": ("audi", "ауди"),
    "ford": ("ford", "форд"),
    "toyota": ("toyota", "тойота"),
    "mercedes benz": ("mercedes benz", "mercedes", "мерседес"),
}
SKODA_MODELS = {
    "йети": "yeti",
    "суперб": "superb",
    "октавия": "octavia",
    "фабия": "fabia",
    "рапид": "rapid",
    "кодиак": "kodiaq",
    "карок": "karoq",
    "румстер": "roomster",
}


def description_model_conflict(content, part, model_name):
    name = norm(model_name)
    make = next(
        (
            m
            for m in sorted(set(BRANDS) | set(MAKE_ALIASES), key=len, reverse=True)
            if name.startswith(m + " ")
        ),
        name.split(" ")[0],
    )
    expected = name[len(make) :].strip()
    if not expected:
        return False
    aliases = MAKE_ALIASES.get(make, (make,))
    if make not in aliases:
        aliases = (*aliases, make)
    # The catalogue heading contains "к" between part and make; do not treat it as seller evidence.
    pattern = (
        r"(?<!\w)"
        + re.escape(norm(part))
        + r"\s+(?:"
        + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
        + r")\s+([^\s]+)"
    )
    for match in re.finditer(pattern, norm(content)):
        candidate = match[1]
        if make == "skoda":
            candidate = SKODA_MODELS.get(candidate, candidate)
        if candidate == expected.split()[0]:
            continue
        # Reject clear competing model names in Latin/digits or known Cyrillic aliases.
        # Generic descriptions without a recognizable model are not proof of mismatch.
        if candidate in {
            "original",
            "oem",
            "new",
            "used",
            "genuine",
            "tyg",
            "body",
            "part",
        }:
            continue
        if re.fullmatch(r"[a-z0-9]+", candidate):
            return True
    return False


def offers_from_html(raw, part, model_name, year):
    doc = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8"))
    # Convert <sup> kopecks to decimal suffix when they immediately follow digits.
    for s in doc.xpath("//sup"):
        if re.fullmatch(r"\d{2}", text(s)):
            s.text = "." + text(s)
    # Find only anchors to individual product cards, not catalogue or advertising links.
    anchors = []
    for a in doc.xpath("//a[@href]"):
        href = a.get("href")
        path = urlsplit(urljoin(BASE, href)).path
        if (
            safe_url(href)
            and LINK.fullmatch(path)
            and re.search(r"\sк\s", text(a), re.I)
        ):
            anchors.append((a, path))
    offers = {}
    rejected = {}
    recognized = 0

    def reject(reason):
        rejected[reason] = rejected.get(reason, 0) + 1

    for a, path in anchors:
        title = text(a)
        lhs, _, rhs = title.partition(" к ")
        if norm(lhs) != norm(part):
            continue
        if not (norm(rhs) + " ").startswith(model_name + " "):
            continue
        recognized += 1
        # Donor year is the final year in the heading, not generation interval.
        ym = re.search(r",\s*((?:19|20)\d{2})\s*(?:г\.?\s*)?$", title)
        if not ym or int(ym[1]) != year:
            reject("other_or_unknown_year")
            continue
        card = None
        for parent in a.iterancestors():
            if parent.tag in ("body", "html"):
                break
            product_paths = {
                urlsplit(urljoin(BASE, x.get("href"))).path
                for x in parent.xpath(".//a[@href]")
                if safe_url(x.get("href"))
                and LINK.fullmatch(urlsplit(urljoin(BASE, x.get("href"))).path)
            }
            if len(product_paths) > 1:
                break
            content = text(parent)
            if re.search(r"Артикул\s*:", content, re.I) and MONEY.search(
                re.sub(r"(\d)\s+\.(\d{2})", r"\1.\2", content)
            ):
                card = parent
                break
        if card is None:
            reject("no_card_price")
            continue
        content = re.sub(r"(\d)\s+\.(\d{2})", r"\1.\2", text(card))
        if BAD.search(NEG.sub("", content)):
            reject("condition_or_availability")
            continue
        if description_model_conflict(content, part, model_name):
            reject("description_model_conflict")
            continue
        match = MONEY.search(content)
        if not match:
            reject("no_byn_price")
            continue
        price = float(match[1].replace(" ", "").replace("\xa0", "").replace(",", "."))
        if price <= 0:
            reject("invalid_price")
            continue
        article = re.search(r"Артикул\s*:\s*([^\s]+)", content, re.I)
        oem = re.search(r"Номер запчасти\s*:\s*([A-Za-z0-9-]+)", content, re.I)
        offers[path] = {
            "title": title,
            "url": BASE + path,
            "price_byn": price,
            "year": year,
            "article": article[1] if article else None,
            "oem": oem[1] if oem else None,
            "details": content[:1000],
        }
    return list(offers.values()), recognized, rejected


class CatalogHTTPError(OSError):
    def __init__(self, status):
        self.status = status
        super().__init__("Каталог вернул HTTP " + str(status))


def page_error(exc, page, url):
    return {
        "page": page,
        "url": url,
        "http_status": getattr(exc, "status", None),
        "message": str(exc).splitlines()[0][:220] if str(exc) else type(exc).__name__,
    }


def search_parts(model, title, part_code, side, fetch):
    result = {
        "status": "unsupported",
        "offers": [],
        "median_byn": None,
        "min_byn": None,
        "max_byn": None,
        "count": 0,
        "search_url": None,
        "currency": "BYN",
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        brand, mod, year, name = vehicle(model, title)
        part, ps = part_spec(part_code, side)
        # BMW display name can be just "BMW 3" in the catalogue.
        if brand == "bmw":
            name = name.removesuffix(" series")
        if not mod:
            raise ValueError("Модель не определена.")
    except ValueError as exc:
        return dict(result, note=str(exc))
    result.update(part=part, year=year)
    try:
        if not ps:
            cat = BASE + "/catalog/" + brand + "-" + mod + "/"
            ps_path = catalog_path(
                html.fromstring(fetch(cat), parser=html.HTMLParser(encoding="utf-8")),
                part,
                brand,
                mod,
            )
            if not ps_path:
                return dict(
                    result,
                    note="Точная категория детали не найдена в каталоге. Нужен ручной подбор.",
                )
        else:
            ps_path = f"/zchbu/zapchast_{ps}/marka_{brand}/model_{mod}/"
        # Exact year restriction; no automatic year expansion for parts.
        path = ps_path + f"god_{year}-{year}/"
        url = BASE + path
        result["search_url"] = url
        all_offers = {}
        count = 0
        rejected = {}
        pagination_error = None
        result["pages_read"] = 0
        for i in range(1, 4):
            page_url = (
                url
                if i == 1
                else url
                + "?"
                + urlencode(
                    {"ACTION": "REWRITED3", "FORM_DATA": path.strip("/"), "PAGEN_1": i}
                )
            )
            try:
                raw = fetch(page_url)
                offers, n, rej = offers_from_html(raw, part, name, year)
            except Exception as exc:
                error = page_error(exc, i, page_url)
                if i == 1:
                    return dict(
                        result,
                        status="source_unavailable",
                        page_error=error,
                        note="Не удалось прочитать первую страницу Bamper.by: "
                        + error["message"],
                    )
                # Optional pagination must never discard already parsed offers.
                pagination_error = error
                break
            result["pages_read"] += 1
            count += n
            for k, v in rej.items():
                rejected[k] = rejected.get(k, 0) + v
            before = len(all_offers)
            for o in offers:
                all_offers[o["url"]] = o
            if n == 0 or (i > 1 and len(all_offers) == before):
                break
            if len(all_offers) >= 5:
                break
        # Same OEM is not a duplicate: distinct offers are meaningful. Identical seller/article path is deduplicated.
        offers = sorted(all_offers.values(), key=lambda o: o["price_byn"])
        result.update(
            offers=offers, count=len(offers), rejected=rejected, recognized=count
        )
        warning = ""
        if pagination_error:
            result["pagination_error"] = pagination_error
            warning = f"Дополнительная страница {pagination_error['page']} не прочитана: {pagination_error['message']}. Предложения с прочитанных страниц сохранены. "
        if offers:
            prices = [o["price_byn"] for o in offers]
            return dict(
                result,
                status="partial_results" if pagination_error else "ok",
                median_byn=round(median(prices), 2),
                min_byn=min(prices),
                max_byn=max(prices),
                note=warning
                + "Ориентир по найденным предложениям. Совместимость, OEM, комплектацию и наличие необходимо подтвердить.",
            )
        return dict(
            result,
            status="no_verified_cards",
            note=warning + "Подходящих предложений с ценой нет. Цена не рассчитана.",
        )
    except Exception as exc:
        return dict(
            result,
            status="source_unavailable",
            note="Не удалось прочитать Bamper.by: " + str(exc).splitlines()[0][:220],
        )


def live_search(model, title, part_code, side=None):
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as runtime:
            browser = runtime.chromium.launch()
            try:
                page = browser.new_page(locale="ru-BY")

                def fetch(url):
                    response = page.goto(
                        url, wait_until="domcontentloaded", timeout=20000
                    )
                    if response is None:
                        raise OSError("Сайт не вернул HTTP-ответ")
                    if response.status >= 400:
                        raise CatalogHTTPError(response.status)
                    if not safe_url(page.url):
                        raise OSError(
                            "Неожиданное перенаправление за пределы Bamper.by"
                        )
                    raw = page.content().encode("utf-8")
                    if len(raw) > 8_000_000:
                        raise ValueError("Слишком большая страница")
                    return raw

                return search_parts(model, title, part_code, side, fetch)
            finally:
                browser.close()
    except Exception as exc:
        return dict(
            status="source_unavailable",
            offers=[],
            count=0,
            median_byn=None,
            note=str(exc).splitlines()[0][:220],
        )


if __name__ == "__main__":
    import argparse, json

    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--part", required=True)
    p.add_argument("--side", choices=["left", "right"])
    a = p.parse_args()
    print(
        json.dumps(
            live_search(a.model, a.title, a.part, a.side), ensure_ascii=False, indent=2
        )
    )
