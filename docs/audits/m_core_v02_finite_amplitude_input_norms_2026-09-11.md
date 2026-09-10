# M-Core v0.2 finite-amplitude input-norm contract audit

Date: 2026-09-11

Scope: urban road traffic network signal-control software evidence only

Status: `RESULT_NEUTRAL_INPUT_NORM_SOFTWARE_CONTRACT_FORMAL_RESEARCH_HELD`

> Version, qualification, hold, digest and execution-boundary language in this
> record belongs to the non-submission reproducibility archive. It must not be
> copied into the scientific narrative, figures, tables, Methods or
> Supplementary Information.

## Outcome

The first two executable M-Core v0.2 perturbation families now have explicit,
result-neutral finite-amplitude input coordinates. Movement-capacity loss and
initial traffic-state perturbations no longer use the scenario dose label as a
generic denominator. Their values, units, domains, scale operators and
L1/L2/L-infinity definitions are reconstructed from the frozen road-traffic
input context without accepting any simulated response.

Event-location relocation, recovery-profile change and behaviour-parameter
change do not yet have independently executable contrasts. They remain
nonnumeric rather than being assigned arbitrary distances between categorical
identifiers. Consequently, this milestone computes no response ratio,
directional amplification, supremum, causal effect or resilience result and
authorizes no formal research execution.

The machine-readable contract is
`configs/mechanisms/m_core_v02_finite_amplitude_input_norms.json`, with
SHA-256
`64876d9caa8f1b42f1e2b5ab3ef768818c22cf92320d5ec3c30e6a42ea30d18d`.
It byte-binds the Phase-1 roster, base-state, output-coordinate and raw-response
pairing configurations.

## Capacity-loss coordinates

For a capacity-loss dose `epsilon`, event location `l`, recovery profile `r`
and the fixed H4 window `[2, 6]`, two views are retained separately:

- the physical nominal-capacity-loss-rate view multiplies the normalized
  profile norm by the frozen reference movement capacity `C_l`; and
- the dimensionless fractional-capacity-loss view omits `C_l`.

The analytic profile factors are:

| Recovery profile | L1 | L2 | L-infinity |
| --- | ---: | ---: | ---: |
| abrupt | `1/2` | `sqrt(1/2)` | `1` |
| short linear | `5/8` | `sqrt(7/12)` | `1` |
| long linear | `7/8` | `sqrt(19/24)` | `1` |

Thus the physical coordinate is `C_l * epsilon * factor` and the scaled
coordinate is `epsilon * factor`. The physical and scaled records have
different exact types, view identifiers, unit identifiers, floor identifiers,
contrast identifiers and content digests. Signal availability, traffic demand
and endogenous receiving supply are excluded from the input coordinate. The
profile is integrated analytically rather than through solver-grid quadrature,
so changing G0--G3 cannot change the same semantic input norm.

The raw-pair catalog contains 19,980 applicable-or-zero capacity contexts and
5,832 topology-dormant positive-dose contexts. Across two views and three norm
slots, a future complete materialization therefore has 154,872 capacity input
records. This count is a design identity, not a scientific sample size.

## Initial traffic-state coordinates

Initial-state perturbations use one fixed union domain containing all cells on
the five frozen roads. Every road has unit length and unit lane count, jam
density is one, and total fixed-domain jam storage is five. For cellwise
normalized density difference `d_i` and cell jam-storage weight `w_i`, the
coordinates are:

- L1: `sum(w_i * abs(d_i)) / sum(w_i)`;
- L2: `sqrt(sum(w_i * d_i^2) / sum(w_i))`; and
- L-infinity: `max(abs(d_i))`.

This domain is independent of perturbation support, output-coordinate active
sets, event context and solver resolution. The resulting exact dose factors
are:

| Initial-state direction | L1 | L2 | L-infinity |
| --- | ---: | ---: | ---: |
| upstream bump | `0.1` | `1/sqrt(10)` | `1` |
| downstream bump | `0.1` | `1/sqrt(10)` | `1` |
| mass-preserving upstream shift | `0.2` | `1/sqrt(5)` | `1` |
| near-spillback wave packet | `0.1` | `sqrt(3/40)` | `1` |

