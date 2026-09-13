# USDOT ITS DataHub request draft — Tampa Connected Vehicle Pilot

Prepared: 13 September 2026
Status: ready for contact details; not submitted

## Request-form text

**Dataset requested**
Tampa Connected Vehicle Pilot full dataset, including co-temporal Basic Safety Message
(BSM), Traveler Information Message (TIM), Signal Phase and Timing (SPaT), and MAP
message records. If the form lists these as separate datasets, submit the same use case
for each family and ask the administrator to preserve their common time and identifier
relationships.

**Contact name**
`[CONTACT NAME]`

**Contact email**
`[CONTACT EMAIL]`

**Organization**
`[UNIVERSITY OR RESEARCH ORGANIZATION]`

**Use case**

> We study how abrupt, localized reductions in urban road capacity propagate through
> finite road storage, junction receiving constraints, queue spillback and signalized
> movements. We request co-temporal Tampa Connected Vehicle Pilot BSM, TIM, SPaT and
> MAP data to develop and validate a leakage-safe reconstruction of traffic state,
> signal operation and disruption evolution before, during and after operational road
> incidents. The public samples are useful for schema development but occur in
> incompatible observation windows and do not provide the MAP and operational-event
> evidence needed for a linked analysis. We will report only scientifically necessary
> aggregate results and will follow the applicable attribution, reuse and access terms.

Official request form: <https://its.dot.gov/data/data-request/>
Programme contact: <data.itsjpo@dot.gov>

## Follow-up technical request

**Suggested subject:** Tampa CV Pilot co-temporal message and operational-event data request

Dear ITS DataHub team,

Thank you for providing the Connected Vehicle Pilot data resources. We reviewed the
public Tampa samples (`nm7w-nvbm`, `in46-gmir`, and `xn7c-yu2n`). They establish the
individual BSM, TIM and SPaT schemas, but the samples do not share one observation
window or a common set of roadside-unit identifiers, and we did not identify a public
Tampa MAP-message sample. We therefore request the smallest complete, synchronized
Tampa data release that can support a road-network-resolved analysis.

Could the release or accompanying documentation include the following, where available?

1. Co-temporal BSM, TIM, SPaT and MAP messages, with stable links among RSU,
   intersection, approach, lane, connection and signal-group identifiers.
2. The complete RSU–intersection–MAP crosswalk and effective dates for roadway,
   lane-to-lane movement and signal-controller configuration changes.
3. Message creation, signing, transmission, receipt and archive-ingestion timestamps,
   including the time zone, clock source, synchronization accuracy and revision history.
4. A complete operational-event inventory for the same spatial and temporal coverage,
   including first report, location and direction, affected lanes, closure or capacity
   restriction, updates, actual lane reopening or clearance, and the source of each field.
5. Co-temporal traffic-state or operational-performance observations collected by the
   pilot, such as detector, travel-time, queue, Bluetooth, incident-log or HART records,
   together with missingness, quality-control and outage indicators.
6. SPaT/MAP alignment documentation, message dictionaries, units and sentinel values,
   processing or sanitization descriptions, known coverage limitations and identifier
   rotation rules.
7. The licence and attribution terms for the full release, whether derived aggregate
   source data may be published, and how journal reviewers or independent scientific
   assessors may verify results when row-level data cannot be redistributed.

To minimize transfer and storage, we would welcome a staged release: first a coverage
matrix and field dictionary; then one synchronized continuous slice sufficient to verify
identifiers, clocks and parsers; and only then the scientifically eligible periods. Bulk
row-level payloads can remain on the designated compute server, with only aggregate
analysis outputs transferred to the manuscript workspace.

Please also clarify whether the downloadable archive is the sanitized non-tabular release
described by the programme page, whether any less-processed research-access version is
available, and whether incident and road-closure information collected during the Tampa
evaluation can be linked to the connected-vehicle messages.

Sincerely,
`[CONTACT NAME]`
`[TITLE / DEPARTMENT]`
`[ORGANIZATION]`

## Before submission

Replace the four identity placeholders and select the exact Tampa dataset entries offered
by the live form. Do not add claims about data coverage, access rights or event validity
that the administrator has not confirmed in writing.
