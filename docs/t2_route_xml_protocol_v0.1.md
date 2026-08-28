# T2 v0.5 canonical SUMO route XML protocol v0.1

- Date: 2026-08-27
- Document status: `DRAFT_NOT_RUN`
- Traffic-run decision: `HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN`
- DB-SV01: `NOT_RUN`

## 1. Scope and non-authorization

This protocol defines a deterministic route XML projection for the T2 road
transportation network. Here, “network” means only the road traffic network; it
does not mean a computer network.

The implementation is pure Python. It does not import or call SUMO, TraCI,
`sumolib`, `netconvert`, `duarouter`, or `simulationStep`. The emitted XML is a
production-format development input for later server micro-gates. Rendering or
reverification does not authorize a SUMO run and does not change any
`DRAFT`, `HOLD`, or `NOT_RUN` status.

## 2. Frozen authority

Every public renderer and parser entry accepts the original canonical demand
artifact as exact `bytes`. It does not accept or trust an in-memory
`VerifiedDemandRouteBundle` object. At the point of consumption it invokes the
demand v0.5 bytes-only verifier, which completely regenerates the candidate
under these module literals:

- Demand/behaviour contract artifact SHA-256:
  `e53b81fe2d5ad0558066e86febae50a0e332d834ec310379a2656237541d36b6`
- Structural contract artifact SHA-256:
  `e717f076bada5bd79095ee0b63cdc6c41eadcc5e415dbcc98391e91ee73c0ca0`

A self-hashed alteration of the demand artifact is rejected even if its JSON
syntax and self-excluding digest are internally consistent.

## 3. Exact XML document

The document contains, in order:

1. The exact declaration `<?xml version="1.0" encoding="UTF-8"?>`.
2. One attribute-free `<routes>` root.
3. One self-closing `<vType>` element.
4. Exactly eight self-closing `<route>` elements sorted by `route_id`.
5. Exactly 1,500 `NOMINAL` or 2,000 `HIGH` self-closing `<vehicle>` elements.
6. One `</routes>` closing tag.

Every element is indented by four ASCII spaces. The document uses UTF-8 without
a BOM, LF only, and exactly one terminal LF. It is ASCII-subset UTF-8 for the
frozen T2 identifiers and values.

### 3.1 vType attribute mapping and order

All explicitly frozen vehicle-type attributes are emitted. Their XML names and
source fields, in order, are:

1. `id` <- `type_id`
2. `vClass` <- `vClass`
3. `carFollowModel` <- `carFollowModel`
4. `length` <- `length_m_decimal`
5. `minGap` <- `minGap_m_decimal`
6. `maxSpeed` <- `maxSpeed_mps_decimal`
7. `accel` <- `accel_mps2_decimal`
8. `decel` <- `decel_mps2_decimal`
9. `emergencyDecel` <- `emergencyDecel_mps2_decimal`
10. `tau` <- `tau_seconds_decimal`
11. `sigma` <- `sigma_decimal`
12. `speedFactor` <- `speedFactor_decimal`
13. `speedDev` <- `speedDev_decimal`

Every numeric vType value remains its exact two-decimal contract string. No
SUMO default is silently substituted by this projection.

### 3.2 Route order and attributes

Each route has exactly two ordered attributes: `id`, then `edges`. The eight
route IDs are:

```text
LL_DIRECT
LL_VIA_UPPER
LU_VIA_X1
LU_VIA_X2
UL_VIA_X1
UL_VIA_X2
UU_DIRECT
UU_VIA_LOWER
```

The `edges` value is the frozen `edge_ids` array joined by one ASCII space.

### 3.3 Vehicle order and attributes

Vehicles retain the demand bundle canonical order:

```text
(depart_step, source_order, source_ordinal)
```

Each vehicle has exactly these attributes, in order:

```text
id type route depart departLane departPos departSpeed
arrivalLane arrivalPos arrivalSpeed
```

`type` is the explicit `vehicle_type_id`; `route` is the explicit
`initial_route_id`; and `depart` is the exact one-decimal
`depart_time_seconds_decimal`. The renderer independently checks
`depart_time_ms == depart_step * 500` and regenerates the one-decimal text from
integer milliseconds. All six departure/arrival policy attributes are present
on every vehicle.

### 3.4 Attribute escaping

