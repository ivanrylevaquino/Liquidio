# Liquidio: API + built Vue SPA in one container (Render, or any Docker host).
# Build:  docker build -t liquidio .        (--build-arg INSTALL_OCR=0 for a smaller image without OCR)
# Run:    docker run -p 8000:8000 --env-file .env liquidio

# ---- 1. Frontend -------------------------------------------------------------
FROM node:20-alpine AS frontend
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Backend --------------------------------------------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Optional OCR (RapidOCR). Pinned to 1.2.3: the version the memory profile and tests were
# measured with (1.4.x changed its internals and needs extra packages). Installed with the
# headless OpenCV build so no system graphics libraries are needed; the models ship in the wheel.
ARG INSTALL_OCR=1
RUN if [ "$INSTALL_OCR" = "1" ]; then \
      pip install --no-deps "rapidocr-onnxruntime==1.2.3" && \
      pip install onnxruntime opencv-python-headless numpy pyclipper shapely pyyaml six ; \
    fi

COPY alembic.ini ./
COPY backend/ backend/
COPY --from=frontend /web/dist frontend/dist

RUN useradd --create-home --uid 10001 liquidio && mkdir -p /app/backend/uploads && chown -R liquidio /app/backend/uploads
USER liquidio

ENV PORT=8000
EXPOSE 8000
# Migrations run on every start (no-op when up to date). --proxy-headers makes the app see
# https and the real client IP behind Render's load balancer.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*' --workers 1"]
