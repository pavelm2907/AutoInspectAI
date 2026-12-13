"""Импорт одной публичной карточки RAW2K."""

from market_browser import estimate_listing
from config import IMPORTS_DIR

import hashlib
import json
import os
import re
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from fastapi import HTTPException
from lxml import etree, html
from PIL import Image, ImageOps
from pydantic import BaseModel, Field


class Raw2kRequest(BaseModel):
    url: str = Field(max_length=2048)


ROOT = IMPORTS_DIR / "raw2k"
LOT = re.compile(
    r"https://(?:www\.)?raw2k\.co\.uk/vehicle-auctions/[a-zA-Z0-9_-]+-([0-9]+)/?"
)
PHOTO = re.compile(
    r"https://cdn\.raw2k\.co\.uk/[^?#]*uploads/(?:agent_portal|atf_vehicles)/[^?#]+\.jpe?g(?:\?[^#]*)?",
    re.I,
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url, limit):
    with build_opener(NoRedirect()).open(url, timeout=20) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Превышен размер файла.")
    return data


def write_atomic(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
        except OSError:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def import_lot(url, predict_damage):
    url = url.strip().split("#", 1)[0].split("?", 1)[0]
    match = LOT.fullmatch(url)
    if not match:
        raise HTTPException(422, "Нужна HTTPS-ссылка на карточку RAW2K.")
    lot = match[1]
    url = "https://www.raw2k.co.uk" + urlsplit(url).path
    try:
        doc = html.fromstring(fetch(url, 4_000_000))
    except HTTPError as exc:
        raise HTTPException(502, f"RAW2K вернул HTTP {exc.code}") from exc
    except (OSError, ValueError, etree.ParserError) as exc:
        raise HTTPException(502, "Не удалось прочитать страницу RAW2K.") from exc

    title = doc.xpath("normalize-space(//h1)")
    if not title or not re.search(
        r"Lot\s+No\s*:\s*" + lot + r"\b", " ".join(doc.itertext()), re.I
    ):
        raise HTTPException(502, "На странице не найдена карточка запрошенного лота.")
    report = None
    for heading in doc.xpath("//h2|//h3|//h4|//h5|//h6"):
        if heading.text_content().strip().lower().rstrip(":") == "damage report":
            content = heading.xpath("following::text()[normalize-space()][1]")
            report = content[0].strip() if content else None
            break

    urls = {}
    for element in doc.xpath("//a[@href]|//img[@src or @data-src]"):
        for attr in ("href", "data-src", "src"):
            value = element.get(attr)
            if value:
                photo = urljoin(url, value)
                if PHOTO.fullmatch(photo):
                    urls[photo] = None

    if not urls:
        raise HTTPException(
            502,
            {
                "lot": lot,
                "message": "В карточке RAW2K не найдены ссылки на фотографии поддерживаемого формата.",
            },
        )

    folder = ROOT / lot / "photos"
    folder.mkdir(parents=True, exist_ok=True)
    results, errors, seen = [], [], set()
    for photo in urls:
        try:
            raw = fetch(photo, 12_000_000)
            filename = hashlib.sha256(raw).hexdigest() + ".jpg"
            if filename in seen:
                continue
            with Image.open(BytesIO(raw), formats=("JPEG",)) as original:
                if original.width * original.height > 25_000_000:
                    raise ValueError("Слишком большое разрешение.")
                image = ImageOps.exif_transpose(original).convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            errors.append({"url": photo, "error": str(exc)})
            continue
        write_atomic(folder / filename, raw)
        with image:
            damages = predict_damage(image)
            results.append(
                {
                    "filename": filename,
                    "source_url": photo,
                    "width": image.width,
                    "height": image.height,
                    "count": len(damages),
                    "damages": damages,
                }
            )
        seen.add(filename)
    result = {
        "lot": lot,
        "source_url": url,
        "title": title,
        "damage_report": report,
        "photo_count": len(results),
        "photos": results,
        "errors": errors,
    }
    if not results:
        raise HTTPException(
            502, {"message": "Не удалось получить фотографии.", "errors": errors}
        )
    result["market"] = estimate_listing(title)
    write_atomic(
        folder.parent / "listing.json", json.dumps(result, ensure_ascii=False).encode()
    )
    return result
