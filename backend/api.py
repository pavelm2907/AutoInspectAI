from config import MODELS_DIR, DB_NAME
from copart_import import router as copart_router
from repair_advisor import recommend
from repair_calculator import RULES, enrich, match_tariff
from pydantic import BaseModel, Field

import psycopg
from fastapi import Query
from psycopg.rows import dict_row

from typing import Annotated
from fastapi import File

from io import BytesIO
from fastapi.responses import Response

from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from ultralytics import YOLO

app = FastAPI(title="AutoInspect AI")
app.include_router(copart_router)

models_dir = MODELS_DIR
damage_model = YOLO(str(models_dir / "damage_yolo11n_seg.pt"))
parts_model = YOLO(str(models_dir / "car_parts_yolo11n_seg.pt"))
model_lock = Lock()


def predict_damage(image: Image.Image) -> list[dict]:
    options = {
        "device": "cpu",
        "imgsz": 640,
        "conf": 0.25,
        "retina_masks": True,
        "verbose": False,
    }

    with model_lock:
        damage = damage_model.predict(
            image, **(options | {"conf": 0.30, "classes": [0, 1, 2, 3, 4]})
        )[0]
        if damage.masks is None:
            return []

        parts = parts_model.predict(image, **options)[0]

    part_masks = None
    if parts.masks is not None:
        part_masks = parts.masks.data.cpu().numpy().astype(bool)

    damages = []
    for box, polygon, mask in zip(
        damage.boxes, damage.masks.xy, damage.masks.data, strict=True
    ):
        damage_mask = mask.cpu().numpy().astype(bool)
        damage_area = int(damage_mask.sum())
        part_name = None
        part_coverage = 0.0
        damage_ratio = None
        part_instance = None

        if part_masks is not None and len(part_masks) > 0 and damage_area > 0:
            intersections = (part_masks & damage_mask).sum(axis=(1, 2))
            best_index = int(intersections.argmax())
            overlap = int(intersections[best_index])

            if overlap > 0:
                part_id = int(parts.boxes.cls[best_index].item())
                part_name = parts.names[part_id]
                part_coverage = round(overlap / damage_area, 4)
                part_area = int(part_masks[best_index].sum())
                damage_ratio = round(overlap / part_area, 6) if part_area else None
                part_instance = best_index

        damages.append(
            {
                "class_name": damage.names[int(box.cls.item())],
                "confidence": round(box.conf.item(), 4),
                "polygon": polygon.tolist(),
                "part_name": part_name,
                "part_coverage": part_coverage,
                "damage_ratio": damage_ratio,
                "part_instance": part_instance,
            }
        )

    return damages


@app.post("/predict")
def predict(file: UploadFile):
    try:
        with Image.open(file.file, formats=("JPEG", "PNG")) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Загрузи корректное изображение JPEG или PNG") from exc

    damages = predict_damage(image)
    return {
        "image_width": image.width,
        "image_height": image.height,
        "count": len(damages),
        "damages": damages,
    }


from PIL import ImageDraw


@app.post(
    "/predict/preview",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
)
def predict_preview(file: UploadFile):
    try:
        with Image.open(file.file, formats=("JPEG", "PNG")) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Загрузи корректное изображение JPEG или PNG") from exc

    damages = predict_damage(image)
    draw = ImageDraw.Draw(image)

    for damage in damages:
        points = [(round(x), round(y)) for x, y in damage["polygon"]]
        if len(points) < 3:
            continue

        draw.line(points + [points[0]], fill="cyan", width=3)

        part = damage["part_name"] or "unknown part"
        label = f"{damage['class_name']} - {part}"
        left, top, right, bottom = draw.textbbox((0, 0), label)
        w, h = right - left, bottom - top

        x = max(0, min(min(px for px, _ in points), image.width - w - 6))
        y = max(0, min(min(py for _, py in points) - h - 6, image.height - h - 6))
        draw.rectangle((x, y, x + w + 6, y + h + 6), fill="black")
        draw.text((x + 3 - left, y + 3 - top), label, fill="white")

    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return Response(content=buffer.getvalue(), media_type="image/png")


