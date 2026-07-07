"""
SDT Stub — Security Decision Tree assessment API.
Returns contract-compliant mock assessment results.
"""
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4

app = FastAPI(title="SDT Stub", version="0.1.0")


class AssessmentRequest(BaseModel):
    targetId: str
    assessmentType: str = "security-decision-tree"
    parameters: Optional[dict] = None


class AssessmentResponse(BaseModel):
    id: str
    targetId: str
    status: str
    result: dict


@app.post("/api/sdt/assessments", response_model=AssessmentResponse, status_code=201)
def create_assessment(body: AssessmentRequest):
    return AssessmentResponse(
        id=str(uuid4()),
        targetId=body.targetId,
        status="completed",
        result={
            "score": 72,
            "level": "MEDIUM",
            "findings": [
                {"id": "F-001", "severity": "HIGH", "title": "Weak authentication detected"},
                {"id": "F-002", "severity": "MEDIUM", "title": "Missing TLS on internal endpoint"},
                {"id": "F-003", "severity": "LOW", "title": "Verbose error messages"},
            ],
            "recommendations": [
                "Enforce MFA for all admin accounts",
                "Enable TLS 1.3 on all internal services",
            ],
        },
    )


@app.get("/api/sdt/assessments/{assessment_id}", response_model=AssessmentResponse)
def get_assessment(assessment_id: str):
    return AssessmentResponse(
        id=assessment_id,
        targetId="org-001",
        status="completed",
        result={
            "score": 85,
            "level": "LOW",
            "findings": [],
            "recommendations": [],
        },
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "sdt-stub"}
