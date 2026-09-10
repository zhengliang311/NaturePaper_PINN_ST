# M-Core v0.2 Phase 1 roster and primitive implementation audit

## Scope and decision

This is a non-submission reproducibility record for the synthetic urban road
traffic network study. It contains internal implementation language and must
not be copied into the manuscript or Supplementary Information.

Status: `ROSTER_AND_STANDALONE_PRIMITIVES_IMPLEMENTED_EXECUTION_HELD`.

The result-neutral Phase 1 design roster, the fixed-union signal projection
primitive and the explicit external-source queue/independent augmented mass
account are implemented. No M-Core v0.2 road-traffic simulation was run. These
components do not authorize execution because the fixed union road-network
model, queued network runner, initial-state directions, compound output layouts
and execution bindings remain incomplete.

## Result-neutral roster bundle

The byte-bound human-readable configuration is
`configs/mechanisms/m_core_phase1_roster_development_v0.2.json`, with SHA-256
`b3a43a0ef778c9d7c90d738a5e2df5808097b850e8b04817f9ec64b8aaa25d23`.
Its canonicalization declaration explicitly applies to emitted manifest and
JSONL records, not to the presentation layout of the configuration itself.

The formal six-file bundle is under
`reports/verification/m_core_phase1_roster_v02`. Its manifest self-hash is
`ad09d5cf44f8265d8055b7478e09e0770b82022fefde1ea987ca91ff92dc3307` and
its record-list bundle hash is
`6dad6f8be9ef2ae9e65a8ecb86be3e5ce1c5b43828626cd9e5bc74c2f24f230d`.
The emitted tables are:

| Artifact | Rows | Bytes | SHA-256 |
| --- | ---: | ---: | --- |
| `logical_rows.jsonl` | 1,272 | 1,949,550 | `c52049255b72669ad3137d0ef5df28bc3097c3723246349db2ba59dad6f6be9e` |
| `canonical_scenarios.jsonl` | 954 | 1,338,876 | `c28ddfb8448110d287a2a80ec16b772fa5b6e9b0f7fd4ff30a1cefaea9d1d72d` |
| `execution_rows.jsonl` | 2,983 | 5,604,554 | `3992d66f7a73081620db817a494000fbeaebf52950b7a5411dcacee8eb583996` |
| `measurement_definitions.jsonl` | 192 | 110,125 | `4ef4998e4dc09484a9ca3477f3eea3e51464f0867794e16f187c48c498eab7bf` |
| `primary_template.jsonl` | 2,983 | 5,627,613 | `033a326aebfbb0477b9d9c26d37b341dc4563a165817522c456dcdaac846922e` |

The 1,272 logical rows contain exactly 120 zero-dose/amplitude degenerate
aliases, 216 positive losses assigned to a zero-baseline movement and therefore
marked not applicable, and 936 unresolved positive perturbations. Degenerate
rows point to separate canonical zero parents; not-applicable rows have no
canonical execution parent; every unresolved logical row has one canonical
scenario. Zero dose has precedence over the dormant-movement rule.

The 954 canonical matched scenarios generate 2,862 G0--G2 execution units. A
full SHA-256 ranking of
`MCORE02|PHASE1|G3|<canonical_scenario_id>`, with ASCII scenario ID as the
collision tie-break, selects ranks 1--95 for G3. Twenty-six legacy G0 rows are
retained as descriptive confounded contexts. The exact execution count is
therefore 2,983. The 192 measurement definitions form the declared
`4 x 3 x 4 x 4` cross-product, and the full prospective result-key count is
`2,983 x 192 = 572,736`.

Every execution and primary-template row is unresolved, unauthorized and
unbound to implementation, source archive, host, runtime, thread environment,
shard, repeat or attempt. Grid levels, epsilon levels, runtime repeats and
measurement definitions are not labelled as scientific samples and cannot be
pooled as replicates.

## Fixed-union signal projection primitive

