FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ANONYMIZED_TELEMETRY=False \
    APP_HOST=0.0.0.0

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-cloud.txt .
RUN pip install --no-cache-dir -r requirements-cloud.txt

COPY . .

RUN mkdir -p app/storage/uploads app/storage/processed/chroma

EXPOSE 8000

CMD ["sh", "-c", "python -c 'from app.config import get_settings; get_settings().validate_startup()' && python -m alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
