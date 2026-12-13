"""Ориентир по предложениям первой страницы av.by."""

from collections import Counter
from urllib.parse import parse_qs
import json
import re
from statistics import median
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit

from lxml import etree, html

# Явные соответствия предотвращают поиск другой модели по догадке.
MODELS = {
    "bmw 3 series": "bmw/3-seriya",
    "toyota camry": "toyota/camry",
    "porsche macan": "porsche/macan",
    "volvo v50": "volvo/v50",
}


def nodes(element, css_class):
    return element.xpath(
        ".//*[contains(concat(' ', normalize-space(@class), ' '), $token)]",
        token=f" {css_class} ",
    )


def content(element):
    return " ".join(" ".join(element.itertext()).split())


MULTIWORD = [
    "renault samsung",
    "dongfeng honda",
    "shenlan deepal",
    "mercedes benz",
    "aston martin",
    "iran khodro",
    "rolls royce",
    "alfa romeo",
    "great wall",
    "land rover",
    "lada ваз",
    "li auto",
    "lynk co",
]


def normalized(value):
    value = value.casefold().replace("серия", "series").replace("класс", "class")
    return " ".join(re.findall(r"[^\W_]+", value))


def prefix(title, name):
    return bool(name) and (title + " ").startswith(name + " ")


def model_path(title, fetch):
    # RAW2K titles start with a year followed by the make, model and trim.
    vehicle = normalized(re.sub(r"^\s*(?:19|20)\d{2}\s+", "", title))
    if not vehicle:
        return None
    # Match the longest model first (Golf Plus before Golf).
    # Common multi-word makes have a single directory in the av.by catalogue.
    make = next(
        (name for name in MULTIWORD if prefix(vehicle, name)), vehicle.split()[0]
    )
    brand = make.replace(" ", "-")
    page = html.fromstring(
        fetch("https://cars.av.by/" + brand, 8_000_000),
        parser=html.HTMLParser(encoding="utf-8"),
    )
    candidates = []
    tail = vehicle[len(make) :].strip()
    for link in page.xpath("//a[@href]"):
        target = urlsplit(urljoin("https://cars.av.by/", link.get("href")))
        path = target.path.strip("/")
        if target.hostname != "cars.av.by" or not re.fullmatch(
            re.escape(brand) + r"/[a-z0-9-]+", path
        ):
            continue
        slug = path.split("/")[1]
        label = normalized(re.sub(r"\s+[\d\s]+$", "", content(link)))
        for name in (normalized(slug), label):
            if prefix(tail, name):
                candidates.append((len(name), path, make + " " + name))
    if candidates:
        _, path, name = max(candidates)
        return path, name
    # Some models appear only in the selector. Use its longest matching option.
    for entry in page.xpath("//script[@id='__NEXT_DATA__']/text()"):
        try:
            state = json.loads(entry)["props"]["initialState"]["properties"]["main"]
            options = state["propertyMap"]["brands"]["value"][0]["model"]["options"]
        except (ValueError, KeyError, IndexError, TypeError):
            continue
        matches = [
            o["label"]
            for o in options
            if isinstance(o.get("label"), str) and prefix(tail, normalized(o["label"]))
        ]
        if matches:
            label = max(matches, key=lambda x: len(normalized(x)))
            slug = re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")
            if slug and label.isascii():
                return brand + "/" + slug, make + " " + normalized(label)
    return None


