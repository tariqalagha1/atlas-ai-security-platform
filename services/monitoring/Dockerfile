FROM python:3.11-slim

WORKDIR /app

COPY monitoring/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY packages/shared packages/shared
COPY monitoring/ services/monitoring/

CMD ["uvicorn", "services.monitoring.main:app", "--host", "0.0.0.0", "--port", "8007"]