The mass-preserving direction correctly retains a positive norm although its
signed total-mass change is zero. The pre-existing support-normalized RMS is
retained only as a diagnostic field and cannot replace the fixed-domain L2
input coordinate. A fixed capacity-event context changes record identity but
is excluded from the initial-state norm value. The 9,414 initial-state raw
contexts yield 28,242 future records across the three norm slots.

## Nonapplicable and unavailable states

Four mutually exclusive dispositions are enforced:

- `APPLICABLE`: a mechanically reconstructed positive value above the
  view-specific numerical floor;
- `DEGENERATE`: either the canonical positive-zero logical alias or a positive
  mechanical value at or below that floor, with different reason identifiers;
- `STRUCTURAL_NOT_APPLICABLE`: a positive capacity dose targets a movement that
  is dormant in the selected road topology, so no numerical norm exists; and
- `HELD`: no independent executable contrast and no numerical metric have been
  frozen for the family.

A missing or failed traffic execution is never classified as degenerate. A
positive input remains applicable even if a later output response happens to
be zero. Signed negative zero, non-finite values, negative values and numeric
substitutes for structural or held cases fail validation.

## Admission and substitution resistance

Every public validator first resolves the supplied logical scenario, grid,
partial-FIFO structure and operating point through the fully validated raw-pair
catalog. It then reconstructs the entire expected record and compares exact
types and binary64 values. The expected norm slot is supplied independently by
the caller; held-family validation also requires an independent expected
family slot. This rejects:

- L1/L2/L-infinity slot substitution;
- physical/scaled view substitution;
- source-context or semantic-digest replacement;
- event, recovery, direction, topology, grid, operating-point or restriction
  context replacement; and
- a self-consistent but noncanonical value and recomputed content digest.

The content digest alone is not an admission decision. Only reconstruction
against the canonical raw context is.

## Verification

The focused test file passes 87 tests with warnings treated as errors. It
covers canonical JSON and duplicate-key rejection, byte and upstream digest
drift, mapping-key-order semantics, capacity analytic factors at every event
location and recovery profile, G0--G3 invariance, fixed-domain initial-state
factors, all three base states, all four directions, both event backgrounds,
the smallest and largest positive scheduled doses, zero and dormant cases,
held families, every retained initial context axis and norm-slot substitution,
negative zero, and the absence of response/gain/ratio/supremum APIs.

Ruff lint and format checks, Python bytecode compilation and package-import
checks pass. Two independent read-only reviews reported P0 = 0 and P1 = 0 for
the current per-record public admission boundary. No road-traffic research
simulation was run for this milestone.

The implementation and focused-test SHA-256 identities are:

- implementation:
  `0e57b3c5512e442f027538fc574f6a05824664c5f7715bce21d00e8f44555a7d`;
- focused tests:
  `c3b6986c9be30ef3d527df2563a2daf91f154f79e0146942df21fa20e9ff9c9b`.

## Remaining work before server research execution

Formal execution remains held. The next software/evidence closures are:

1. add batch materialization with an exact, unique expected-slot set and one
   validated-session reuse boundary;
2. define independent positive-dose pairs and common coordinates for event
   location, recovery profile and behaviour perturbations, or retain them as
   explicitly unavailable;
3. implement result-blind balanced sharding and an authenticating,
   no-overwrite, failure-preserving archive receiver;
4. freeze cross-runtime numerical-equivalence tolerances using a separately
   labelled non-scientific calibration exercise; and
5. add a nonzero PRE_EVENT source-queue fixture and independent replay of the
   complete raw-response path.

Only after these boundaries pass may committed server archives be prepared for
the predeclared exploratory traffic experiments. Real-world observation,
independent-city generalization, prospective prediction and safe-intervention
evidence remain separate requirements for any Nature-family claim.
