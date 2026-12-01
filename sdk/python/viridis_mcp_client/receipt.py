"""Receipt v2: v1 receipt payload plus capability budget, price schedule and claims.

Everything listed below is inside the signed payload, signed with the same
key (and the same ``sign`` callable) as v1:

  receipt_version 2, units, capability_budget (server-level only),
  maxwell_price_schedule, backed_by (registry snapshot at signing),
  claim_label.

Invariants (tests in tests/test_receipt.py):
  S9   changing any v2 field breaks verification; backed_by equals the
       registry at signing; v1 receipts still verify through the v1 verifier.
  S11  the public projection (verify page / badge) contains only server URL,
       date, result, receipt id, server-level bit budget and claim label.

Envelope assumption (flag): ``{"payload": {...}, "signature": "<str>"}`` with
signature over canonical JSON (sorted keys, compact separators, UTF-8). If the
hosted v1 envelope differs, adapt ``canonical_bytes`` / the envelope keys in
mcp-services, not the field set.
"""

from __future__ import annotations

import json
from typing import Any, Callable, Dict, Mapping, Optional

from .claims import backed_by_snapshot, registry_sha256

RECEIPT_VERSION = 2
CLAIM_LABEL = (
    "Measured bounds use Shannon information and a random-oracle hash-search model. "
    "The Intelligence Bound is a conjecture; theorem statuses are listed."
)
REQUIRED_BASE_FIELDS = ("receipt_id", "server_url", "issued_at", "result")
SERVER_BUDGET_KEYS = frozenset(
    {"tools", "unbounded_tools", "unbounded", "read_bits_per_call_max",
     "bits_per_min_max", "units", "backed_by"}
)
PUBLIC_BUDGET_KEYS = ("read_bits_per_call_max", "bits_per_min_max", "unbounded", "units")
SCHEDULE_FORBIDDEN_KEYS = frozenset({"ledger_context", "context_id", "contexts", "ledger"})

Signer = Callable[[bytes], str]
SigVerifier = Callable[[bytes, str], bool]


def canonical_bytes(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def build_receipt_v2(
    base_payload: Mapping[str, Any],
    *,
    capability_budget_server: Mapping[str, Any],
    maxwell_price_schedule: Mapping[str, Any],
    sign: Signer,
) -> Dict[str, Any]:
    for field in REQUIRED_BASE_FIELDS:
        if field not in base_payload:
            raise ValueError(f"base payload missing {field!r}")
    extra = set(capability_budget_server) - SERVER_BUDGET_KEYS
    if extra:
        raise ValueError(f"capability_budget must be server-level only; unexpected {sorted(extra)}")
    if capability_budget_server.get("units") != "bits":
        raise ValueError("capability_budget.units must be 'bits'")
    if SCHEDULE_FORBIDDEN_KEYS & set(maxwell_price_schedule):
        raise ValueError("price schedule must not carry ledger context data")
    payload = dict(base_payload)
    payload.update(
        receipt_version=RECEIPT_VERSION,
        units="bits",
        capability_budget=dict(capability_budget_server),
        maxwell_price_schedule=dict(maxwell_price_schedule),
        backed_by=backed_by_snapshot(),
        backed_by_registry_sha256=registry_sha256(),
        claim_label=CLAIM_LABEL,
    )
    return {"payload": payload, "signature": sign(canonical_bytes(payload))}


def verify_receipt(
    receipt: Mapping[str, Any],
    *,
    verify_sig: SigVerifier,
    verify_v1: Optional[Callable[[Mapping[str, Any]], bool]] = None,
) -> Dict[str, Any]:
    """Verify v2 here; route anything without receipt_version 2 to the v1 verifier unchanged."""
    payload = receipt.get("payload") if isinstance(receipt, Mapping) else None
    version = payload.get("receipt_version") if isinstance(payload, Mapping) else None
    if version != RECEIPT_VERSION:
        if verify_v1 is None:
            return {"valid": False, "version": 1, "reason": "no v1 verifier supplied"}
        return {"valid": bool(verify_v1(receipt)), "version": 1}
    sig = receipt.get("signature")
    if not isinstance(sig, str):
        return {"valid": False, "version": 2, "reason": "missing signature"}
    try:
        ok = bool(verify_sig(canonical_bytes(payload), sig))
    except (TypeError, ValueError):
        ok = False
    return {
        "valid": ok,
        "version": 2,
        "backed_by_matches_current_registry": payload.get("backed_by") == backed_by_snapshot(),
    }


def public_view(receipt: Mapping[str, Any]) -> Dict[str, Any]:
    """Only what the public verify page and badge may show (S11)."""
    p = receipt["payload"]
    budget = p.get("capability_budget") or {}
    return {
        "server_url": p["server_url"],
        "date": str(p["issued_at"])[:10],
        "result": p["result"],
        "receipt_id": p["receipt_id"],
        "bit_budget": {k: budget.get(k) for k in PUBLIC_BUDGET_KEYS} if budget else None,
        "claim_label": p.get("claim_label"),
    }
