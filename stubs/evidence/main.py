"""
Evidence Stub — Evidence store API.
Returns contract-compliant mock evidence records.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4

app = FastAPI(title="Evidence Stub", version="0.1.0")


class EvidenceRecord(BaseModel):
    id: str
    assessmentId: str
    type: str
    content: dict
    createdAt: str
    verified: bool = False


@app.get("/api/evidence", response_model=list[EvidenceRecord])
def list_evidence(assessmentId: Optional[str] = None):
    all_records = [
        EvidenceRecord(
            id="ev-001",
            assessmentId="asmt-001",
            type="screenshot",
            content={"url": "https://example.com/evidence/screenshot-001.png", "capturedAt": "2025-06-01T10:15:00Z"},
            createdAt="2025-06-01T10:15:00Z",
            verified=True,
        ),
        EvidenceRecord(
            id="ev-002",
            assessmentId="asmt-001",
            type="log",
            content={"source": "auth-service", "entries": 142, "period": "2025-06-01T00:00:00Z/2025-06-01T23:59:59Z"},
            createdAt="2025-06-01T10:20:00Z",
            verified=False,
        ),
        EvidenceRecord(
            id="ev-003",
            assessmentId="asmt-002",
            type="config",
            content={"service": "nginx", "version": "1.25", "config": {}},
            createdAt="2025-06-02T09:00:00Z",
            verified=True,
        ),
    ]

    if assessmentId:
        return [r for r in all_records if r.assessmentId == assessmentId]
    return all_records


@app.get("/api/evidence/{evidence_id}", response_model=EvidenceRecord)
def get_evidence(evidence_id: str):
    for r in [
        EvidenceRecord(
            id=evidence_id,
            assessmentId="asmt-001",
            type="screenshot",
            content={"url": "https://example.com/evidence/placeholder.png"},
            createdAt="2025-06-01T10:15:00Z",
            verified=True,
        ),
    ]:
        if r.id == evidence_id:
            return r
    raise HTTPException(status_code=404, detail="Evidence not found")


@app.post("/api/evidence", response_model=EvidenceRecord, status_code=201)
def store_evidence(body: dict):
    return EvidenceRecord(
        id=str(uuid4()),
        assessmentId=body.get("assessmentId", "unknown"),
        type=body.get("type", "generic"),
        content=body.get("content", {}),
        createdAt="2025-06-01T10:00:00Z",
        verified=False,
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "evidence-stub"}
