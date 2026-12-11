# Egy image: buildelt frontend + FastAPI + Tesseract (magyar). Indítás: docker compose up --build
FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hun \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY backend/requirements.txt .
RUN grep -v '^pytest' requirements.txt > /tmp/req.txt && pip install -r /tmp/req.txt && rm /tmp/req.txt
COPY backend/esg ./esg
COPY --from=frontend /app/frontend/dist /app/frontend/dist
RUN useradd -r -u 10001 esg && mkdir -p /data/feltoltesek && chown esg /data/feltoltesek
USER esg
ENV FELTOLTES_MAPPA=/data/feltoltesek FRONTEND_DIST=/app/frontend/dist
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/allapot', timeout=4)"
CMD ["uvicorn", "esg.api:app", "--host", "0.0.0.0", "--port", "8000"]
