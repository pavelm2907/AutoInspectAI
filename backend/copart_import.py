"""Импорт открытой карточки Copart и видимых фотографий галереи."""

import asyncio
import os
import re
import sys
from io import BytesIO

from fastapi import APIRouter, HTTPException
from PIL import Image
from playwright.async_api import Error as BrowserError, async_playwright
from pydantic import BaseModel

import base64

router = APIRouter()


class LotRequest(BaseModel):
    url: str


def field(text, label):
    match = re.search(
        r"(?im)^[ \t]*" + re.escape(label) + r":[ \t]*(?:\n[ \t]*)*([^\n]+)", text
    )
    if match and not match[1].strip().endswith(":"):
        return match[1].strip()
    return None


@router.post("/listings/import")
def import_listing(data: LotRequest):
    if sys.platform == "win32":
        with asyncio.Runner(loop_factory=asyncio.ProactorEventLoop) as runner:
            return runner.run(read_listing(data))
    return asyncio.run(read_listing(data))


async def read_listing(data: LotRequest):
    match = re.fullmatch(
        r"https://(?:www\.)?copart\.com/(?:[a-z]{2}/)?lot/(\d{6,10})(?:[/?#][^\s]*)?",
        data.url.strip(),
        re.I,
    )
    if not match:
        raise HTTPException(422, "Вставь ссылку на лот copart.com/lot/...")
    lot = match[1]
    url = f"https://www.copart.com/lot/{lot}"
    photos = []
    warnings = []
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=os.getenv("AUTOINSPECT_HEADLESS", "0") == "1"
            )
            try:
                page = await browser.new_page(
                    locale="en-US", viewport={"width": 1440, "height": 950}
                )
                response = await page.goto(
                    url, wait_until="domcontentloaded", timeout=45000
                )
                if response is None:
                    raise HTTPException(
                        502,
                        "Браузер завершил переход без HTTP-ответа.",
                    )

                if not response.ok:
                    raise HTTPException(
                        502,
                        detail={
                            "copart_status": response.status,
                            "final_url": response.url,
                            "page_title": await page.title(),
                        },
                    )
                heading = (
                    page.locator("h1")
                    .filter(has_text=re.compile(r"\b(?:19|20)\d{2}\b"))
                    .first
                )
                await heading.wait_for(timeout=15000)
                title = (await heading.inner_text()).strip()
                body = await page.locator("body").inner_text()
                if not re.search(r"(?i)Lot\s*(?:number|#)\s*:?\s*" + lot + r"\b", body):
                    raise HTTPException(
                        502, "Не удалось подтвердить номер лота на странице."
                    )
                assessment = re.search(
                    r"(?is)Vehicle assessment\s*(.*?)(?:Vehicle details|Current bid|$)",
                    body,
                )
                main_image = (
                    page.locator("img:visible")
                    .and_(page.get_by_alt_text(title, exact=True))
                    .first
                )
                thumbs = page.get_by_alt_text("Thumbnail - " + title, exact=True)
                count = await thumbs.count()
                seen = set()
                for index in range(min(max(count, 1), 40)):
                    try:
                        if count:
                            await thumbs.nth(index).click(timeout=2500)
                        handle = await main_image.element_handle(timeout=3000)
                        await page.wait_for_function(
                            "([img, seen]) => img.complete && img.naturalWidth >= 250 && !seen.includes(img.currentSrc)",
                            arg=[handle, list(seen)],
                            timeout=3500,
                        )
                        src = await handle.evaluate("img => img.currentSrc")
                        raw = await handle.screenshot(
                            type="jpeg", quality=90, timeout=5000
                        )
                        with Image.open(BytesIO(raw)) as img:
                            width, height = img.size
                        photos.append(
                            {
                                "index": index + 1,
                                "width": width,
                                "height": height,
                                "jpeg_base64": base64.b64encode(raw).decode("ascii"),
                            }
                        )
                        seen.add(src)
                    except BrowserError:
                        warnings.append(f"Кадр {index + 1} не удалось прочитать.")
                        if len(warnings) >= 3:
                            break
            finally:
                await browser.close()
    except BrowserError as exc:
        raise HTTPException(
            502, "Не удалось прочитать карточку через Chromium."
        ) from exc

    labels = {
        "make": "Make",
        "model": "Model",
        "year": "Year",
        "odometer": "Odometer",
        "engine": "Engine type",
        "transmission": "Transmission",
        "fuel": "Fuel",
        "primary_damage": "Primary damage",
        "secondary_damage": "Secondary damage",
        "notes": "Notes",
    }
    fields = {key: field(body, label) for key, label in labels.items()}
    if not photos:
        warnings.append("Текст получен, фотографии для анализа отсутствуют.")
    return {
        "lot": lot,
        "source_url": url,
        "title": title,
        "vehicle": fields,
        "assessment_text": assessment[1].strip() if assessment else None,
        "gallery_thumbnails": count,
        "photo_count": len(photos),
        "photos": photos,
        "warnings": warnings,
    }
