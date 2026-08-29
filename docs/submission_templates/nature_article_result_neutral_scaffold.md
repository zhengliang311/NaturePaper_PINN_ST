# Nature Article result-neutral writing scaffold

> Preparation scaffold — do not submit. Every bracketed field requires completion
> and checking by the named authors. Remove all bracketed fields and all
> instructional text before submission. This scaffold contains no scientific
> findings and must not be used to imply an effect, generality, safety, or
> publication outcome.

## Title

`[TITLE — no more than 75 characters including spaces; describe the urban road-traffic phenomenon without abbreviations or an outcome claim]`

## Authors and affiliations

`[AUTHOR NAMES — populate only from the completed author metadata file]`

`[AFFILIATIONS AND PRESENT ADDRESSES]`

`[CORRESPONDING AUTHOR NAME AND CONTACT]`

## Referenced summary paragraph

Target length: approximately 200 words. The completed paragraph should be
understandable to readers outside transportation science and computational
modelling.

1. `[CONTEXT — establish why abrupt local road-capacity loss and upstream queue spillback matter for urban mobility and traffic-signal-control resilience.]`
2. `[KNOWLEDGE GAP — identify what is not known about prospective cascade prognosis, physical observability, or safe intervention.]`
3. `[SCIENTIFIC QUESTION — state the question about localized supply loss, finite road storage, signal-controlled junctions, and cascading spillback.]`
4. `[STUDY DESIGN — identify the event population, observation setting, road-traffic model families, independent outcome measurements, and cross-city evaluation.]`
5. `[EVIDENCE — insert only author-checked effect estimates and uncertainty intervals after the corresponding analyses exist.]`
6. `[INTERPRETATION — state only the implication supported by the observed cities, event population, information regime, and intervention setting.]`

Do not introduce a numerical finding, comparative claim, causal statement, or
safety statement until the corresponding evidence is available and checked.

## Main text

### Abrupt supply loss and cascading spillback in urban traffic networks

`[OPENING — explain the broad transportation problem, the role of finite road storage and signal-controlled junctions, and the consequences of delayed or unsafe traffic-control responses.]`

`[PRIOR KNOWLEDGE — summarize established work on traffic-wave propagation, network congestion, traffic-state estimation, physics-informed learning, and traffic signal control.]`

`[UNRESOLVED QUESTION — explain why ordinary congestion prediction, retrospective incident detection, or average network performance does not answer the prospective cascade question.]`

### Prospective event definition and information availability

`[EVENT POPULATION — define independently eligible, unplanned, abrupt, localized road-supply losses and the spatial unit used to locate each event.]`

`[ISSUE TIME — explain how the prediction origin is derived from information available to the research process, and how later incident updates are excluded from the issue-time feature set.]`

`[OUTCOME — describe the independent, directed junction-blocking spillback endpoint, its observation horizon, and the treatment of unknown eligibility, unknown issue-time state, and unknown follow-up outcome.]`

### Finite-amplitude propagation and feedback feasibility

`[PHYSICAL HYPOTHESIS — describe how local supply loss, remaining storage, receiving constraints, signal phases, route choice, and feedback limitations may produce or arrest upstream spillback.]`

`[MECHANISM MEASURES — define the finite-amplitude response and causal feedback-feasibility quantities without treating a differential diagnostic as a universal transition criterion.]`

`[EVIDENCE SLOT — report event-cluster estimates, uncertainty, negative controls, counterexamples, and the domain in which the mechanism interpretation is supported.]`

### Physics-informed measurement under sparse asynchronous observations

`[MEASUREMENT TASK — define the issue-time marginal predictive distributions for road-traffic state, local supply-loss severity, and recovery trajectory.]`

`[METHOD FAMILIES — describe the pure physics-informed neural network, hybrid physics–data method, strong traffic-flow reference model with data assimilation, and data-only comparator under the same information and resource conditions.]`

`[EVIDENCE SLOT — report component-wise marginal proper scores, calibration, abstention, computational latency, method failures, and uncertainty at the parent-event-cluster level.]`

