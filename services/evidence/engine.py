"""Evidence Engine — core business logic.

Handles:
- Evidence submission with immutable chain linking
- Tamper detection via SHA-256 hash verification
- Chain-of-custody logging
- Finding correlation with chain integrity checks
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Optional

import sys
from pathlib import Path
_services_dir = Path(__file__).resolve().parent.parent
if str(_services_dir) not in sys.path:
    sys.path.insert(0, str(_services_dir))

from packages.shared import database
from packages.shared.audit import audit_logger

from .schemas import (
    EvidenceType,
    compute_evidence_hash,
    compute_hmac_signature,
    deserialize_chain_custody,
    deserialize_metadata,
    now_iso,
    serialize_chain_custody,
    serialize_metadata,
)


# ── Table Management ──────────────────────────────────────────────

def _ensure_evidence_tables():
    """Create evidence-related tables if they don't exist."""
    database.db_pool.execute("""
        CREATE TABLE IF NOT EXISTS evidence (
            id TEXT PRIMARY KEY,
            finding_id TEXT NOT NULL,
            assessment_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            evidence_type TEXT NOT NULL
                CHECK (evidence_type IN ('prompt','response','screenshot','network','log','document','other')),
            content TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            hash_sha256 TEXT NOT NULL,
            chain_prev_hash TEXT,
            signature TEXT,
            submitted_by TEXT NOT NULL,
            submitted_by_email TEXT NOT NULL DEFAULT '',
            source TEXT NOT NULL DEFAULT 'manual',
            metadata_json TEXT NOT NULL DEFAULT '{}',
            chain_index INTEGER NOT NULL DEFAULT 0,
            chain_custody TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_evidence_finding_id
        ON evidence(finding_id)
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_evidence_assessment_id
        ON evidence(assessment_id)
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_evidence_target_id
        ON evidence(target_id)
    """)
    database.db_pool.execute("""
        CREATE INDEX IF NOT EXISTS idx_evidence_chain_index
        ON evidence(target_id, chain_index)
    """)


# ── Evidence Submission ──────────────────────────────────────────

