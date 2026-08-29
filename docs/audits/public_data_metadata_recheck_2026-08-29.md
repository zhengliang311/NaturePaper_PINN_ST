# Public-data metadata recheck — 2026-08-29

Status: `OFFICIAL_METADATA_ONLY / NO OUTCOME IMPORT / NO CITY ROLE ASSIGNED`

## Purpose

This recheck tests whether the highest-priority public sources can support a
prospective urban-road-network extreme-event evidence chain. It records only
official dataset metadata and documentation. It does not download outcome
records, inspect model performance, select events, assign discovery or
replication cities, or authorize confirmatory analysis.

## Findings

### NYC DOT Traffic Speeds

The official field manual defines `Speed` and `TravelTime` at the TRANSCOM-link
level and defines `DataAsOf` as the last time data was received from the link.
This is useful for reconstructing a link-state observation clock, but it is not
yet a complete issue-time audit trail: the public schema inspected here does
not separately identify source event time, system receipt time, public release
time, revision time, or the time at which a research process first could have
used a record. The same metadata calls `Status` an artifact and says the feed
is updated several times per minute.

Consequently, this stream remains a discovery-feasibility candidate. It cannot
alone establish lane-level supply loss, event onset or clearance, signal phase
and timing, or an independent spillback-cascade endpoint.

### NYPD Motor Vehicle Collisions — Crashes

The official metadata describes each row as a police-reported collision and
provides occurrence date/time and location fields. It also currently states
that the automated update process is temporarily interrupted and that the data
are preliminary and may change when police reports are amended. No public
field in the inspected schema establishes reporting delay, first lawful
availability, lane blockage, capacity-loss magnitude, clearance, recovery, or
signal-control state.

The table can therefore generate candidate event locations and times, but a
collision row is neither capacity-loss truth nor a prospective timestamped
event label. Missing or revised records must be treated as unknown, not as
no-event observations.

### USDOT Connected Vehicle Pilot open data

The official programme page distinguishes BSM, TIM, SPaT and EVENT message
families. It describes the publicly available NYC EVENT records as bundles of
BSM, TIM, MAP and SPaT messages heard immediately before and after an
aftermarket safety device issued a warning. It further states that time and
location are obfuscated and aggregated into day-of-week and time-of-day bins.
The page says larger sanitized non-tabular datasets require a data request.

These records are valuable for message-schema and observation-operator
development, but the warning-centred sampling and obfuscation prevent the
public sample from being treated as exact incident onset/location, complete
event ascertainment, or independent operational cascade truth. Access terms,
coverage, clock alignment and reviewer access must be resolved before any city
role is assigned.

## Decision

The public-only flagship chain remains infeasible. The permitted next step is
a zero-outcome schema/access probe with a frozen field-availability table and
license snapshot. A transport-management-centre partnership or prospectively
logged planned perturbation remains necessary for any claim about real-world
traffic-signal-control resilience or intervention.

## Official sources

- NYC DOT Traffic Speeds dataset and field metadata:
  <https://data.cityofnewyork.us/Transportation/DOT-Traffic-Speeds/i4gi-tjb9>
- NYPD Motor Vehicle Collisions — Crashes metadata:
  <https://data.cityofnewyork.us/api/views/h9gi-nx95>
- USDOT Connected Vehicle Pilot Open Data:
  <https://data.transportation.gov/stories/s/Connected-Vehicle-Pilot-CVP-Open-Data/hr8h-ufhq/>
