FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --from=packages/shared /app/packages/shared packages/shared
COPY evidence/ services/evidence/

CMD ["uvicorn", "services.evidence.main:app", "--host", "0.0.0.0", "--port", "8008"]
