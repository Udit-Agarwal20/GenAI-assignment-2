FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/app/models TIKTOKEN_CACHE_DIR=/app/data/tiktoken
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt backend/requirements-core.txt /app/
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r /app/requirements.txt
RUN useradd --uid 10001 --create-home axiom && mkdir -p /app/data /app/models && chown -R axiom:axiom /app
COPY --chown=axiom:axiom backend/app /app/app
USER axiom
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