`src/cascade_pinn/physics/matched_signal_projection.py` freezes a single ordered
union movement roster, phase membership and action-coordinate roster. Return
and bypass movements must share their incoming road link, phase-membership
signature and one action-budget coordinate that no other movement uses. OFF
requires a dormant return and active bypass; ON requires the reverse. The
paired branch turning fraction and nominal capacity must be exactly conserved,
while all other movement parameters are unchanged.

Only movements with positive turning fraction and positive nominal
alpha-conditioned capacity receive an action grant. Dormant union coordinates
remain exact `+0.0` and cannot acquire another movement's factor through
broadcasting. Nominal projection is deliberately separated from later
time-varying event capacity, so full closure of an active return movement can
remove the effective cycle without changing the nominal topology identity.

Scientific numeric inputs accept only built-in Python integer/float or exact
official NumPy real scalar types. Booleans, text, bytes, decimal objects,
arbitrary conversion objects and NumPy scalar subclasses are rejected before
conversion. This prevents configuration text or user-defined conversion code
from silently changing the numerical roster.

## External queue and augmented mass primitive

`src/cascade_pinn/physics/external_queue.py` implements, for explicitly ordered
source and conserved-class axes,

`available[t] = Q[t] / dt + arrival[t]`,

`0 <= admitted[t] <= available[t]`, and

`Q[t+1] = dt * (available[t] - admitted[t])`.

The last expression is the canonical nonnegative full-drain update. The module
also retains its binary64 difference from the algebraically equivalent direct
recurrence and fails if that difference exceeds its local rounding envelope.
Arrays are binary64, shape-strict, non-broadcasting, immutable snapshots.

Source, class and sink rosters must be exact, nonempty tuples of unique trimmed
strings. Their order, every retained history and the nested external-queue
binding digest enter the augmented-ledger binding. Consequently an axis swap or
an aggregate-equivalent source/class substitution cannot preserve a valid
ledger identity.

The independent account reconstructs

`Delta(network mass + external queue) - dt * arrivals + dt * sink discharge`

from retained histories. It exposes residuals without defining its own pass
tolerance. It reports terminal queue, admitted/discharged mass, external-queue
area, internal network time spent and their finite-horizon sum. It always keeps
`total_delay_identified=false`; a positive terminal queue is explicitly right
censored, and even a zero terminal queue is not relabelled as total delay
without OD clearance and a frozen free-flow counterfactual.

## Verification completed

The primary process independently ran the two roster test files, both primitive
test files and the complete traffic-physics test directory: 445 tests passed on
2026-09-10. Ruff checks and format checks passed for all new or changed source,
script and test files. The formal roster validator independently reconstructed
the expected bundle from the byte-bound configuration and matched every file
byte-for-byte.

The negative tests include rehashed semantic tampering, G3 boundary tampering,
duplicate JSON keys, noncanonical JSONL, overwrite attempts, implicit numeric
coercion, hostile scalar conversion, non-tuple or reordered identities, forged
digests, aggregate-equivalent queue substitution, recovered-array write
attempts and exact full-drain boundary cases.

## Remaining blockers before server execution

Two integration gaps are controlling:

1. The current integrated signal runner requires signal identity to equal the
   positive-turning support and therefore cannot itself preserve a fixed union
   identity containing a dormant return or bypass movement. A union-aware
   execution adapter must consume the validated projection without deleting
   the dormant road movement.
2. The external-queue primitive is not yet coupled step by step to the road
   network. The queued runner must expose `Q/dt + arrival` as source demand,
   bind realized source inflow back to admitted flow and then update the queue.
   A post-hoc queue reconstruction would not release backlog and is forbidden.

Phase 1 will use a single source and one aggregate conserved vehicle class
unless an explicit class allocation inside the single-commodity CTM is defined.
Multiple classes must not be inferred from the standalone primitive.

Execution also remains held until the union network's numerical geometry and
turning/capacity tensors, all base states and feasible initial directions, the
four output-coordinate layouts, result-blind balanced shards/cross-runtime
sentinels, immutable source archive, attempt-preserving receiver and complete
host/runtime bindings are implemented and pass independent review.

Nothing in this record establishes an empirical effect, a causal feedback-cycle
effect, field signal-control effectiveness or Nature-family publication
readiness.
