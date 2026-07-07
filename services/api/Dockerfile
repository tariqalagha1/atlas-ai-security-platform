FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends wget && rm -rf /var/lib/apt/lists/*

COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY packages/shared /app/packages/shared
COPY api/ /app/api/

ENV PYTHONPATH=/app

EXPOSE 4000

CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "4000"]
