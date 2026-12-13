from fastapi import APIRouter
from pydantic import BaseModel, Field
from typing import Optional, Literal
from threading import BoundedSemaphore
from bamper_market import live_search

router = APIRouter()
slots = BoundedSemaphore(1)


class PartSearch(BaseModel):
    model: str = Field(max_length=100)
    title: str = Field(max_length=300)
    part_code: str = Field(max_length=60)
    side: Optional[Literal["left", "right"]] = None


@router.post("/repair/parts/search")
def parts_search(request: PartSearch):
    if not slots.acquire(timeout=90):
        return {
            "status": "busy",
            "offers": [],
            "count": 0,
            "median_byn": None,
            "note": "Поиск занят. Повтори запрос.",
        }
    try:
        return live_search(
            request.model, request.title, request.part_code, request.side
        )
    finally:
        slots.release()
