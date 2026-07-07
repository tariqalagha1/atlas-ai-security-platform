FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends wget && rm -rf /var/lib/apt/lists/*

# Create data directory for persistent SQLite storage
RUN mkdir -p /data

COPY auth/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY packages/shared /app/packages/shared
COPY auth/ /app/auth/

ENV PYTHONPATH=/app
ENV ATLAS_DB_PATH=/data/auth.db

EXPOSE 4001

# Startup script: run schema migration then start uvicorn
CMD ["sh", "-c", "python -c 'from packages.shared import database; database.db_pool.init_schema()' && uvicorn auth.main:app --host 0.0.0.0 --port 4001"]
