from fastapi import APIRouter
from pydantic import BaseModel, Field
from nlp_analyzer import analyze_report

router = APIRouter()


class TextRequest(BaseModel):
    text: str = Field(default="", max_length=20000)


@router.post("/nlp/analyze")
def analyze_text(request: TextRequest):
    result = analyze_report(request.text)
    result.pop("_objects", None)
    return result