Do not infer cross-component posterior dependence from marginal scores alone.

### Prospective cascade prognosis and external validity

`[PROGNOSIS TASK — define the prospective event risk set and the candidate and comparator probability predictions.]`

`[CITY-SPECIFIC EVIDENCE — report paired predictive performance, calibration, decision utility, and missing-outcome sensitivity separately for each evaluated city.]`

`[TRANSPORTABILITY — describe the road morphology, signal operation, sensing, event ascertainment, and institutional conditions represented by the evaluated sites.]`

Do not replace a city-specific reversal or an unevaluable outcome with a pooled
average, and do not generalize beyond the sampled transportation settings.

### Mechanism-guided traffic signal control and system resilience

`[INTERVENTION DESIGN — define the traffic-signal strategy, comparator, assignment unit, interference mapping, information set, action constraints, fallback behaviour, and follow-up period.]`

`[OPERATING OUTCOME — define finite-horizon traffic delay per demand assigned or measured before treatment, including unentered and unfinished trips.]`

`[EVIDENCE SLOT — report cluster-level intention-to-treat effects, spillover, soft harms, fallback use, and each hard traffic-signal safety endpoint.]`

Observed absence of a hard safety event does not establish zero operational
risk. Any risk statement must use a prospectively specified target operating
population, exposure denominator, dependence model, uncertainty method, and
maximum acceptable risk.

### Applicability, failure modes, and limitations

`[APPLICABILITY — delimit supported road-network morphology, traffic demand, signal operation, sensing density, incident type, forecast horizon, and control authority.]`

`[FAILURE MODES — retain method failures, unknown outcomes, calibration failures, city-specific reversals, physical-model mismatch, and fallback events.]`

`[COMPUTING SENSITIVITY — report whether paired changes in processor, accelerator, operating system, traffic simulator, numerical library, and deterministic arithmetic alter scientific conclusions. Computing devices and random seeds are not scientific sample units.]`

`[LIMITATIONS — distinguish evidence from observed road systems, planned traffic simulations, and mathematical analysis, and state what each source cannot establish.]`

### Closing paragraph

`[CLOSING — synthesize only the mechanism, measurement, prognosis, and traffic-control implications directly supported by the completed analyses. Do not add a broader claim for editorial positioning.]`

## Main references

`[REFERENCES — use primary literature where possible; keep the main-text bibliography within the selected journal guidance.]`

## Main tables

`[TABLES — include only compact information essential to the main argument. State the scientific sampling unit and define every abbreviation below each table.]`

## Main figure legends

`[LEGENDS — one legend for each completed main figure; identify every panel, statistical unit, exact sample size, uncertainty interval, and test direction. Keep analysis procedures in Methods.]`

## Methods

### Study design and scientific scope

`[Define the target urban road-traffic systems, the scientific questions, the evidence sources, the temporal direction of prediction, and the distinction between observational prognosis, planned simulation, and traffic-control intervention.]`

### Study sites and road-network representation

`[Describe city and site selection, road links, lanes, turning movements, junctions, traffic signal phases, route alternatives, boundary flows, and the supported domain of the network representation.]`

### Local road-supply-loss event population

`[State event inclusion and exclusion criteria using evidence intrinsic to the road incident rather than downstream congestion or model output. Describe event clustering and repeated-report handling.]`

### Information-availability clock and prediction origin

`[Define source event time, receipt time, research availability time, issue time, forecast horizon, field-level availability, update handling, and protections against information from after issue time.]`

### Independent spillback and operational outcomes

`[Define the directed upstream spillback-influence graph, qualifying junction boundaries, persistence duration, follow-up horizon, independent evidence families, adjudication procedure, and unknown outcome states.]`

`[Define finite-horizon traffic delay, attempted-demand denominator, unfinished-trip handling, soft harms, and the five hard signal-control safety outcomes: phase conflict, minimum-green, yellow-clearance, all-red-clearance, and emergency-access violations.]`

### Traffic observations and missingness

`[Describe detectors, probe vehicles, connected-vehicle messages, signal timing data, incident reports, observation timing, measurement units, quality criteria, missingness mechanisms, and any privacy-preserving transformations.]`

