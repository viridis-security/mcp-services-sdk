# SPDX-License-Identifier: Apache-2.0
"""S8 (honest-claims lint) and the claims registry contract."""

from __future__ import annotations

from pathlib import Path

import pytest

from viridis_mcp_client import claims
from viridis_mcp_client.claims_lint import REGISTRY_DEFAULT, lint_paths, lint_text, main

REPO = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).parent / "fixtures" / "claims_lint"
STATUSES = {c["id"]: c["status"] for c in claims.load_registry()["claims"]}


# ------------------------------------------------------------ registry contract
EXPECTED = {
    "SHANNON-COUNT": "derived",
    "IB-L1": "derived",
    "IB-T1": "conditional",
    "IB-CONJ": "conjecture",
    "RO-HASH": "classical-model",
    "CANON-REVERSIBLE-NO-BOUND": "derived-negative",
    "T-IB-09a": "conditional", "T-IB-09b": "conditional",
    "T-IB-09c": "conditional", "T-IB-09d": "conditional",
    "T-IB-01": "stub", "T-IB-02": "stub", "T-IB-06": "stub",
}


def test_registry_statuses_match_spec():
    assert STATUSES == EXPECTED
    for c in claims.load_registry()["claims"]:
        assert set(claims.REQUIRED_FIELDS) <= set(c)
        assert isinstance(c["premises"], list) and c["premises"]
    assert claims.status_of("T-IB-09") == "conditional"  # family -> weakest member
    assert claims.status_of("T-IB-05") is None
    assert "asymmetric_defense_property" in " ".join(
        claims.claims_by_id()["T-IB-09a"]["premises"])


def test_registry_never_claims_a_physical_floor():
    neg = claims.claims_by_id()["CANON-REVERSIBLE-NO-BOUND"]
    assert neg["status"] == "derived-negative"
    for c in claims.load_registry()["claims"]:
        text = " ".join(c["premises"]).lower()
        if "joule" in text:
            assert "conjecture" in text or "not a physical floor" in text


# ------------------------------------------------------------------------ S8
def test_S8_seeded_bad_fixture_fails():
    v = lint_paths([str(FIXTURES / "bad_README.md")], REGISTRY_DEFAULT)
    kinds = {(line, kind) for _, line, kind, _ in v}
    assert (3, "unearned-verified") in kinds   # stub + Aristotle-verified
    assert (5, "unearned-verified") in kinds   # id carried into "Formally verified"
    assert (7, "unearned-verified") in kinds   # conditional without "conditional"
    assert (9, "banned-phrase") in kinds
    assert (11, "banned-phrase") in kinds
    assert (13, "joules-without-conjecture-label") in kinds
    assert (15, "banned-phrase") in kinds
    assert (17, "banned-phrase") in kinds
    assert (19, "banned-phrase") in kinds   # dissipate energy
    assert (21, "banned-phrase") in kinds   # energetically irrational
    assert main(["--registry", str(REGISTRY_DEFAULT), str(FIXTURES / "bad_README.md")]) == 1


def test_S8_allowed_phrasings_pass():
    assert lint_paths([str(FIXTURES / "good_README.md")], REGISTRY_DEFAULT) == []


@pytest.mark.parametrize(
    "text",
    [
        "T-IB-05 is Aristotle-verified.",            # unknown id never earns "verified"
        "| T-IB-04 | Composability | ✅ verified |",  # table row
        '"description": "Implements T-IB-02 — Aristotle-verified."',
        "Backing theorems (Aristotle-verified Lean 4):\n    T-IB-01..07.",  # wrapped docstring
    ],
)
def test_S8_catches_variants(text):
    assert lint_text(text, "x", STATUSES)


def test_S8_repository_copy_is_clean():
    """The build fails if any public surface in this repository overclaims."""
    v = lint_paths([str(REPO)], REGISTRY_DEFAULT)
    assert v == [], "\n".join(f"{p}:{n}: {k}: {d}" for p, n, k, d in v)


def test_canon_refs_are_pinned_to_their_commit():
    import re
    for c in claims.load_registry()["claims"]:
        if c["canon_commit"] is not None:
            assert re.fullmatch(r"[0-9a-f]{40}", c["canon_commit"]), c["id"]
            assert c["lean_ref"] and c["canon_commit"] in c["lean_ref"], c["id"]
            assert c["lean_ref"].startswith("https://github.com/jdhart81/viridis-canon/blob/")
    by = claims.claims_by_id()
    assert by["IB-L1"]["canon_commit"] and "Current.lean#L386" in by["IB-L1"]["lean_ref"]
    assert by["SHANNON-COUNT"]["status"] == "derived" and by["SHANNON-COUNT"]["lean_ref"] is None