def market_estimate(title, fetch, radius=1):
    result = {
        "status": "unsupported_vehicle",
        "count": 0,
        "median_byn": None,
        "offers": [],
    }
    title = " ".join(title.casefold().split())
    year_match = re.search(r"\b(?:19|20)\d{2}\b", title)
    model = next(
        (name for name in MODELS if re.search(r"\b" + name + r"\b", title)), None
    )
    if not year_match:
        return result

    year = int(year_match[0])
    engine = re.search(r"\b(\d[\d,]*)\s*cc\b", title)
    liters = round(int(engine[1].replace(",", "")) / 1000, 1) if engine else None
    if model:
        path = "/" + MODELS[model]
    else:
        try:
            resolved = model_path(title, fetch)
        except (OSError, ValueError, etree.ParserError) as exc:
            return dict(
                result,
                status="source_unavailable",
                stage="model_catalog",
                error=str(exc),
            )
        if not resolved:
            return dict(result, status="model_not_matched", title=title)
        relative, model = resolved
        path = "/" + relative
    url = "https://cars.av.by" + path
    result.update(
        search_url=url,
        model=model,
        years=[year - radius, year + radius],
        engine_l=liters,
    )
    offers = {}
    stats = Counter()
    result["diagnostics"] = stats
    diesel = bool(re.search(r"\btdi\b", title, re.I))
    for page_number in range(1, 13):
        try:
            doc = html.fromstring(
                fetch(url, 8_000_000), parser=html.HTMLParser(encoding="utf-8")
            )
        except (OSError, ValueError, etree.ParserError) as exc:
            result.update(
                status="source_unavailable", error=str(exc), stop_reason="source_error"
            )
            break
        cards = nodes(doc, "listing-item")
        if not cards:
            result.update(status="no_cards", stop_reason="no_cards")
            break
        stats["pages_checked"] += 1
        stats["cards_checked"] += len(cards)
        collect_offers(cards, url, path, year, liters, offers, stats, radius, diesel)
        result["status"] = "too_few_offers"
        if len(offers) >= 3:
            result["stop_reason"] = "enough_offers"
            break
        for href in doc.xpath("//a[@href]/@href"):
            target = urlsplit(urljoin(url, href))
            if (
                target.scheme == "https"
                and target.netloc == "cars.av.by"
                and target.path in (path, "/filter")
                and parse_qs(target.query).get("page") == [str(page_number + 1)]
            ):
                url = target.geturl()
                break
        else:
            result["stop_reason"] = "last_page"
            break
    else:
        result["stop_reason"] = "page_limit"
    result.update(count=len(offers), offers=list(offers.values()))
    if len(offers) >= 3:
        result.update(
            status="ok",
            median_byn=median(item["price_byn"] for item in offers.values()),
        )
    return result


def collect_offers(cards, url, path, year, liters, offers, stats, radius, diesel):
    for card in cards:
        links = nodes(card, "listing-item__link")
        params = nodes(card, "listing-item__params")
        prices = nodes(card, "listing-item__price-primary") or nodes(
            card, "listing-item__price"
        )
        if not (links and params and prices):
            stats["missing_fields"] += 1
            continue
        target = urlsplit(urljoin(url, links[0].get("href", "")))
        if target.hostname != "cars.av.by" or not re.fullmatch(
            path + r"/\d+/?", target.path
        ):
            continue
        details = content(params[0]).lower()
        listed_year = re.search(r"\b(\d{4})\s*г\.", details)
        volume = re.search(r"\b(\d+(?:[.,]\d+)?)\s*л\b", details)
        amount = re.fullmatch(
            r"([\d ]+)\s*(?:руб\.?|р\.|BYN|Br)", content(prices[0]), re.I
        )
        if not listed_year or abs(int(listed_year[1]) - year) > radius:
            stats["year_mismatch_or_missing"] += 1
            continue
        if not amount:
            stats["unreadable_price"] += 1
            continue
        if liters is not None and (
            not volume or float(volume[1].replace(",", ".")) != liters
        ):
            stats["engine_mismatch_or_missing"] += 1
            continue
        if diesel and "дизел" not in details:
            stats["fuel_mismatch_or_missing"] += 1
            continue
        link = "https://cars.av.by" + target.path.rstrip("/")
        price = int(amount[1].replace(" ", ""))
        if price > 0:
            offers[link] = dict(
                url=link, title=content(links[0]), details=details, price_byn=price
            )
