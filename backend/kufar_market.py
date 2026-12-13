"""Резервная оценка по публичной выдаче Куфар Авто."""

import re
from statistics import median
from urllib.parse import urljoin, urlsplit
from lxml import html, etree


def words(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold().replace("š", "s")))


def read_offers(doc, model, url, years, liters, diesel=False):
    offers = {}
    seen = set()
    for anchor in doc.xpath("//a[@href]"):
        target = urlsplit(urljoin(url, anchor.get("href")))
        match = re.fullmatch(r"/vi/(?:[^/]+/)*(\d+)/?", target.path)
        if (
            target.hostname not in {"auto.kufar.by", "www.kufar.by", "kufar.by"}
            or not match
        ):
            continue
        seen.add(match[1])
        details = " ".join(" ".join(anchor.itertext()).split())
        year = re.search(r"\b((?:19|20)\d{2})\s*г\.", details)
        engine = re.search(r"\b(\d+(?:[.,]\d+)?)\s*л\b", details)
        price = re.search(r"(?<![\d.,])(\d[\d ]*)\s*(?:р\.|руб\.|BYN\b)", details, re.I)
        if diesel and "дизел" not in details.casefold():
            continue
        if not year or not price or not years[0] <= int(year[1]) <= years[1]:
            continue
        if liters is not None and (
            not engine or float(engine[1].replace(",", ".")) != liters
        ):
            continue
        if " " + words(model) + " " not in " " + words(details) + " ":
            continue
        amount = int(price[1].replace(" ", ""))
        if amount > 0:
            offers[match[1]] = dict(
                title=model,
                details=details,
                url="https://" + target.hostname + target.path,
                price_byn=amount,
                source="kufar",
            )
    return list(offers.values()), len(seen)


def with_kufar(primary, title, fetch, radius=1):
    primary = dict(primary, source="av.by")
    # A model resolved by the primary catalogue has priority. Otherwise derive
    # a candidate from the lot and verify the full model-page heading.
    vehicle = re.match(r"\s*((?:19|20)\d{2})\s+(.+)", title)
    if not vehicle:
        return primary
    year = int(vehicle[1])
    years = primary.get("years", [year - radius, year + radius])
    cc = re.search(r"([\d,]+)\s*cc\b", title, re.I)
    liters = primary.get(
        "engine_l", round(int(cc[1].replace(",", "")) / 1000, 1) if cc else None
    )
    model = primary.get("model") or " ".join(vehicle[2].split()[:2])
    url = "https://auto.kufar.by/l/cars/" + words(model).replace(" ", "-")
    result = dict(
        source="kufar",
        search_url=url,
        model=model,
        years=years,
        engine_l=liters,
        count=0,
        offers=[],
        median_byn=None,
    )
    try:
        doc = html.fromstring(
            fetch(url, 12_000_000), parser=html.HTMLParser(encoding="utf-8")
        )
        heading = words(doc.xpath("normalize-space(//h1)"))
        if not heading.endswith(words(model) + " в беларуси") and not heading.endswith(
            words(model)
        ):
            result["status"] = "model_not_matched"
        else:
            offers, scanned = read_offers(
                doc, model, url, years, liters, bool(re.search(r"\btdi\b", title, re.I))
            )
            result.update(
                status="too_few_offers" if scanned else "no_cards",
                count=len(offers),
                offers=offers,
                diagnostics={"cards_checked": scanned},
            )
            if len(offers) >= 3:
                result.update(
                    status="ok", median_byn=median(o["price_byn"] for o in offers)
                )
    except (OSError, ValueError, etree.ParserError) as exc:
        result.update(status="source_unavailable", error=str(exc))
    summary = [
        {
            k: r[k]
            for k in ("source", "status", "count", "search_url", "error")
            if k in r
        }
        for r in (primary, result)
    ]
    combined = []
    seen_urls = set()
    seen_vins = set()
    for source in (primary, result):
        for offer in source["offers"]:
            link = offer["url"].split("?")[0].rstrip("/")
            vin = re.search(
                r"\b(?=[A-HJ-NPR-Z0-9]{17}\b)(?=[A-HJ-NPR-Z0-9]*[0-9])[A-HJ-NPR-Z0-9]{17}\b",
                offer.get("details", "").upper(),
            )
            if link in seen_urls or (vin and vin[0] in seen_vins):
                continue
            seen_urls.add(link)
            if vin:
                seen_vins.add(vin[0])
            combined.append(dict(offer, source=source["source"]))
    valid_page = any(r["status"] in ("ok", "too_few_offers") for r in (primary, result))
    status = "too_few_offers" if valid_page or combined else primary["status"]
    enough = len(combined) >= 3
    return dict(
        primary,
        source="combined",
        model=model,
        years=years,
        engine_l=liters,
        status="ok" if enough else status,
        count=len(combined),
        offers=combined,
        median_byn=median(o["price_byn"] for o in combined) if enough else None,
        sources=summary,
    )
