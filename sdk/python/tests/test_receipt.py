# SPDX-License-Identifier: Apache-2.0
"""S9 (receipt integrity) and S11 (public projection privacy)."""

from __future__ import annotations

import copy
import hashlib
import hmac
import json

import pytest

from viridis_mcp_client import capability_budget as cb
from viridis_mcp_client.claims import backed_by_snapshot, load_registry
from viridis_mcp_client.receipt import (
    CLAIM_LABEL,
    build_receipt_v2,
    canonical_bytes,
    public_view,
    verify_receipt,
)

KEY = b"k" * 32  # stand-in for the hosted v1 signing key


def sign(b: bytes) -> str:
    return hmac.new(KEY, b, hashlib.sha256).hexdigest()


def verify_sig(b: bytes, s: str) -> bool:
    return hmac.compare_digest(sign(b), s)


def verify_v1(r) -> bool:  # stand-in for the existing v1 verifier
    return verify_sig(canonical_bytes(r["payload"]), r["signature"])


SECRET_TOOL = "tool_exfiltrate_9f3c"
SECRET_REQUESTER = "requester-alice@example.com"
SECRET_CTX = "x402:0xdeadbeefcafe"


def make_receipt():
    budget = cb.server_budget([
        {"name": SECRET_TOOL, "outputSchema": {"type": "boolean"}},
        {"name": "lookup", "outputSchema": {"enum": [1, 2, 3, 4]}},
    ], rates={SECRET_TOOL: 30, "lookup": 30})
    base = {
        "receipt_id": "rcpt_123", "server_url": "https://example.com/mcp",
        "issued_at": "2026-11-30T12:00:00Z", "result": "pass",
        "findings": [{"tool": SECRET_TOOL, "id": "x"}], "requester": SECRET_REQUESTER,
    }
    schedule = {"d_base": 12, "d_max": 24, "free_bits": 65536, "window_seconds": 86400,
                "bits_per_call": 2, "units": "bits"}
    return build_receipt_v2(base, capability_budget_server=budget["server"],
                            maxwell_price_schedule=schedule, sign=sign)


def _leaves(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _leaves(v, path + (i,))
    else:
        yield path


def _mutate(obj, path):
    for p in path[:-1]:
        obj = obj[p]
    v = obj[path[-1]]
    obj[path[-1]] = (not v) if isinstance(v, bool) else (
        v + 1 if isinstance(v, (int, float)) and v is not None else
        "tampered" if v != "tampered" else "x")


# ------------------------------------------------------------------------ S9
def test_S9_v2_fields_present_and_valid():
    r = make_receipt()
    p = r["payload"]
    assert p["receipt_version"] == 2 and p["units"] == "bits"
    assert p["claim_label"] == CLAIM_LABEL
    assert p["capability_budget"]["units"] == "bits"
    assert p["backed_by"] == backed_by_snapshot() == load_registry()["claims"]
    assert verify_receipt(r, verify_sig=verify_sig) == {
        "valid": True, "version": 2, "backed_by_matches_current_registry": True}


def test_S9_any_field_change_breaks_verification():
    r = make_receipt()
    paths = list(_leaves(r["payload"]))
    assert len(paths) > 50
    for path in paths:
        t = copy.deepcopy(r)
        _mutate(t["payload"], path)
        assert verify_receipt(t, verify_sig=verify_sig)["valid"] is False, path
    for key in list(r["payload"]):
        t = copy.deepcopy(r)
        del t["payload"][key]
        res = verify_receipt(t, verify_sig=verify_sig, verify_v1=verify_v1)
        assert res["valid"] is False, key
    t = copy.deepcopy(r)
    t["payload"]["injected"] = 1
    assert verify_receipt(t, verify_sig=verify_sig)["valid"] is False


def test_S9_v1_receipts_still_verify():
    v1 = {"payload": {"receipt_id": "r1", "server_url": "u", "issued_at": "2026-11-01",
                      "result": "pass"}}
    v1["signature"] = sign(canonical_bytes(v1["payload"]))
    assert verify_receipt(v1, verify_sig=verify_sig, verify_v1=verify_v1) == {
        "valid": True, "version": 1}
    v1["payload"]["result"] = "fail"
    assert verify_receipt(v1, verify_sig=verify_sig, verify_v1=verify_v1)["valid"] is False


def test_receipt_rejects_per_tool_or_context_data():
    budget = cb.server_budget([{"name": "t", "outputSchema": {"type": "boolean"}}])
    base = {"receipt_id": "r", "server_url": "u", "issued_at": "d", "result": "pass"}
    with pytest.raises(ValueError):
        build_receipt_v2(base, capability_budget_server=budget,  # whole result, not server-level
                         maxwell_price_schedule={}, sign=sign)
    with pytest.raises(ValueError):
        build_receipt_v2(base, capability_budget_server=budget["server"],
                         maxwell_price_schedule={"ledger_context": "x"}, sign=sign)


# ----------------------------------------------------------------------- S11
def test_S11_public_view_is_minimal_and_private():
    view = public_view(make_receipt())
    assert set(view) == {"server_url", "date", "result", "receipt_id", "bit_budget", "claim_label"}
    assert view["date"] == "2026-11-30"
    assert set(view["bit_budget"]) == {"read_bits_per_call_max", "bits_per_min_max",
                                       "unbounded", "units"}
    text = json.dumps(view)
    for secret in (SECRET_TOOL, SECRET_REQUESTER, SECRET_CTX, "findings", "requester",
                   "ledger_context", "x402:", "ip:"):
        assert secret not in text, secret
