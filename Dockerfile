FROM python:3.11-slim AS builder
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --prefix=/install --no-cache-dir -r requirements.txt

FROM python:3.11-slim
WORKDIR /app

# Tesseract 5 (in Debian bookworm) + Poppler + required language packs
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-lat \
    tesseract-ocr-fra \
    tesseract-ocr-deu \
    tesseract-ocr-ita \
    poppler-utils \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local

COPY app.py ocr.py corrections.py docx_builder.py wordlist.py ./
COPY templates/ templates/
COPY static/ static/
COPY data/ data/

EXPOSE 5000

# Shell form needed so $PORT is expanded by the shell at runtime
CMD sh -c "gunicorn --bind 0.0.0.0:${PORT:-5000} --workers 1 --timeout 300 --keep-alive 5 app:app"