def submit_evidence(
    finding_id: str,
    assessment_id: str,
    target_id: str,
    evidence_type: EvidenceType,
    content: str,
    submitted_by: str,
    submitted_by_email: str = "",
    source: str = "manual",
    signature_secret: str = "",
    metadata: Optional[dict] = None,
) -> dict:
    """Submit a new piece of evidence to the immutable chain.

    Steps:
    1. Find the previous evidence entry for this target (chain linking)
    2. Compute HMAC signature for integrity seal
    3. Compute SHA-256 hash including chain_prev_hash
    4. Store with chain-of-custody log entry
    5. Log audit event

    Returns the created evidence record.
    """
    _ensure_evidence_tables()

    evidence_id = str(uuid.uuid4())
    timestamp = now_iso()

    # Find the previous evidence entry for chain linking
    prev = database.db_pool.fetch_one(
        """SELECT id, hash_sha256, chain_index
           FROM evidence
           WHERE target_id = ?
           ORDER BY chain_index DESC
           LIMIT 1""",
        (target_id,),
    )

    chain_prev_hash: Optional[str] = prev["hash_sha256"] if prev else None
    chain_index: int = (prev["chain_index"] + 1) if prev else 0

    # Compute HMAC signature
    signature = compute_hmac_signature(evidence_id, content, signature_secret)

    # Compute SHA-256 hash (immutable chain link)
    hash_sha256 = compute_evidence_hash(
        evidence_id=evidence_id,
        evidence_type=evidence_type.value,
        content=content,
        timestamp=timestamp,
        chain_prev_hash=chain_prev_hash or "",
        signature=signature,
    )

    # Create chain-of-custody entry
    custody_entry = {
        "action": "submitted",
        "timestamp": timestamp,
        "user_id": submitted_by,
        "user_email": submitted_by_email,
        "source": source,
        "details": f"Evidence submitted for finding {finding_id}",
    }
    chain_custody = [custody_entry]

    # Insert evidence record
    database.db_pool.execute(
        """INSERT INTO evidence
           (id, finding_id, assessment_id, target_id, evidence_type,
            content, timestamp, hash_sha256, chain_prev_hash, signature,
            submitted_by, submitted_by_email, source, metadata_json,
            chain_index, chain_custody)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            evidence_id,
            finding_id,
            assessment_id,
            target_id,
            evidence_type.value,
            content,
            timestamp,
            hash_sha256,
            chain_prev_hash,
            signature,
            submitted_by,
            submitted_by_email,
            source,
            serialize_metadata(metadata),
            chain_index,
            serialize_chain_custody(chain_custody),
        ),
    )

    # Audit log
    audit_logger.log(
        action="evidence_submitted",
        user_id=submitted_by,
        user_email=submitted_by_email,
        resource_type="evidence",
        resource_id=evidence_id,
        new_value={
            "finding_id": finding_id,
            "assessment_id": assessment_id,
            "target_id": target_id,
            "evidence_type": evidence_type.value,
            "chain_index": chain_index,
            "hash_sha256": hash_sha256[:16] + "...",
        },
    )

    created = database.db_pool.fetch_one(
        "SELECT * FROM evidence WHERE id = ?", (evidence_id,)
    )
    return _row_to_response(created, verify=True)


# ── Evidence Retrieval ───────────────────────────────────────────

def get_evidence(evidence_id: str, verify: bool = True) -> Optional[dict]:
    """Retrieve a single evidence record with optional tamper detection.

    Args:
        evidence_id: The evidence UUID
        verify: If True, recalculate hash and detect tampering

    Returns the evidence record with verification metadata, or None.
    """
    _ensure_evidence_tables()

    row = database.db_pool.fetch_one(
        "SELECT * FROM evidence WHERE id = ?", (evidence_id,)
    )
    if not row:
        return None

    return _row_to_response(row, verify=verify)


def list_evidence(
    target_id: Optional[str] = None,
    assessment_id: Optional[str] = None,
    finding_id: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    verify: bool = True,
) -> dict:
    """List evidence with optional filters.

    Returns paginated results with tamper verification on each entry.
    """
    _ensure_evidence_tables()

    conditions: list[str] = []
    params: list = []

    if target_id:
        conditions.append("target_id = ?")
        params.append(target_id)
    if assessment_id:
        conditions.append("assessment_id = ?")
        params.append(assessment_id)
    if finding_id:
        conditions.append("finding_id = ?")
        params.append(finding_id)

    where = "WHERE " + " AND ".join(conditions) if conditions else ""

    # Count
    count_row = database.db_pool.fetch_one(
        f"SELECT COUNT(*) as cnt FROM evidence {where}",
        tuple(params),
    )
    total = count_row["cnt"] if count_row else 0

    # Fetch
    params.extend([limit, offset])
    rows = database.db_pool.fetch_all(
        f"""SELECT * FROM evidence {where}
            ORDER BY chain_index ASC, created_at DESC
            LIMIT ? OFFSET ?""",
        tuple(params),
    )

    evidence_list = [_row_to_response(r, verify=verify) for r in rows]

    return {
        "evidence": evidence_list,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


# ── Tamper Detection ─────────────────────────────────────────────

def verify_evidence_integrity(evidence_id: str) -> dict:
    """Verify the integrity of a single evidence entry.

    Recalculates the SHA-256 hash and compares to stored value.
    Also checks the chain link to the previous entry.

    Returns a verification report.
    """
    _ensure_evidence_tables()

    row = database.db_pool.fetch_one(
        "SELECT * FROM evidence WHERE id = ?", (evidence_id,)
    )
    if not row:
        return {
            "evidence_id": evidence_id,
            "valid": False,
            "stored_hash": "",
            "recalculated_hash": "",
            "chain_valid": False,
            "chain_prev_hash": "",
            "chain_custody_entries": 0,
            "tampered": True,
            "message": "Evidence not found",
        }

    # Recalculate hash
    recalculated_hash = compute_evidence_hash(
        evidence_id=row["id"],
        evidence_type=row["evidence_type"],
        content=row["content"],
        timestamp=row["timestamp"],
        chain_prev_hash=row["chain_prev_hash"] or "",
        signature=row["signature"] or "",
    )

    hash_valid = recalculated_hash == row["hash_sha256"]

    # Verify chain link to previous entry
    chain_valid = True
    chain_message = "Chain is intact"
    if row["chain_prev_hash"]:
        prev = database.db_pool.fetch_one(
            "SELECT hash_sha256 FROM evidence WHERE hash_sha256 = ?",
            (row["chain_prev_hash"],),
        )
        if not prev:
            chain_valid = False
            chain_message = "Previous chain link not found — chain may be broken"

    custody = deserialize_chain_custody(row.get("chain_custody", "[]"))

    return {
        "evidence_id": evidence_id,
        "valid": hash_valid and chain_valid,
        "stored_hash": row["hash_sha256"],
        "recalculated_hash": recalculated_hash,
        "chain_valid": chain_valid,
        "chain_prev_hash": row["chain_prev_hash"] or "",
        "chain_custody_entries": len(custody),
        "tampered": not hash_valid,
        "message": "Evidence integrity verified" if hash_valid
        else ("Hash mismatch — evidence may have been tampered with. "
              + chain_message),
    }


def verify_evidence_chain(target_id: str) -> dict:
    """Verify the entire evidence chain for a target.

    Walks the chain from index 0 to the end, verifying each link.

    Returns a chain verification report.
    """
    _ensure_evidence_tables()

    chain = database.db_pool.fetch_all(
        """SELECT * FROM evidence
           WHERE target_id = ?
           ORDER BY chain_index ASC""",
        (target_id,),
    )

    if not chain:
        return {
            "target_id": target_id,
            "chain_length": 0,
            "intact": True,
            "broken_at": None,
            "entries_checked": 0,
            "entries_failed": 0,
            "message": "No evidence chain found for this target",
        }

    broken_at = None
    entries_checked = 0
    entries_failed = 0
    previous_hash: Optional[str] = None

    for entry in chain:
        entries_checked += 1

        # Verify chain link (previous entry's hash matches current chain_prev_hash)
        if previous_hash is not None:
            stored_prev = entry["chain_prev_hash"] or ""
            if stored_prev != previous_hash:
                entries_failed += 1
                if broken_at is None:
                    broken_at = entry["chain_index"]

        # Verify content hash
        recalculated = compute_evidence_hash(
            evidence_id=entry["id"],
            evidence_type=entry["evidence_type"],
            content=entry["content"],
            timestamp=entry["timestamp"],
            chain_prev_hash=entry["chain_prev_hash"] or "",
            signature=entry["signature"] or "",
        )
        if recalculated != entry["hash_sha256"]:
            entries_failed += 1
            if broken_at is None:
                broken_at = entry["chain_index"]

        previous_hash = entry["hash_sha256"]

    return {
        "target_id": target_id,
        "chain_length": len(chain),
        "intact": entries_failed == 0,
        "broken_at": broken_at,
        "entries_checked": entries_checked,
        "entries_failed": entries_failed,
        "message": "Chain is fully intact" if entries_failed == 0
        else f"Chain broken at index {broken_at}: {entries_failed}/{entries_checked} entries failed",
    }


# ── Finding Correlation ──────────────────────────────────────────

def correlate_finding(finding_id: str, verify: bool = True) -> dict:
    """Find all evidence linked to a specific finding.

    Also verifies chain integrity of all returned evidence.

    Returns correlation response with chain integrity status.
    """
    evidence_data = list_evidence(finding_id=finding_id, limit=1000, verify=verify)
    evidence_list = evidence_data["evidence"]

    # Determine chain integrity
    tampered_count = sum(1 for e in evidence_list if e.get("tampered", False))
    if tampered_count == 0:
        chain_integrity = "intact"
    elif tampered_count < len(evidence_list):
        chain_integrity = "partial"
    else:
        chain_integrity = "broken"

    return {
        "finding_id": finding_id,
        "evidence": evidence_list,
        "total": evidence_data["total"],
        "chain_integrity": chain_integrity,
    }


# ── Chain-of-Custody Management ──────────────────────────────────

def log_custody_event(
    evidence_id: str,
    action: str,
    user_id: str,
    user_email: str,
    source: str = "system",
    details: Optional[str] = None,
) -> Optional[dict]:
    """Add a chain-of-custody event to an evidence record.

    Used for logging access, verification, export, or other custody events.
    Does NOT modify the evidence content or hash — custody is metadata.
    """
    row = database.db_pool.fetch_one(
        "SELECT * FROM evidence WHERE id = ?", (evidence_id,)
    )
    if not row:
        return None

    custody = deserialize_chain_custody(row.get("chain_custody", "[]"))

    new_entry = {
        "action": action,
        "timestamp": now_iso(),
        "user_id": user_id,
        "user_email": user_email,
        "source": source,
        "details": details or f"Custody event: {action}",
    }
    custody.append(new_entry)

    database.db_pool.execute(
        """UPDATE evidence
           SET chain_custody = ?, updated_at = ?
           WHERE id = ?""",
        (serialize_chain_custody(custody), now_iso(), evidence_id),
    )

    # Audit log
    audit_logger.log(
        action=f"evidence_custody_{action}",
        user_id=user_id,
        user_email=user_email,
        resource_type="evidence",
        resource_id=evidence_id,
        new_value={"custody_action": action, "details": details},
    )

    return get_evidence(evidence_id, verify=False)


# ── Internal Helpers ─────────────────────────────────────────────

def _row_to_response(row: dict, verify: bool = True) -> dict:
    """Convert a database row to an evidence response dict.

    Optionally verifies integrity and attaches tamper detection metadata.
    """
    verified = None
    tampered = False

    if verify:
        recalculated = compute_evidence_hash(
            evidence_id=row["id"],
            evidence_type=row["evidence_type"],
            content=row["content"],
            timestamp=row["timestamp"],
            chain_prev_hash=row["chain_prev_hash"] or "",
            signature=row["signature"] or "",
        )
        verified = recalculated == row["hash_sha256"]
        tampered = not verified

    return {
        "id": row["id"],
        "finding_id": row["finding_id"],
        "assessment_id": row["assessment_id"],
        "target_id": row["target_id"],
        "evidence_type": row["evidence_type"],
        "content": row["content"],
        "timestamp": row["timestamp"],
        "hash_sha256": row["hash_sha256"],
        "chain_prev_hash": row.get("chain_prev_hash"),
        "signature": row.get("signature"),
        "submitted_by": row.get("submitted_by", ""),
        "submitted_by_email": row.get("submitted_by_email", ""),
        "source": row.get("source", "manual"),
        "metadata_json": row.get("metadata_json", "{}"),
        "chain_index": row.get("chain_index", 0),
        "verified": verified,
        "tampered": tampered,
        "chain_custody": deserialize_chain_custody(row.get("chain_custody", "[]")),
        "created_at": row.get("created_at", ""),
        "updated_at": row.get("updated_at", ""),
    }
