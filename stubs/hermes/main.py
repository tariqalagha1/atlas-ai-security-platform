"""
Hermes Stub — AI agent delegation API.
Returns contract-compliant mock delegate_task responses.
"""
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional
from uuid import uuid4

app = FastAPI(title="Hermes Stub", version="0.1.0")


class TaskRequest(BaseModel):
    taskId: str
    agentType: str = "default"
    payload: dict


class TaskResponse(BaseModel):
    id: str
    taskId: str
    status: str
    result: dict


@app.post("/api/hermes/delegate", response_model=TaskResponse, status_code=202)
def delegate_task(body: TaskRequest):
    return TaskResponse(
        id=str(uuid4()),
        taskId=body.taskId,
        status="accepted",
        result={
            "assignedAgent": f"agent-{body.agentType}",
            "estimatedDuration": "2m",
            "queuePosition": 3,
        },
    )


@app.get("/api/hermes/tasks/{task_id}", response_model=TaskResponse)
def get_task(task_id: str):
    return TaskResponse(
        id=task_id,
        taskId="ext-001",
        status="completed",
        result={
            "summary": "Task completed successfully",
            "output": {"key": "value"},
            "duration": "45s",
        },
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "hermes-stub"}
