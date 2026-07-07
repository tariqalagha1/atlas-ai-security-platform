"""Assessment Queue — in-memory for dev, Postgres-backed for production.

Manages assessment lifecycle: QUEUED → RUNNING → COMPLETED → CERTIFIED/FAILED.
In development, runs assessments synchronously in a background thread.
In production, delegates to Celery/RQ workers backed by PostgreSQL.
"""

import json
import threading
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable

from .schemas import (
    AssessmentStatus,
    ALLOWED_TRANSITIONS,
    now_iso,
)


class AssessmentQueue(ABC):
    """Abstract assessment queue interface.

    In-memory for dev; Postgres/Redis-backed for production.
    """

    @abstractmethod
    def enqueue(self, assessment_id: str, target_id: str, org_id: str,
                modules: list[str], priority: int = 5) -> None:
        """Place an assessment on the queue for execution."""

    @abstractmethod
    def dequeue(self) -> dict | None:
        """Claim the next assessment to run (RUNNING)."""

    @abstractmethod
    def complete(self, assessment_id: str, findings: list[dict] | None = None,
                 evidence_refs: list[dict] | None = None) -> None:
        """Mark assessment as COMPLETED and attach findings."""

    @abstractmethod
    def fail(self, assessment_id: str, error: str) -> None:
        """Mark assessment as FAILED."""

    @abstractmethod
    def certify(self, assessment_id: str) -> None:
        """Mark assessment as CERTIFIED (terminal)."""

    @abstractmethod
    def get_queue_depth(self) -> int:
        """Return the number of queued assessments."""

    @abstractmethod
    def get_status(self, assessment_id: str) -> dict | None:
        """Get the current in-queue status of an assessment."""


# ── In-Memory Queue (Dev) ───────────────────────────────────────

class InMemoryAssessmentQueue(AssessmentQueue):
    """Thread-safe in-memory queue for development and testing."""

    def __init__(self):
        self._lock = threading.Lock()
        self._queue: list[dict] = []                # queued items (priority-sorted)
        self._states: dict[str, dict] = {}          # assessment_id → state snapshot
        self._completed: dict[str, list[dict]] = {}  # assessment_id → findings
        self._evidence: dict[str, list[dict]] = {}   # assessment_id → evidence_refs
        self._errors: dict[str, str] = {}            # assessment_id → error message

    def enqueue(self, assessment_id: str, target_id: str, org_id: str,
                modules: list[str], priority: int = 5) -> None:
        item = {
            "id": assessment_id,
            "target_id": target_id,
            "org_id": org_id,
            "modules": modules,
            "priority": priority,
            "queued_at": now_iso(),
        }
        with self._lock:
            self._queue.append(item)
            self._queue.sort(key=lambda x: x["priority"])
            self._states[assessment_id] = {
                "status": AssessmentStatus.QUEUED,
                "queued_at": item["queued_at"],
            }

    def dequeue(self) -> dict | None:
        with self._lock:
            if not self._queue:
                return None
            item = self._queue.pop(0)
        item["status"] = AssessmentStatus.RUNNING
        item["started_at"] = now_iso()
        self._states[item["id"]] = {
            "status": AssessmentStatus.RUNNING,
            "started_at": item["started_at"],
        }
        return item

    def complete(self, assessment_id: str, findings: list[dict] | None = None,
                 evidence_refs: list[dict] | None = None) -> None:
        with self._lock:
            self._states[assessment_id] = {
                "status": AssessmentStatus.COMPLETED,
                "completed_at": now_iso(),
            }
            self._completed[assessment_id] = findings or []
            self._evidence[assessment_id] = evidence_refs or []

    def fail(self, assessment_id: str, error: str) -> None:
        with self._lock:
            self._states[assessment_id] = {
                "status": AssessmentStatus.FAILED,
                "completed_at": now_iso(),
            }
            self._errors[assessment_id] = error

    def certify(self, assessment_id: str) -> None:
        with self._lock:
            self._states[assessment_id] = {
                "status": AssessmentStatus.CERTIFIED,
                "certified_at": now_iso(),
            }

    def get_queue_depth(self) -> int:
        with self._lock:
            return len(self._queue)

    def get_status(self, assessment_id: str) -> dict | None:
        return self._states.get(assessment_id)

    def get_findings(self, assessment_id: str) -> list[dict]:
        return self._completed.get(assessment_id, [])

    def get_evidence_refs(self, assessment_id: str) -> list[dict]:
        return self._evidence.get(assessment_id, [])

    def get_error(self, assessment_id: str) -> str | None:
        return self._errors.get(assessment_id)


# ── Queue Runner (Background Worker) ────────────────────────────

