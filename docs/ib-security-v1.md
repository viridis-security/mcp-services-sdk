# Intelligence Bound security v1: metered information egress

Measured bounds use Shannon information and a random-oracle hash-search model. The Intelligence Bound is a conjecture; theorem statuses are listed in [`ib_claims.json`](../sdk/python/viridis_mcp_client/ib_claims.json).

| Quantity | Unit | Basis | Status |
|---|---|---|---|
| Information a tool can emit per call | bits | Shannon counting bound (SHANNON-COUNT) | derived |
| Information per minute at a declared call rate | bits | IB Lemma 1, data-processing bound İ ≤ ρ·B (IB-L1) | derived (Lean, viridis-canon) |
| Cost of one accepted call | expected SHA-256 hashes, `2^d` | random-oracle model | classical model, not Lean |
| Energy estimate (optional) | joules (Intelligence Bound conjecture) | Intelligence Bound conjecture | conjecture; never used for gating |

## Claims registry

`sdk/python/viridis_mcp_client/ib_claims.json` holds one entry per claim id: `id`, `title`, `status` (`derived | conditional | classical-model | stub | conjecture | derived-negative`), `premises`, `lean_ref` (null when there is no public path) and `canon_commit`. Code reads statuses through `viridis_mcp_client.claims`, and receipts copy the registry into `backed_by` at signing. `claims-lint` (`python -m viridis_mcp_client.claims_lint .`, also the `viridis-claims-lint` script) fails CI when copy outruns the registry.

## Capability budget (`viridis_mcp_client.capability_budget`)

Per tool: `{read_bits_per_call_max, unbounded, side_effect_class, declared_rate_per_min, bits_per_min_max, units: "bits"}`, plus a server aggregate.

| outputSchema | bits per call |
|---|---|
| `const` / `null` | 0 |
| `boolean` | 1 |
| `enum` of n | log2 n |
| `integer` in [a, b] | log2(b − a + 1) |
| `number` | 64 |
| `string`, `maxLength` L | 21L + log2(L + 1) |
| `array`, `maxItems` k of item x | kx + log2(k + 1) |
| `object` | sum of properties + 1 per optional property |
| `anyOf` / `oneOf` of m | log2 m + max branch |
| missing or unbounded | `null`, `unbounded: true`, finding "unbounded information egress" (low if read-only, else medium) |

Two choices go beyond the v1 brief and are made for soundness:

- An `object` without `additionalProperties: false` (or with `patternProperties`) is **unbounded**: extra keys make its output set infinite.
- `$ref` resolves only local `#/$defs` / `#/definitions`; recursive or remote refs are unbounded. `allOf` takes the smallest bounded branch.

`side_effect_class` uses explicit annotation values only: `readOnlyHint: true` → `none`, `destructiveHint: true` → `irreversible`, `openWorldHint: true` → `external`, any other annotations → `local`, no annotations → `unknown`. MCP itself defaults `destructiveHint` and `openWorldHint` to true when absent; v1 does not apply those defaults.

MCP has no standard per-tool rate field, so `declared_rate_per_min` is supplied by the caller (`server_budget(tools, rates={...})`); without it `bits_per_min_max` is null.

## Receipt v2 (`viridis_mcp_client.receipt`)

`build_receipt_v2(v1_payload, capability_budget_server=..., maxwell_price_schedule=..., sign=v1_signer)` adds, inside the signed payload: `receipt_version: 2`, `units: "bits"`, the server-level `capability_budget`, `maxwell_price_schedule`, `backed_by` (registry snapshot), `backed_by_registry_sha256`, and `claim_label`. `verify_receipt` checks v2 and routes anything else to the existing v1 verifier unchanged. `public_view` is the only projection the verify page and badge should render: server URL, date, result, receipt id, server-level bit budget and claim label.

`receipt.py` is a generic builder for `{"payload": ..., "signature": ...}` envelopes. The hosted Security Preflight (jdhart81/viridis-agent-fleet, `security-preflight-agent`) uses its own Ed25519 format: the `viridis-security-receipt-v1` receipt stays byte-for-byte unchanged (Agent Market verifies its exact field set), and a separately signed `receipt_v2` carries `receipt_version: 2`, the v1 receipt's SHA-256, units, the server-level budget, the Maxwell price schedule, `backed_by` and the claim label.

## bitsAtRisk

The injection detector's `bitsAtRisk` is the Shannon bound above, computed from an optional `outputSchema` of the protected tool. It is `null` when no schema is supplied or the schema is unbounded, and `0` when the input is below the detector's signal floor.
