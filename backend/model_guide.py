"""Indicative prices and near misses from pages fetched during the strict search."""

import re
from collections import Counter
from statistics import median
from urllib.parse import urlsplit

from lxml import html
from avby_market import collect_offers, nodes, content
from kufar_market import read_offers


def generation_at(doc, path, year):
    labels = set()
    for a in doc.xpath("//a[@href]"):
        target = urlsplit(a.get("href")).path
        if (
            not re.fullmatch(re.escape(path) + r"/[^/]+/?", target)
            or target.rstrip("/").split("/")[-1].isdigit()
        ):
            continue
        span = re.match(r"^([^,]+),\s*(\d{4})\s*[-–]\s*(\d{4}|\.\.\.)", content(a))
        if span and int(span[2]) <= year <= (
            9999 if span[3] == "..." else int(span[3])
        ):
            labels.add(span[1].split("·")[0].strip())
    return labels.pop() if len(labels) == 1 else None


def build_guide(title, market, pages):
    year = sum(market["years"]) // 2
    model = market["model"]
    liters = market.get("engine_l")
    fuel = None
    if re.search(r"\b(tdi|tdci|diesel|dci|hdi|crdi)\b", title, re.I):
        fuel = "дизель"
    elif re.search(r"\b(petrol|gasoline|tsi|tfsi)\b", title, re.I):
        fuel = "бензин"
    sources = market.get("sources", [])
    model_url = next(
        (s.get("search_url") for s in sources if s["source"] == "av.by"), None
    )
    path = urlsplit(model_url or "").path
    generation = None
    pool = {}
    for url, raw in pages.items():
        doc = html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8"))
        host = urlsplit(url).hostname
        if url == model_url:
            generation = generation_at(doc, path, year)
        if (
            host == "cars.av.by"
            and path
            and (url == model_url or urlsplit(url).path == "/filter")
        ):
            collect_offers(
                nodes(doc, "listing-item"),
                url,
                path,
                year,
                None,
                pool,
                Counter(),
                5,
                False,
            )
        elif host == "auto.kufar.by" and any(
            s.get("search_url") == url and s["status"] in ("ok", "too_few_offers")
            for s in sources
        ):
            items, _ = read_offers(doc, model, url, [year - 5, year + 5], None)
            pool.update((o["url"], o) for o in items)

    rows = []
    vins = set()
    for o in pool.values():
        details = o["details"].lower()
        y = re.search(r"\b(\d{4})\s*г\.", details)
        v = re.search(r"\b(\d+(?:[.,]\d+)?)\s*л\b", details)
        if not y or not v:
            continue
        vin = re.search(
            r"\b(?=[A-HJ-NPR-Z0-9]*\d)[A-HJ-NPR-Z0-9]{17}\b", details.upper()
        )
        if vin and vin[0] in vins:
            continue
        if vin:
            vins.add(vin[0])
        age = int(y[1]) - year
        volume = float(v[1].replace(",", "."))
        same_fuel = bool(fuel and re.search(r"\b" + fuel, details))
        text = o["title"] + " " + o["details"]
        same_gen = bool(
            generation
            and re.search(
                r"\b"
                + re.escape(model)
                + r"\s+"
                + re.escape(generation)
                + r"(?![\w-])",
                text,
                re.I,
            )
        )
        notes = [
            f"{int(y[1])} г. ({age:+d} г.)" if age else f"{year} г. (тот же год)",
            (
                f"{volume:g} л вместо {liters:g} л"
                if liters and volume != liters
                else f"{volume:g} л"
            ),
        ]
        notes.append(fuel if same_fuel else "топливо отличается или не подтверждено")
        if not same_gen:
            notes.append("совпадение поколения не подтверждено")
        eligible = same_gen and same_fuel and abs(age) <= 2
        rows.append(
            (
                not eligible,
                abs(age),
                not same_fuel,
                abs(volume - (liters or volume)),
                dict(
                    o, comparison=" · ".join(notes), engine_l=volume, in_median=eligible
                ),
            )
        )
    rows.sort(key=lambda r: r[:4])
    offers = [r[-1] for r in rows]
    eligible = [o for o in offers if o["in_median"]]
    return dict(
        generation=generation,
        fuel=fuel,
        count=len(eligible),
        engines=sorted({o["engine_l"] for o in eligible}),
        median_byn=(
            median(o["price_byn"] for o in eligible) if len(eligible) >= 3 else None
        ),
        offers=offers[: max(8, len(eligible))],
    )