### Reference traffic-flow model

`[Describe conservation-law dynamics, finite storage, junction receiving and sending constraints, movement priorities, turning behaviour, signal switching, event-capacity interfaces, numerical resolution, and conservation checks.]`

### Physics-informed and hybrid measurement methods

`[Describe the neural representation, weak conservation terms, entropy treatment, junction constraints, event and recovery parameterization, uncertainty representation, training data, optimization, stopping criteria, and abstention behaviour.]`

### Comparator methods and resource parity

`[Describe persistence, statistical prognosis, traffic-flow models with data assimilation, data-only prediction, pure physics-informed learning, hybrid methods, and traffic-control comparators. Give each method the same admissible information and a scientifically justified resource allocation.]`

### Finite-amplitude and feedback-feasibility analysis

`[Define perturbation families, response quantities, feedback information constraints, action feasibility, safety constraints, numerical approximation, uncertainty, and counterexamples.]`

### Prospective cascade prognosis analysis

`[Define parent-event-cluster weighting, probability scores, calibration measures, decision utility, city-specific analysis, negative controls, unknown-outcome analysis, and uncertainty estimation.]`

### Multicomponent marginal measurement analysis

`[Define the units and scaling of road-traffic state, local supply-loss severity, and recovery trajectory; the marginal proper score for each component; component weighting; event-cluster aggregation; calibration; abstention; latency; and failure handling.]`

### Traffic signal intervention and interference analysis

`[Define assignment, exposure mapping, treatment adherence, fallback behaviour, intention-to-treat contrast, direct and spillover effects, clustering, operating-outcome analysis, harm analysis, and one-sided hard-safety risk estimation.]`

### Statistical analysis and sample size

`[Identify the scientific sampling unit for every analysis; effect measures; uncertainty methods; multiplicity; minimum important effects; non-inferiority margins; missing-data analysis; censoring; dependence; city heterogeneity; power or precision basis; and sensitivity analyses. Distinguish event clusters from temporal samples, optimization repeats, random seeds, and computing devices.]`

### Computing-condition sensitivity

`[Describe paired scientific-output comparisons across relevant computing conditions, equivalence ranges, numerical tolerances, and unit-level heterogeneity. State how non-equivalent outputs are kept separate.]`

### Reproducibility and Source Data

`[Describe the public data and code route, executable figure generation, software dependencies, random-number handling, and the one-to-one relationship between each reported value and its Source Data row. Use ordinary scientific prose.]`

### Ethics, privacy, and field operations

`[State the applicable ethics determination, privacy safeguards, data-use conditions, municipal or operator permissions, field-safety responsibilities, and participant considerations. Use not applicable only when the named authors have established that it is correct.]`

## Data Availability

`[DATA AVAILABILITY — identify repositories, accessions, data custodians, access conditions, restrictions, reviewer access where relevant, and the reason for any lawful restriction. Do not claim public access before it exists.]`

## Code Availability

`[CODE AVAILABILITY — identify the repository and release route for central analysis, traffic simulation, model fitting, statistical inference, and figure generation. State any access condition accurately.]`

## Acknowledgements and funding

`[ACKNOWLEDGEMENTS]`

`[FUNDING SOURCES AND AWARD IDENTIFIERS]`

## Author contributions

`[AUTHOR CONTRIBUTIONS — use the completed contribution terms agreed by all named authors.]`

## Competing interests

`[COMPETING INTERESTS — provide the statement completed by the named authors.]`

## AI use disclosure

`[AI USE DISCLOSURE — identify any AI systems used in study planning, software assistance, or language editing; describe how the named authors checked factual, analytical, and textual content; and state that scholarly responsibility remained with the named authors.]`

## Additional information

`[RELATED MANUSCRIPTS OR PREPRINTS, DATA OR MATERIAL TRANSFER CONDITIONS, AND CORRESPONDENCE INFORMATION]`

## Extended Data legends

`[EXTENDED DATA LEGENDS — include only items cited in the main text and prepared according to the display-item architecture.]`
