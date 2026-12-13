from config import FRONTEND_DIR
from fastapi import HTTPException
from fastapi.responses import FileResponse
from api import app
from raw2k_import import ROOT
import re


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/inspection-photos/{lot}/{name}", include_in_schema=False)
def inspection_photo(lot: str, name: str):
    if not re.fullmatch(r"[0-9]+", lot) or not re.fullmatch(r"[0-9a-f]{64}\.jpg", name):
        raise HTTPException(404)
    path = ROOT / lot / "photos" / name
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg")


@app.get("/inspection-estimate.js", include_in_schema=False)
def estimate_script():
    return FileResponse(FRONTEND_DIR / "estimate.js",
                        media_type="application/javascript")

# Public parts catalogue endpoint, independent of PostgreSQL and YOLO inference.
from bamper_routes import router as bamper_router
app.include_router(bamper_router)

from nlp_routes import router as nlp_router
app.include_router(nlp_router)

@app.get('/inspection-style.css', include_in_schema=False)
def inspection_style():
    return FileResponse(FRONTEND_DIR / 'style.css', media_type='text/css')

@app.get('/inspection-app.js', include_in_schema=False)
def inspection_app_script():
    return FileResponse(FRONTEND_DIR / 'app.js', media_type='application/javascript')