Before rendering an attribute, the implementation requires a nonempty NFC,
control-free ASCII string with at most 256 characters. It then applies this
fixed escape mapping:

```text
&  -> &amp;
<  -> &lt;
>  -> &gt;
"  -> &quot;
'  -> &apos;
```

## 4. Renderer algorithm

`render_route_xml_v05(demand_artifact_bytes)` performs:

1. Exact-byte type and size checks.
2. Fixed-authority demand artifact regeneration at the entry boundary.
3. Projection checks for one vehicle type, eight ordered routes, the exact
   profile count, canonical vehicle order, and route/type consistency.
4. Manual fixed-order serialization without a general-purpose XML writer.
5. SHA-256 calculation over the complete XML bytes.
6. Comparison with the profile/seed frozen XML known answer.
7. Return of `RouteXMLArtifact`, whose execution authorization is always false.

The artifact exposes the XML bytes, XML SHA-256, source demand bundle SHA-256,
profile, seed, and vehicle count. Its governance properties remain `HOLD` and
`NOT_RUN`.

## 5. Independent strict parser

`parse_and_reverify_route_xml_v05(route_xml_bytes, demand_artifact_bytes)` does
not call the renderer. It:

1. Regenerates the demand artifact again from its original bytes.
2. Parses XML with ordered Expat attribute events.
3. Checks every root, vType, route, and vehicle event against the regenerated
   bundle, including element order and attribute order.
4. Reconstructs canonical XML through a parser-specific escaping and
   serialization path and requires exact equality with the supplied bytes.
5. Requires the resulting SHA-256 to equal the frozen profile/seed known answer.
6. Returns a non-authorizing `RouteXMLReverificationRecord`.

The parser rejects duplicate, extra, or missing elements and attributes; wrong
route, departure, type, or departure/arrival policy values; wrong route or
vehicle order; noncanonical whitespace, declarations, entity spellings, or
self-closing syntax; BOM, CRLF, invalid UTF-8, and missing terminal LF.

DTD declarations, custom entities, CDATA, comments, processing instructions,
external entity references, XInclude elements, and unexpected character data
are forbidden. The exact root/child grammar also excludes namespace-based
extensions.

## 6. Resource limits

Limits apply before or during parsing:

- Demand artifact bytes: at most 1,500,000.
- Route XML bytes: at most 1,000,000.
- XML depth: at most 2 (`routes` then one child).
- XML start elements: at most 2,010.
- Attributes per element: at most 16.
- Characters per attribute name or value: at most 256.
- Total attribute characters: at most 1,000,000.
- Routes: exactly 8.
- Vehicles: at most 2,000 and exactly the profile count.

All parser, resource, canonicality, and semantic failures are surfaced as
`RouteXMLV05Error`.

## 7. Frozen XML SHA-256 known answers

These literals cover all twelve contract-authorized profile/seed combinations:

```text
NOMINAL 26082701 1cdb62ab51b75f3e93f9f99f935c4078b70a209a6cbd469221f6fd1572ce9447
NOMINAL 26082702 f7d665f03655ee5cadd5df8bf9f038fbc974b664ddddc160c546c91abd169915
NOMINAL 26082811 a2a886afde00ce987fbcec6b4d63c870e043ff94b3271f8b359924072c614281
NOMINAL 26082812 dbd7ee66d530a355b2cb3c8239c1ae9b57d40223faa763a85cf31c1f669c61ce
NOMINAL 26082813 d86cecd5d3454dc90f85ee799aeebaf04bfbf1ab8aa907c01de496d02a7f96e3
NOMINAL 26082814 103d90d4033f0b4bea6ffdff1333e77079b56f3edda204e473a7eb43d11d3364
NOMINAL 26082815 b93557e30d7a83f03d71510549f0b143bbe7132b637d78d36296cbfdb60de089
HIGH    26082811 83277fe40b05549f88259723819b4f39175adb47912038f1594efb4ebfa02f7d
HIGH    26082812 b64895136d45226aa713dbd67ec539a0bf242741a5d85f4a1dd586e30b825c91
HIGH    26082813 68826dcd6e3f2a53c5e9f8e4fdb6062aa52c6f37ab16169ab36f082b30c70a83
HIGH    26082814 beb6947762136120ad81731e509e9ecfabb2aa77443c19e4385951a66218ef89
HIGH    26082815 00a211613002dc73be3b32d0d3dc593ef214558c3f59828f5647439edffe9477
```

