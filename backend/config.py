"""Shared runtime paths and environment configuration."""

import os
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env", override=False)

MODELS_DIR = Path(
    os.environ.get("AUTOINSPECT_MODELS_DIR", str(PROJECT_ROOT / "models"))
).resolve()
IMPORTS_DIR = Path(
    os.environ.get("AUTOINSPECT_IMPORTS_DIR", str(PROJECT_ROOT / "imports"))
).resolve()
FRONTEND_DIR = PROJECT_ROOT / "frontend"
DB_NAME = os.environ.get("PGDATABASE", "autoinspect")
