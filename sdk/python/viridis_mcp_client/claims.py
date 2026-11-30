"""Claims registry access (reads ``ib_claims.json``; the only source of theorem status).

Everything in this package that names a theorem id reads its status from here.
"""

from __future__ import annotations

import copy
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

REGISTRY_PATH = Path(__file__).with_name("ib_claims.json")

VALID_STATUSES = frozenset(
    {"derived", "conditional", "classical-model", "stub", "conjecture", "derived-negative"}
)
REQUIRED_FIELDS = ("id", "title", "status", "premises", "lean_ref", "canon_commit")

# Weakest-first ordering, used when a bare family id (e.g. "T-IB-09") is named.
_STATUS_STRENGTH = {
    "stub": 0,
    "conjecture": 1,
    "conditional": 2,
    "classical-model": 3,
    "derived-negative": 4,
    "derived": 5,
}


@lru_cache(maxsize=1)
def _raw_bytes() -> bytes:
    return REGISTRY_PATH.read_bytes()


def load_registry() -> Dict[str, Any]:
    """Return a deep copy of the registry document (callers cannot mutate the cache)."""
    doc = json.loads(_raw_bytes().decode("utf-8"))
    validate_registry(doc)
    return copy.deepcopy(doc)


def registry_sha256() -> str:
    return hashlib.sha256(_raw_bytes()).hexdigest()


def validate_registry(doc: Dict[str, Any]) -> None:
    seen = set()
    for entry in doc["claims"]:
        for field in REQUIRED_FIELDS:
            if field not in entry:
                raise ValueError(f"claim {entry.get('id')!r} missing {field!r}")
        if entry["status"] not in VALID_STATUSES:
            raise ValueError(f"claim {entry['id']!r} has invalid status {entry['status']!r}")
        if entry["id"] in seen:
            raise ValueError(f"duplicate claim id {entry['id']!r}")
        seen.add(entry["id"])


def claims_by_id() -> Dict[str, Dict[str, Any]]:
    return {c["id"]: c for c in load_registry()["claims"]}


def status_of(claim_id: str) -> Optional[str]:
    """Status for an id. A bare family id resolves to its weakest member; unknown -> None."""
    by_id = claims_by_id()
    if claim_id in by_id:
        return by_id[claim_id]["status"]
    family = [c for cid, c in by_id.items() if cid[: len(claim_id)] == claim_id
              and len(cid) == len(claim_id) + 1 and cid[-1].isalpha()]
    if not family:
        return None
    return min((c["status"] for c in family), key=lambda s: _STATUS_STRENGTH[s])


def backed_by_snapshot() -> List[Dict[str, Any]]:
    """The registry entries exactly as stored, for embedding in a signed receipt."""
    return load_registry()["claims"]