Representative independent vehicle-line SHA-256 known answers include the
terminal LF of the line:

```text
NOMINAL first  3c43f5c2357a8e33838a6d3dfeb9bda5529f4484eab16c099178096c6ff96b7a
NOMINAL middle 8997fc8963b374b94015c692b5b434e117b0ac1e6c6824cadd110702da74d6b1
NOMINAL last   ee880e91fcdb4526810de66903b3b482982abd9da54416e112e40b18c17b1e30
HIGH first     35bd5b1aba91373fb9672dc83e5189bedae0b6f2ff1392bb5d71a74e10dbddad
HIGH middle    d25b61b0186ef8c59b55666e3fa2e08e747b1d4b3b8082351172f50038c945d0
HIGH last      c9db169eb61cee85eea79774c5583bb716ff7bb27fc29c64713007c62b928bd1
```

## 8. Reverification record

The record schema is `T2-ROUTE-XML-REVERIFICATION-v0.1.0`. It carries both
artifact hashes, profile, seed, counts, fixed authority hashes, canonical-byte
and bundle-regeneration matches, and the following governance values:

```text
status: REVERIFIED_NON_AUTHORIZING
authorizes_sumo_execution: false
gate_decision: HOLD_BEFORE_ANY_SUMO_TRAFFIC_RUN
execution_status: NOT_RUN
db_sv01_status: NOT_RUN
```

Its canonical JSON representation uses sorted keys, UTF-8, compact separators,
and one terminal LF.

## 9. Evidence and residual gates

The pure reference suite covers all twelve XML hashes, six vehicle-line known
answers, complete counts and attribute order, independent parser operation,
self-hashed demand forgery, wrong bundle pairing, semantic and canonical XML
forgeries, prohibited XML features, and all declared resource limits.

This evidence establishes deterministic projection and strict Python-side
reverification only. DB-SV01 must run 24 independent zero-step sessions on the
authorized servers: two frozen SUMO environments times all twelve frozen
profile-seed route XML artifacts. Canary sessions are not formal evidence. Each
formal session must preload the complete route file with `--route-steps 0` and
`--ignore-route-errors false`, connect through TraCI, perform every observation
before the first `simulationStep`, preserve exact time zero, and retain an empty
active-vehicle set.

Every formal SUMO process must also exit with code zero and emit exactly zero
stderr bytes. Any warning, deprecation notice, route warning, error, fatal
diagnostic, whitespace, or other nonempty stderr is a formal session failure;
the collector retains the exact diagnostic bytes rather than reducing them to
an error/fatal keyword test. The expected `passenger_v1` ID must occur exactly
once in the observed vehicle-type ID list, and the verifier recomputes that
count from the retained list. Additional unique built-in IDs such as
`DEFAULT_VEHTYPE` do not violate this scoped criterion, while a duplicate of
any ID remains invalid.

Direct exact readback is limited to APIs documented in both frozen versions:
membership of `passenger_v1` and its `vClass`; its numeric length, minGap,
maxSpeed, accel, decel, emergencyDecel, tau, sigma, speedFactor, and speedDev;
the exact eight-route ID set and each ordered edge sequence; and the complete
loaded-vehicle ID set. Numeric comparisons use the finite IEEE-754 binary64 bit
pattern obtained by parsing the frozen decimal, not the original XML lexeme.
Unordered ID collections require exact set equality, exact cardinality, and no
duplicates; route edges require exact order and membership.

`carFollowModel`, numeric XML lexemes, and every vehicle-level type, route,
depart, departLane, departPos, departSpeed, arrivalLane, arrivalPos, and
arrivalSpeed value are source-byte-bound plus SUMO-native-load evidence only.
They are not direct zero-step TraCI readback claims. Generic-parameter shadow
fields, undocumented getters, and active-vehicle getters applied to future
loaded vehicles are prohibited evidence surrogates. Any session mismatch fails
the complete formal batch and keeps DB-SV01 `NOT_RUN`.

This protocol also does not establish route completion, insertion timing,
traffic dynamics, or any campaign result. Therefore DB-SV01, all other SUMO
micro-gates, smoke, and campaign execution remain `NOT_RUN`, and the
traffic-run decision remains `HOLD`.
