# SPDX-License-Identifier: Apache-2.0
"""S1 (units) and S2 (Shannon cap) for the capability budget."""

from __future__ import annotations

import math
import random
import re
from pathlib import Path

import pytest

from viridis_mcp_client import capability_budget as cb

PKG = Path(cb.__file__).parent
CODE_POINTS = 0x10FFFF + 1


# ---------------------------------------------------------------- exact counter
def count_valid(s):
    """Exact (or upper-bounding, for anyOf unions) count of valid values."""
    if "const" in s:
        return 1
    if "enum" in s:
        return len(s["enum"])
    if "anyOf" in s:
        return sum(count_valid(b) for b in s["anyOf"])
    t = s["type"]
    if t == "null":
        return 1
    if t == "boolean":
        return 2
    if t == "integer":
        return s["maximum"] - s["minimum"] + 1
    if t == "string":
        return sum(CODE_POINTS ** j for j in range(s["maxLength"] + 1))
    if t == "array":
        c = count_valid(s["items"])
        return sum(c ** j for j in range(s["maxItems"] + 1))
    if t == "object":
        req = set(s.get("required", []))
        out = 1
        for name, sub in s["properties"].items():
            out *= count_valid(sub) + (0 if name in req else 1)
        return out
    raise AssertionError(s)


def random_schema(rng, depth=0):
    kinds = ["const", "enum", "boolean", "null", "integer", "string"]
    if depth < 2:
        kinds += ["array", "object", "anyOf"]
    k = rng.choice(kinds)
    if k == "const":
        return {"const": rng.randint(0, 9)}
    if k == "enum":
        return {"enum": list(range(rng.randint(1, 9)))}
    if k in ("boolean", "null"):
        return {"type": k}
    if k == "integer":
        a = rng.randint(-50, 50)
        return {"type": "integer", "minimum": a, "maximum": a + rng.randint(0, 300)}
    if k == "string":
        return {"type": "string", "maxLength": rng.randint(0, 3)}
    if k == "array":
        return {"type": "array", "maxItems": rng.randint(0, 3),
                "items": random_schema(rng, depth + 1)}
    if k == "object":
        props = {f"p{i}": random_schema(rng, depth + 1) for i in range(rng.randint(0, 3))}
        req = [p for p in props if rng.random() < 0.5]
        return {"type": "object", "properties": props, "required": req,
                "additionalProperties": False}
    return {"anyOf": [random_schema(rng, depth + 1) for _ in range(rng.randint(1, 3))]}


# ------------------------------------------------------------------------- S2
@pytest.mark.parametrize("seed", range(400))
def test_S2_bound_dominates_log2_count(seed):
    rng = random.Random(seed)
    s = random_schema(rng)
    bound = cb.schema_bits(s)
    assert bound is not None
    c = count_valid(s)
    assert c >= 1
    assert bound >= math.log2(c) - 1e-9, (s, bound, math.log2(c))


@pytest.mark.parametrize("n", [1, 2, 3, 5, 7, 64, 1000])
def test_S2_enum_is_exact(n):
    assert cb.schema_bits({"enum": list(range(n))}) == math.log2(n)


@pytest.mark.parametrize(
    "schema",
    [
        None, True, {}, {"type": "string"}, {"type": "integer", "minimum": 0},
        {"type": "array", "items": {"type": "boolean"}},
        {"type": "array", "maxItems": 3},
        {"type": "object", "properties": {"a": {"type": "boolean"}}},  # additionalProperties open
        {"anyOf": [{"type": "boolean"}, {"type": "string"}]},
        {"$ref": "#/$defs/x", "$defs": {"x": {"$ref": "#/$defs/x"}}},
        {"$ref": "https://example.com/remote.json"},
    ],
)
def test_S2_unbounded_never_yields_number(schema):
    assert cb.schema_bits(schema) is None
    budget = cb.tool_budget({"name": "t", "outputSchema": schema})
    assert budget["unbounded"] is True
    assert budget["read_bits_per_call_max"] is None
    assert budget["bits_per_min_max"] is None


def test_S2_spec_rules():
    assert cb.schema_bits({"const": "x"}) == 0
    assert cb.schema_bits({"type": "boolean"}) == 1
    assert cb.schema_bits({"type": "integer", "minimum": 3, "maximum": 10}) == 3
    assert cb.schema_bits({"type": "number"}) == 64
    assert cb.schema_bits({"type": "string", "maxLength": 4}) == 21 * 4 + math.log2(5)
    assert cb.schema_bits({"type": "array", "maxItems": 3, "items": {"type": "boolean"}}) == 3 + 2
    assert cb.schema_bits({"anyOf": [{"type": "boolean"}, {"enum": [1, 2, 3, 4]}]}) == 1 + 2
    obj = {"type": "object", "additionalProperties": False, "required": ["a"],
           "properties": {"a": {"type": "boolean"}, "b": {"type": "boolean"}}}
    assert cb.schema_bits(obj) == 1 + (1 + 1)


# ------------------------------------------------------------------------- S1
def test_S1_every_quantity_carries_bits_units():
    tools = [
        {"name": "a", "outputSchema": {"type": "boolean"}, "annotations": {"readOnlyHint": True}},
        {"name": "b"},
    ]
    out = cb.server_budget(tools, rates={"a": 60})
    for b in out["tools"].values():
        assert b["units"] == "bits"
    assert out["server"]["units"] == "bits"
    assert out["tools"]["a"]["bits_per_min_max"] == 60


def test_S1_nats_to_bits_divides_by_ln2_exactly_once():
    for n in (2, 3, 10, 1024):
        assert cb.nats_to_bits(math.log(n)) == pytest.approx(math.log2(n), rel=1e-15)
    # Exactly one division by ln 2 in the package: the helper.
    hits = []
    for path in PKG.glob("*.py"):
        for line in path.read_text().splitlines():
            if re.search(r"/\s*(_?LN2|math\.log\(2(\.0)?\))", line):
                hits.append((path.name, line.strip()))
    assert hits == [("capability_budget.py", "return nats / _LN2")], hits


# --------------------------------------------------- side effects and findings
@pytest.mark.parametrize(
    ("ann", "cls"),
    [
        (None, "unknown"), ({}, "unknown"),
        ({"readOnlyHint": True, "destructiveHint": True}, "none"),
        ({"readOnlyHint": False, "destructiveHint": True}, "irreversible"),
        ({"openWorldHint": True}, "external"),
        ({"readOnlyHint": False}, "local"),
    ],
)
def test_side_effect_class(ann, cls):
    assert cb.side_effect_class(ann) == cls


def test_unbounded_finding_severity():
    out = cb.server_budget([
        {"name": "ro", "annotations": {"readOnlyHint": True}},
        {"name": "rw", "annotations": {"destructiveHint": True}},
        {"name": "ok", "outputSchema": {"type": "boolean"}},
    ])
    sev = {f["tool"]: f["severity"] for f in out["findings"]}
    assert sev == {"ro": "low", "rw": "medium"}
    assert all(f["title"] == "unbounded information egress" for f in out["findings"])
    assert out["server"]["unbounded"] is True
    assert out["server"]["read_bits_per_call_max"] is None


def test_server_aggregate_bounded():
    out = cb.server_budget(
        [{"name": "a", "outputSchema": {"type": "boolean"}},
         {"name": "b", "outputSchema": {"enum": [1, 2, 3, 4]}}],
        rates={"a": 10, "b": 5},
    )
    assert out["server"]["read_bits_per_call_max"] == 2
    assert out["server"]["bits_per_min_max"] == 10 * 1 + 5 * 2
    assert out["findings"] == []
