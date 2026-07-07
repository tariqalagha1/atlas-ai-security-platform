# ─── Build Stage ───────────────────────────────────────────
FROM python:3.11-slim AS builder
WORKDIR /app

COPY stubs/certification/requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ─── Production Stage ─────────────────────────────────────
FROM python:3.11-slim AS runner
WORKDIR /app

RUN groupadd -r aisp && useradd -r -g aisp aisp

COPY --from=builder /root/.local /home/aisp/.local
ENV PATH=/home/aisp/.local/bin:$PATH

COPY stubs/certification/ ./
RUN chown -R aisp:aisp /app

USER aisp
EXPOSE 8080

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
