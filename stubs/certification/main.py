"""
Certification Stub — Certification issuance and validation API.
Returns contract-compliant mock certification records.
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4

app = FastAPI(title="Certification Stub", version="0.1.0")


class CertificationResponse(BaseModel):
    id: str
    orgId: str
    assessmentId: str
    status: str
    level: str
    issuedAt: str
    validUntil: str
    certUrl: Optional[str] = None


@app.get("/api/certifications", response_model=list[CertificationResponse])
def list_certifications(orgId: Optional[str] = None):
    all_certs = [
        CertificationResponse(
            id="cert-001",
            orgId="org-001",
            assessmentId="asmt-001",
            status="active",
            level="GOLD",
            issuedAt="2025-01-15T10:00:00Z",
            validUntil="2026-01-15T10:00:00Z",
            certUrl="https://cert.aisp.example.com/cert-001.pdf",
        ),
        CertificationResponse(
            id="cert-002",
            orgId="org-001",
            assessmentId="asmt-002",
            status="pending",
            level="SILVER",
            issuedAt="2025-06-01T08:00:00Z",
            validUntil="2026-06-01T08:00:00Z",
        ),
        CertificationResponse(
            id="cert-003",
            orgId="org-002",
            assessmentId="asmt-003",
            status="revoked",
            level="BRONZE",
            issuedAt="2025-03-01T12:00:00Z",
            validUntil="2026-03-01T12:00:00Z",
        ),
    ]
    if orgId:
        return [c for c in all_certs if c.orgId == orgId]
    return all_certs


@app.get("/api/certifications/{cert_id}", response_model=CertificationResponse)
def get_certification(cert_id: str):
    for c in [
        CertificationResponse(
            id=cert_id,
            orgId="org-001",
            assessmentId="asmt-001",
            status="active",
            level="GOLD",
            issuedAt="2025-01-15T10:00:00Z",
            validUntil="2026-01-15T10:00:00Z",
            certUrl="https://cert.aisp.example.com/cert-001.pdf",
        ),
    ]:
        if c.id == cert_id:
            return c
    raise HTTPException(status_code=404, detail="Certification not found")


@app.post("/api/certifications", response_model=CertificationResponse, status_code=201)
def issue_certification(body: dict):
    return CertificationResponse(
        id=str(uuid4()),
        orgId=body.get("orgId", "org-001"),
        assessmentId=body.get("assessmentId", "asmt-999"),
        status="pending",
        level=body.get("level", "PENDING"),
        issuedAt="2025-06-01T10:00:00Z",
        validUntil="2026-06-01T10:00:00Z",
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "certification-stub"}