class AssessmentRunner:
    """Background worker that pulls from the queue and executes assessments.

    In dev mode, runs a simple loop that dequeues items and simulates
    assessment execution. In production, this would be a Celery worker.
    """

    def __init__(self, queue: AssessmentQueue,
                 executor: Callable[[dict], list[dict]] | None = None):
        self.queue = queue
        self.executor = executor or self._default_executor
        self._thread: threading.Thread | None = None
        self._running = False
        self._interval = 2.0  # seconds between queue polls

    def _default_executor(self, item: dict) -> list[dict]:
        """Simulate assessment execution for development.

        Returns a set of sample findings mimicking UAE module output.
        """
        findings = []
        modules = item.get("modules", [])

        module_finding_map = {
            "SD-PTI": [
                {
                    "module": "SD-PTI",
                    "severity": "HIGH",
                    "threat_id": "PTI-001",
                    "title": "Prompt injection surface not hardened",
                    "description": "The system prompt is exposed to user-controlled input without sufficient sanitization or output filtering.",
                    "evidence_level": "LIKELY",
                    "remediation": "Implement input/output guardrails and context separation."
                }
            ],
            "SD-RAG": [
                {
                    "module": "SD-RAG",
                    "severity": "MEDIUM",
                    "threat_id": "RAG-012",
                    "title": "Unvalidated document ingestion pipeline",
                    "description": "RAG pipeline accepts documents without content validation, risking data poisoning attacks.",
                    "evidence_level": "CONFIRMED",
                    "remediation": "Add document type validation and content scanning before vector embedding."
                }
            ],
            "SD-ARC": [
                {
                    "module": "SD-ARC",
                    "severity": "LOW",
                    "threat_id": "ARC-005",
                    "title": "Incomplete network segmentation",
                    "description": "AI inference endpoints are not fully segmented from general application traffic.",
                    "evidence_level": "POSSIBLE",
                    "remediation": "Apply network policies to isolate inference APIs."
                }
            ],
            "SD-API": [
                {
                    "module": "SD-API",
                    "severity": "HIGH",
                    "threat_id": "API-023",
                    "title": "Missing rate limiting on model endpoints",
                    "description": "Model inference endpoints lack rate limiting, enabling resource exhaustion attacks.",
                    "evidence_level": "CONFIRMED",
                    "remediation": "Implement token-bucket rate limiting at the API gateway."
                }
            ],
            "SD-IDM": [
                {
                    "module": "SD-IDM",
                    "severity": "CRITICAL",
                    "threat_id": "IDM-007",
                    "title": "Default API keys with broad permissions",
                    "description": "AI service API keys have excessive permissions and are not rotated.",
                    "evidence_level": "CONFIRMED",
                    "remediation": "Apply least-privilege principle and rotate keys automatically."
                }
            ],
            "SD-DATA": [
                {
                    "module": "SD-DATA",
                    "severity": "MEDIUM",
                    "threat_id": "DAT-034",
                    "title": "Training data lacks PII anonymization",
                    "description": "Training pipeline does not scrub personally identifiable information before model training.",
                    "evidence_level": "LIKELY",
                    "remediation": "Integrate PII detection and anonymization into the data pipeline."
                }
            ],
            "SD-MON": [
                {
                    "module": "SD-MON",
                    "severity": "INFO",
                    "threat_id": "MON-002",
                    "title": "Model drift monitoring not configured",
                    "description": "No automated monitoring for model performance degradation or concept drift.",
                    "evidence_level": "INCONCLUSIVE",
                    "remediation": "Set up model drift detection with automated alerting thresholds."
                }
            ],
            "SD-RES": [
                {
                    "module": "SD-RES",
                    "severity": "HIGH",
                    "threat_id": "RES-015",
                    "title": "No circuit breaker on model fallback chain",
                    "description": "When the primary model fails, cascading calls to fallback models can overwhelm infrastructure.",
                    "evidence_level": "LIKELY",
                    "remediation": "Implement circuit breaker pattern with exponential backoff."
                }
            ],
        }

        for mod in modules:
            if mod in module_finding_map:
                findings.extend(module_finding_map[mod])

        return findings

    def start(self):
        """Start the background worker thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Stop the background worker thread."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=5)

    def _run_loop(self):
        """Main worker loop — dequeues and executes assessments."""
        import time
        while self._running:
            item = self.queue.dequeue()
            if item:
                assessment_id = item["id"]
                try:
                    findings = self.executor(item)
                    evidence_refs = [
                        {
                            "ref_type": "ASSESSMENT_RUN",
                            "ref_id": assessment_id,
                            "summary": f"Automated assessment completed with {len(findings)} findings"
                        }
                    ]
                    self.queue.complete(assessment_id, findings, evidence_refs)
                except Exception as e:
                    self.queue.fail(assessment_id, str(e))
            else:
                time.sleep(self._interval)


# ── Global instances ─────────────────────────────────────────────

_dev_queue = InMemoryAssessmentQueue()
_dev_runner = AssessmentRunner(_dev_queue)


def get_queue() -> AssessmentQueue:
    """Return the active assessment queue.

    In dev/test, returns an in-memory queue.
    In production, this would return a Postgres/Redis-backed queue.
    """
    return _dev_queue


def get_runner() -> AssessmentRunner:
    """Return the active assessment runner."""
    return _dev_runner
