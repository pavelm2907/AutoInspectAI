FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PYTHONPATH=/app/backend \
    YOLO_CONFIG_DIR=/home/appuser/.config/Ultralytics \
    HF_HOME=/home/appuser/.cache/huggingface \
    AUTOINSPECT_HEADLESS=1

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
      ca-certificates libgl1 libglib2.0-0 libgomp1 libatomic1 \
    && rm -rf /var/lib/apt/lists/*
# Separate layers and a persistent download cache for slow connections.
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install --upgrade pip
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install --index-url https://download.pytorch.org/whl/cpu 'torch>=2.6,<3' 'torchvision>=0.21,<1'
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip python -m pip install -r requirements.txt
RUN python -m pip check
RUN python -m playwright install-deps chromium
RUN python -m playwright install chromium

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/imports /app/models /home/appuser/.config/Ultralytics /home/appuser/.cache/huggingface \
    && chown -R appuser:appuser /app/imports /home/appuser \
    && chmod -R a+rX /ms-playwright
COPY backend/ /app/backend/
COPY frontend/ /app/frontend/
USER appuser
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "ui_server:app", "--host", "0.0.0.0", "--port", "8000"]