@app.post("/predict/batch")
def predict_batch(
    files: Annotated[
        list[UploadFile],
        File(json_schema_extra={"items": {"type": "string", "format": "binary"}}),
    ],
):
    results = []

    for file in files:
        try:
            result = predict(file)
        except HTTPException as exc:
            if exc.status_code != 400:
                raise
            results.append(
                {
                    "filename": file.filename,
                    "error": exc.detail,
                }
            )
            continue

        results.append(
            {
                "filename": file.filename,
                **result,
            }
        )

    return {
        "image_count": len(files),
        "results": results,
    }


@app.get("/repair/prices")
def search_repair_prices(q: str = Query(min_length=2, max_length=100)):
    term = q.strip()
    if len(term) < 2:
        raise HTTPException(422, "Введи хотя бы два символа")

    sql = """
        SELECT category, operation_name, provider, source_price,
               price_kind, price_min, price_max, currency, source_url
        FROM repair_labor_prices
        WHERE strpos(lower(operation_name), lower(%s)) > 0
           OR strpos(lower(category), lower(%s)) > 0
        ORDER BY operation_name, provider, source_price
        LIMIT 100
    """

    try:
        with psycopg.connect(
            dbname=DB_NAME,
            connect_timeout=5,
            row_factory=dict_row,
        ) as connection:
            rows = connection.execute(sql, (term, term)).fetchall()
    except psycopg.OperationalError as exc:
        raise HTTPException(
            503,
            "Не удалось подключиться к PostgreSQL. Проверь запуск сервера и параметры подключения.",
        ) from exc

    return {"query": term, "count": len(rows), "results": rows}


from raw2k_import import Raw2kRequest, import_lot


@app.post("/listings/raw2k/import")
def import_raw2k(request: Raw2kRequest):
    return import_lot(request.url, predict_damage)


class RepairAdviceRequest(BaseModel):
    damage_report: str | None = Field(default=None, max_length=20000)
    photos: list[dict] = Field(default_factory=list, max_length=100)


@app.post("/repair/recommend")
def recommend_repairs(request: RepairAdviceRequest):
    rows = recommend(request.damage_report, request.photos)
    wanted = {
        (row.get("part_code"), op["code"]) for row in rows for op in row["operations"]
    }
    try:
        tariffs = load_auto_tariffs(wanted)
    except psycopg.Error:
        for row in rows:
            for op in row["operations"]:
                op.update(
                    tariffs=[],
                    chosen=-1,
                    note="Автоподбор недоступен: ошибка PostgreSQL. Повтори или выбери тариф вручную.",
                )
        return {"rows": rows, "tariff_status": "database_error"}
    return {"rows": enrich(rows, tariffs), "tariff_status": "ok"}


def load_auto_tariffs(wanted):
    pairs = sorted({RULES[key] for key in wanted if key in RULES})
    if not pairs:
        return []
    categories, names = zip(*pairs)
    sql = """
        SELECT category, operation_name, provider, source_price,
               price_kind, price_min, price_max, currency, source_url,
               unit_note, checked_on, city
        FROM repair_labor_prices
        WHERE currency = 'BYN' AND city = 'Минск'
          AND (category, operation_name) IN (
              SELECT * FROM unnest(%s::text[], %s::text[])
          )
        ORDER BY category, operation_name, provider, source_price
    """
    with psycopg.connect(
        dbname=DB_NAME, connect_timeout=5, row_factory=dict_row
    ) as connection:
        return connection.execute(sql, (list(categories), list(names))).fetchall()


class AutoTariffRequest(BaseModel):
    part_code: str | None = Field(default=None, max_length=100)
    code: str = Field(max_length=30)


@app.post("/repair/tariffs/auto")
def automatic_tariff(request: AutoTariffRequest):
    try:
        rows = load_auto_tariffs({(request.part_code, request.code)})
    except psycopg.Error as exc:
        raise HTTPException(503, "Автоподбор недоступен: ошибка PostgreSQL.") from exc
    return match_tariff(request.part_code, request.code, rows)
