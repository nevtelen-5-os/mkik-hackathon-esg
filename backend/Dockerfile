FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-hun \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FELTOLTES_MAPPA=/data/feltoltesek
EXPOSE 8000
CMD ["uvicorn", "esg.api:app", "--host", "0.0.0.0", "--port", "8000"]
