"""
MDN Stub — Mission DNA retrieval API.
Returns contract-compliant mock mission configuration.
"""
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional

app = FastAPI(title="MDN Stub", version="0.1.0")


class MissionDNAResponse(BaseModel):
    missionId: str
    name: str
    status: str
    config: dict
    metadata: dict


@app.get("/api/mdn/missions/{mission_id}", response_model=MissionDNAResponse)
def get_mission(mission_id: str):
    return MissionDNAResponse(
        missionId=mission_id,
        name="Default Security Assessment",
        status="active",
        config={
            "assessmentTypes": ["sdt", "penetration-test", "compliance"],
            "schedule": "weekly",
            "retentionDays": 365,
            "alertThreshold": "HIGH",
        },
        metadata={
            "createdBy": "admin@aisp.local",
            "createdAt": "2025-01-15T10:00:00Z",
            "updatedAt": "2025-06-01T08:30:00Z",
            "version": 3,
        },
    )


@app.get("/api/mdn/missions", response_model=list[MissionDNAResponse])
def list_missions():
    return [
        MissionDNAResponse(
            missionId="msn-001",
            name="Production Security Assessment",
            status="active",
            config={"assessmentTypes": ["sdt"], "schedule": "daily"},
            metadata={"createdBy": "admin@aisp.local", "version": 1},
        ),
        MissionDNAResponse(
            missionId="msn-002",
            name="Compliance Audit Q3",
            status="pending",
            config={"assessmentTypes": ["compliance"], "schedule": "quarterly"},
            metadata={"createdBy": "assessor@aisp.local", "version": 2},
        ),
    ]


@app.get("/health")
def health():
    return {"status": "ok", "service": "mdn-stub"}
