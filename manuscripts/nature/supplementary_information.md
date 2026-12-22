# Supplementary information

## Guide to the supplementary information

The core evidence connects propagation, available information and the directional consequences of service redistribution:

- **Propagation and complete demand.** [Closure duration and upstream propagation](#closure-duration-and-upstream-propagation) and [storage criteria with propagation memory](#storage-criteria-with-pulsed-flow-and-propagation-memory) explain delayed receiving restriction. [Finite-horizon time cost](#finite-horizon-time-cost-of-attempted-demand) accounts for every attempted trip, including unadmitted and unfinished demand. The corresponding Source Data contain the [propagation-memory comparisons](figures/source_data_propagation_memory.json) and [complete-demand accounts](figures/source_data_attempted_demand_time_loss.json).
- **Information and uncertainty.** [Observation-equivalent supply histories](#observation-equivalence-during-supply-restoration) establish indistinguishable physical states, whereas the [independent inventory-range evaluation](#independent-evaluation-of-inventory-ranges) assesses containment and resolution under a separate observation model. Supplementary Table 3 and its [Source Data](figures/source_data_inventory_outer_evaluation.json) report all three range procedures.
- **Conditional service opportunities.** The [propagation-protected service window](#a-service-window-protected-by-finite-propagation-time) leads to the [historical-closure rule and its independent evaluation](#independent-evaluation-of-the-historical-closure-service-rule) in Supplementary Table 4. [Information simplification](#historical-closure-can-suffice-without-count-records-in-the-prescribed-population) and [benefit bounds](#benefit-bounds-over-the-permitted-execution-interval), including Supplementary Table 5, establish the information assumptions and attainable benefit scale. Source Data retain the [complete evaluation](figures/source_data_historical_closure_evaluation.json) and [analytical bounds](figures/source_data_service_benefit_bounds.json).

The probability-inference and neural-density sections provide supporting methodological comparisons. Their estimates are not inputs to the evaluated service rule. Supplementary Table 1 distinguishes the physical settings and information assumptions, and the final [Limitations](#limitations) collects their scope and remaining uncertainties.

## Supplementary Methods

### Comparison settings and information

The corridor comparisons share three 250-m main roads, an internal passage constraint halfway along the third road, the triangular fundamental diagram in equation (S1), initially empty traffic, and a 60-s signal cycle with J1/J2 offsets of 0/18 s. Unadmitted demand is removed without readmission. In the propagation and measurement comparisons, main-direction attempted demand is $75/416$ veh/s and service is permitted throughout the first 26 s of each cycle; there is no additional start-up exclusion. The competing-movement comparison changes both demand and timing as specified below. It shares the physical model, not every experimental input.

**Supplementary Table 1 | Physical settings, available information and evaluated outcomes.** All cases are synthetic. Available measurements, complete past history and known future supply are distinct information assumptions. The comparisons do not form a single observed-data control experiment.

| Comparison | Supply and traffic conditions | Available information and evaluated outcome |
|---|---|---|
| Closure duration and propagation memory | Complete blockage from 1,200 s for 60, 180, 300 or 420 s, then immediate full restoration; horizon 5,400 s. | Complete prescribed supply history and undisturbed cumulative flows. Occurrence, order and onset of upstream receiving restriction, and full attempted-demand time cost; the memory comparison explains the same four histories. |
| Observation-equivalent receiving states | Full restoration at 1,424 s versus continued closure, with the original demand and signal service. | At 1,470 s, 23 count values or 37 count-plus-density values, available phase history and the initial incident report. Model-specific equality is tested without added measurement noise; outcomes are current receiving restriction, inventories and capacity loss. |
| Count and lagged-density inventory bounds | First tuning event drawn from the stated supply distribution, with original demand and service. | Poisson counts and the latest available observations from two 25-m density zones under the stated truncated-normal error law, at 1,270, 1,470 and 2,170 s. Outcomes are necessary marginal bounds on current inventory. |
| Independent evaluation of inventory ranges | 256 newly drawn supply-loss events from the stated synthetic distribution, with original demand and service; separate from the eight training and four tuning events. | The same count and density observation laws, spatial support and availability times. Storage-only, causal-count and density-augmented ranges are evaluated for simultaneous containment of all nine road–time inventories, empty sets and paired width. |
| Learned supply inference and direct regression | Eight training and four tuning events from the same synthetic supply population; original demand and service. | Shared training supervision and issue-visible observations, clocks and phase history; three prediction times and two observation schemes. Outcomes are seven marginal target scores and intervals, not action outcomes. |
| Committed competing-service redistribution | Two crossing paths of 250+250 m. Main demand $391/2496$ veh/s; each crossing demand $115/1248$ or $437/2496$ veh/s. Baseline displayed/effective greens are 25/23 s, with yellow/all-red intervals of 3.5/1.5 s. Clearance is at 1,500 or 2,100 s; horizon 5,400 s. | Complete history through commitment at 1,470 s, future clearance hidden. Three J2 schedules over [1,518,1,578) s, without later reselection. Outcomes include full attempted-demand cost and unadmitted/unfinished demand in every direction. |
| Supply-status message and service reselection | The same competing-movement histories, demand, schedules and computed consequences. No additional traffic trajectories. | Original 1,470-s commitment versus one revision at 1,517 s with current, one-cycle-old or missing exact status. The known model-conditional outcome table and message-compatible histories determine the action; the actual future is used only to generate the message and associate its resulting cost. |
| Causal service window | The longer-closure history through 1,517 s, followed by any capacity fraction in [0,1] with finitely many changes; other competing-movement inputs unchanged. | Exact delayed storage margin and cumulative exit flow over [1,487,1,517] s. A receiving-constrained window preserves main-road flows under paired future continuations; the original two crossing-demand accounts supply the directional cost changes. |
| Historical physical closure with bounded counts | Serial main-road segments with the stated triangular fundamental diagram and known initial conditions; subsequent supply remains unknown. | A past interval of physically prevented exit passage, bounded cumulative counts and past executed service. An analytical sufficient condition establishes a receiving-constrained window without requiring exact count differences. |
| Independent evaluation of the historical-closure service rule | 400 newly drawn supply-loss events with the full two-step restoration distribution, separate from earlier development and inventory-evaluation events; low and high crossing demand are paired within each event. | Historical physical-closure records, quantized cumulative counts and executed service available by 1,517 s, with common clock uncertainty and bounded command lateness. The rule, unchanged service and unconditional fixed transfer are compared using complete attempted-demand costs and three directional endpoints. |
| Delayed observations and action ambiguity | The original 1,500/2,100-s competing-movement histories and three schedules, with the specified count-and-density measurement law. | At 1,517 s, counts, density footprints, delayed phases and the common initial report, without a current status message or exact past flows. Equality of the joint observation laws links the histories to their different directional action consequences analytically; no new observations or evaluation events are generated. |

The initial inventory-bound comparison uses the same first tuning event and noisy observation stream as one event in the learned comparison; the subsequent 256-event inventory evaluation uses new events without fitting or empirical recalibration. The exact observation-equivalence pair is a different construction. In particular, the competing-movement schedules do not receive either the estimated inventory bounds or learned forecasts as inputs. Their information assumption is stronger about the past, while still leaving future clearance unresolved. Directional benefit in that comparison is conditional on its finite future and action classes, not on a calibrated joint set inferred from the preceding measurements.

Two further analytical constructions examine the measurement and service assumptions of the causal window. The bounded-error construction uses finite cumulative-count records available at a fixed anchor, positive record-specific error bounds and observations with interior residuals. This is a different information model from the Poisson counts and truncated-normal density measurements used in the earlier comparisons. In the same competing-movement corridor, two adjacent-cycle schedules exchange 8 s of green in opposite orders while preserving each movement's total green. Their directional costs are derived for the low crossing demand, with the original finite storage, attempted-demand boundary and observation horizon. These constructions establish conditional consequences rather than outcomes from new independently sampled incidents.

### Signalized road and service reduction

The reference road is homogeneous, initially empty and has one lane of length $L=500\,\mathrm{m}$. The triangular fundamental diagram is

$$
Q(k)=\min\{vk,w(k_j-k)\},\qquad
v=\frac{125}{9}\,\mathrm{m\,s^{-1}},\quad
w=\frac{25}{6}\,\mathrm{m\,s^{-1}},\quad
k_j=\frac{3}{20}\,\mathrm{veh\,m^{-1}}.
\tag{S1}
$$

Consequently, capacity is $C=25/52\,\mathrm{veh\,s^{-1}}$, critical density is $k_c=C/v$, free-flow travel time is $T_f=L/v=36\,\mathrm{s}$, backward-wave travel time is $T_b=L/w=120\,\mathrm{s}$ and maximum storage is $K=k_jL=75\,\mathrm{veh}$. Planned entrance demand is constant at $d=3C/8$. Demand not admitted to the road is removed; it cannot re-enter later.

The signal has a 60-s cycle beginning at $t=0$. The studied movement receives 26 s of green, followed by 3 s of yellow and 1 s of all-red. The other movement then receives its 26-s green, 3-s yellow and 1-s all-red sequence. Only the studied movement's green permits its discharge. With $p(t)=1$ when $0\le t\bmod60<26$ and zero otherwise, the downstream service limit is $h(t)=Cp(t)a(t)$. Unchanged service has $a(t)=1$; reduced service has

$$
a(t)=
\begin{cases}
1,&0\le t<1200,\\
1/4,&1200\le t<2100,\\
1/4+(3/4)(t-2100)/600,&2100\le t<2700,\\
1,&2700\le t\le5400.
\end{cases}
\tag{S2}
$$

Both scenarios are observed for $T=5400\,\mathrm{s}$. The reduction acts on downstream signal service, while entrance demand, road properties and signal timing remain identical.

### Cumulative boundary solution

Let $F(t)$ and $G(t)$ denote cumulative admitted and discharged vehicles, with $F(0)=G(0)=0$. Road inventory is $F-G$. The link queue and delayed receiving margin are

$$
\lambda(t)=
\begin{cases}0,&t\le T_f,\\F(t-T_f)-G(t),&t>T_f,\end{cases}
\qquad
\gamma(t)=
\begin{cases}k_jwt-F(t),&t\le T_b,\\K+G(t-T_b)-F(t),&t>T_b.\end{cases}
\tag{S3}
$$

The receiving margin is not instantaneous unused storage. Sending flow is zero before $T_f$; subsequently it is $C$ when $\lambda>0$ and $\min\{C,F'(t-T_f)\}$ when $\lambda=0$. Receiving flow is $C$ before $T_b$; subsequently it is $C$ when $\gamma>0$ and $\min\{C,G'(t-T_b)\}$ when $\gamma=0$. Denoting these flows by $S$ and $R$, the boundary conditions are $F'=\min\{d,R\}$ and $G'=\min\{S,h\}$. Cumulative flows are continuous; signal changes retain both one-sided flow limits.

### Cell transmission model and density comparison

Each scenario was simulated on three spatial and temporal grids: 25 m/1 s, 12.5 m/0.5 s and 6.25 m/0.25 s. The corresponding free-flow and backward-wave Courant numbers are identical across grids, $v\Delta t/\Delta x=5/9$ and $w\Delta t/\Delta x=1/6$. Godunov interface flow is the minimum of upstream sending flow and downstream receiving flow. Entrance flow is further limited by $d$, and exit flow by the exact interval mean of $h(t)$. Integrating the restoration ramp preserves the same potential cumulative service across grids. Densities are updated by conservative flux differences without clipping.

The numerical entrance-restriction diagnostic is the first time at which planned demand exceeds numerical entrance flow by more than $10^{-10}\,\mathrm{veh\,s^{-1}}$. Density-front position is evaluated separately.

The first red interval provides an analytical finite-amplitude front with upstream density $27/2080\,\mathrm{veh\,m^{-1}}$, downstream density $3/20\,\mathrm{veh\,m^{-1}}$ and position $x_f(t)=500-(25/19)(t-36)\,\mathrm{m}$ for $36<t<60\,\mathrm{s}$. At 50, 54 and 58 s, numerical position was obtained by linear interpolation at the unique upward crossing of the fixed half-height density $339/4160\,\mathrm{veh\,m^{-1}}$ between actual cell centres. Propagation speed was estimated from positions at 50 and 58 s. The profiles are shown in Extended Data Fig. 1 and the comparisons in Extended Data Table 1. The identical early profiles of the two scenarios represent one common analytical case, not independent wave observations.

### Serial traffic-signal corridor with an internal passage-capacity loss

The corridor comprises three initially empty, 250-m single-lane roads with the same triangular fundamental diagram as equation (S1). An internal capacity-limited passage at 125 m into the third road divides that road into two homogeneous computational segments. The four segment lengths are therefore 250, 250, 125 and 125 m; their free-flow travel times are 18, 18, 9 and 9 s, backward-wave travel times are 60, 60, 30 and 30 s, and storage capacities are 37.5, 37.5, 18.75 and 18.75 vehicles. The internal passage is not an additional traffic signal. Planned source demand is $d=3C/8$, and external exit supply is $C$. Unadmitted demand is removed without subsequent readmission.

Signals J1 and J2 connect the first to the second road and the second to the third road, respectively. Each has the same 60-s phase schedule as the single-road example, but the studied green begins at offsets $\theta_1=0$ and $\theta_2=18\,\mathrm{s}$. Let $p_j(t)=1$ for $0\le(t-\theta_j)\bmod60<26$, and zero otherwise. Their shared node flows are

$$
q_j(t)=\min\{S_{\mathrm{up}}(t),Cp_j(t),R_{\mathrm{down}}(t)\}.
$$

The same node flow supplies the downstream segment and discharges the upstream segment. Sending and receiving are obtained from the corresponding segment's cumulative boundary curves and delayed margins, with the empty initial condition applied before the boundary characteristics arrive. At the internal passage, $Cp_j$ is replaced by $Ca(t)$. Undisturbed passage has $a=1$; disturbed passage has $a=0$ during $1200\le t<2100$, $a=1/4$ during $2100\le t<2400$, and $a=1$ thereafter. These changes leave both signals, the fundamental diagrams and source demand unchanged.

For this piecewise-constant capacity and signal schedule, cumulative node flows are piecewise affine. Signal and capacity changes, delayed boundary-rate changes and zeros of positive delayed margins determine the analytical intervals. The independent calculation evaluates the coefficients throughout each interval, including causal sending and receiving, shared node flow, phase permission, finite storage and vehicle conservation. The numerical model uses the same three coordinated grids as the single-road comparison. Full cell states were retained at every numerical step, enabling independent reconstruction of every internal Godunov flow, node flow and conservative update. Cumulative curves were compared at common 1-s times, and exact cell-average density errors at 10-s times over the 5,400-s observation period.

Define permitted sending at the actual upstream traffic state as $\widetilde q_j=\min\{S_{\mathrm{up}},Cp_j\}$. A receiving-limited interval requires a zero downstream delayed receiving margin and $\widetilde q_j>R_{\mathrm{down}}$ over a positive duration. Red intervals and isolated equalities do not satisfy this condition. Its duration and unserved sending opportunity are

$$
D_j=\int_0^T\mathbf{1}_{\{\gamma_{\mathrm{down}}=0,\,\widetilde q_j>R_{\mathrm{down}}\}}\,dt,
\qquad
O_j=\int_0^T[\widetilde q_j(t)-q_j(t)]\,dt.
$$

$O_j$ integrates unavailable sending opportunities at the evolving traffic state; it is not a count of distinct delayed vehicles. In the disturbed continuous reference, $D_1=366.5\,\mathrm{s}$ and $D_2=432.833\,\mathrm{s}$, with $O_1=176.202$ and $O_2=199.279$ vehicles. At $T$, both scenarios retain $2025/208$ vehicles, while disturbed unadmitted demand and the paired cumulative exit-passage deficit are each $13525/104$ vehicles. Signal-level receiving restriction and the numerical comparisons are reported in Extended Data Table 2a–b.

### Closure duration and upstream propagation

Four closures began at $t_0=1200\,\mathrm{s}$ and lasted $\delta=60,180,300,420\,\mathrm{s}$. The internal passage capacity $c_\delta(t)$ was zero during $[t_0,t_0+\delta)$ and $C$ otherwise. Geometry, empty initial traffic, demand, signal cycles and offsets were unchanged from the serial corridor above; full capacity returned immediately after each closure, and the observation period ended at $5400\,\mathrm{s}$. The undisturbed cumulative-flow reference supplied the common comparison. A continuous link transmission solution determined receiving-restricted intervals by the same delayed-margin and permitted-sending conditions, while a 6.25-m/0.25-s cell transmission solution provided numerical sensitivity for each duration.

We compared the reflected mean-demand queue in equation (S17) with the phase-and-propagation-aware cumulative-flow approximation in equation (S18). Both used the prescribed supply history and undisturbed reference, without disturbed upstream flow as an input or recursive updates to it. Predictions required strictly positive pressure over a positive-length interval during green with positive undisturbed discharge. Occurrence and signal order were compared for all eight signal–duration pairs; first-time errors were evaluated only when both the prediction and continuous reference contained restriction. An absent or false prediction was not assigned a zero time error. The comparison used a 1-s timing precision. Extended Data Table 7 retains every pair and both criteria; Source Data also retain all four continuous and four cell transmission summaries.

A further comparison retained the same pulsed arrivals, undisturbed storage occupancy and phase eligibility while replacing the delayed discharge $D_\delta(t-b_j)$ by $D_\delta(t)$. The resulting instantaneous pressure and the three-term decomposition below were evaluated from the unchanged undisturbed cumulative curves and prescribed supply histories. Reflection of the scalar queue and an independent cumulative-service running-minimum calculation agreed on the new positive-pressure intervals; the decomposition held exactly at every endpoint of their common affine pieces. The original reference restriction times and original two criteria were retained for comparison. All eight new comparisons and the pressure components at reference or predicted onset accompany [Source Data](figures/source_data_propagation_memory.json).

### Finite-horizon time cost of attempted demand

We evaluated the undisturbed corridor and all four closure durations over the common horizon $H=5400\,\mathrm{s}$, with $T_{\mathrm{ff}}=54\,\mathrm{s}$ and attempted demand $A(t)=(75/416)t$, extended by zero to negative times. The common denominator is $A(H)=50625/52\simeq973.5576923$ vehicles in the fluid model. With cumulative admission $F_0$ and exit $E$, unentered and unfinished demand are $A(H)-F_0(H)$ and $A(H)-E(H)$, respectively. Road vehicle-time is $\int_0^H(F_0-E)\,dt$; unentered-demand exposure is $\int_0^H(A-F_0)\,dt$. Their sum retains all attempted trips, including those removed at the entrance. Subtracting the common truncated free-flow exposure $\int_0^H[A(t)-A(t-T_{\mathrm{ff}})]\,dt$ gives the raw finite-horizon delay lower bound in equation (S19). Event-minus-undisturbed differences are taken only after calculating this raw endpoint, with both quantities divided by the same attempted demand.

The continuous cumulative curves satisfy $0\le E(t)\le F_0(t)\le A(t)$ and $E(t)\le A(t-T_{\mathrm{ff}})$. Joint-breakpoint trapezoidal integration and an independent calculation using flow-increment time moments gave exactly equal values for all eleven quantities in each of the five scenarios. Extended Data Table 7c reports unentered and unfinished demand and time costs; exact fractions accompany the [Source Data](figures/source_data_attempted_demand_time_loss.json).

### One-sided traces at the point-capacity constraint

The internal passage changes admissible flow without changing either fundamental diagram. For upstream and downstream densities $\rho_L$ and $\rho_R$, passage is $q=\min\{D(\rho_L),S(\rho_R),c\}$. The upstream trace retains $\rho_L$ when it is on the free branch and demand equals $q$; otherwise it is $k_j-q/w$. The downstream trace retains $\rho_R$ when it is on the congested branch and receiving supply equals $q$; otherwise it is $q/v$. At full capacity the two flux roots coincide at $k_c$.

Classical waves connecting each external state to its trace propagate away from the interface into the corresponding road half-line. When $q<\min\{D(\rho_L),S(\rho_R)\}$, the stationary congested-to-free interface jump is admitted by the point constraint; the ordinary homogeneous entropy condition applies away from that interface. This is the established constrained conservation-law interpretation, rather than a change to road free-flow or congestion-wave speed.³

The Cartesian combination of five upstream densities, five downstream densities and five point capacities gave 125 instantaneous states, including empty roads, critical and jam density, and complete closure. Independent equations verified shared flow, admissible density, outgoing-wave direction, conservative jumps and entropy away from the constrained interface. The maximum shared-flow discrepancy was $5.55\times10^{-17}\,\mathrm{veh\,s^{-1}}$.

### Neural fields on outgoing wave regions

Consider a local Riemann problem with a known, strictly active passage-capacity reduction and constant free-flow initial states. The upstream shock speed is learned as $s_\theta=-w\operatorname{sigmoid}(a)$, while the downstream contact propagates at the known characteristic speed $v$. At positive time, the outgoing regions are $[s_\theta t,0]$ and $[0,vt]$, with normalized coordinates $r_-=(x-s_\theta t)/(-s_\theta t)$ and $r_+=x/(vt)$. Two independent neural functions define

\[
\rho_-(t,r_-)=k_c+(k_j-k_c)\sin^2 z_-(t,r_-),\qquad
\rho_+(t,r_+)=k_c\sin^2 z_+(t,r_+).
\]

The prescribed far-field densities apply outside these regions, and the initial states are retained exactly at $t=0$. The physical traces at $x=0$ are the spatial limits of these same fields, evaluated at $r_-=1$ and $r_+=0$, rather than separately assigned endpoint values.

For a moving control volume $[\alpha(t),\beta(t)]$, let $M(t)=\int_{\alpha(t)}^{\beta(t)}\rho(t,x)\,dx$. The vehicle-balance residual is

\[
B=M(t_1)-M(t_0)+\int_{t_0}^{t_1}
\left\{f(\rho_\beta)-\dot\beta\rho_\beta
-f(\rho_\alpha)+\dot\alpha\rho_\alpha\right\}\,dt.
\]

Here $\rho_\alpha$ and $\rho_\beta$ are the interior boundary traces. Across a moving front of speed $s$, the Rankine–Hugoniot relation is $[f]-s[\rho]=0$, and the entropy condition is $s[\eta_k]-[Q_k]\ge0$, where $\eta_k=|\rho-k|$, $Q_k=\operatorname{sign}(\rho-k)\bigl(f(\rho)-f(k)\bigr)$ and brackets denote right minus left limits. Homogeneous entropy conditions apply within each road and across these fronts; the stationary capacity interface instead obeys its constrained germ and shared passage flow.

Mapped quadrature retains the dependence of coordinates and Jacobians $(-s_\theta)t$ and $vt$ on the geometry, so optimization includes front-location derivatives rather than differentiating only density values at fixed samples. The branch restrictions supply known local regime information, not regime identification from observations; unidentified regimes, successive signal changes and interacting network waves require separate treatment.

### Conservative cell-average updates and residual error

Let $\boldsymbol\rho=(\rho_1,\rho_2,\rho_3,\rho_4)$ be cell-average densities on the four computational segments, with lengths $\boldsymbol{\Delta x}=(250,250,125,125)\,\mathrm{m}$. For the unchanged triangular fundamental diagram, $D(\rho)=\min\{v\rho,C\}$ and $S(\rho)=\min\{w(k_j-\rho),C\}$. Holding both signal permissions $p_1,p_2$ and the internal capacity fraction $a$ fixed within a single update, define

$$
\begin{aligned}
q_0&=\min\{d,S(\rho_1)\},\\
q_i&=\min\{D(\rho_i),S(\rho_{i+1}),Cb_i\},\quad i=1,2,3,\qquad (b_1,b_2,b_3)=(p_1,p_2,a),\\
q_4&=\min\{D(\rho_4),C\},\\
T_i(\boldsymbol\rho)&=\rho_i+\frac{\Delta t}{\Delta x_i}(q_{i-1}-q_i).
\end{aligned}
$$

Each internal flow is shared by its adjacent segments. Consequently, $\sum_i\Delta x_i[T_i(\boldsymbol\rho)-\rho_i]=\Delta t(q_0-q_4)$: internal passage cancels exactly from the total vehicle balance.

In real arithmetic, the condition $\max(v,w)\Delta t/\Delta x_i\le1$ makes $T$ monotone and preserves $[0,k_j]^4$ without density clipping. Below critical density, a cell's own density changes its outgoing demand but not incoming supply; above critical density, it changes incoming supply but not outgoing demand. The diagonal derivative is therefore at least $1-\max(v,w)\Delta t/\Delta x_i$, and off-diagonal derivatives are nonnegative wherever the map is differentiable. Continuity extends this order relation across branch changes. The images of the all-empty and all-jam states bound the physical interval.

Define $\|\mathbf u\|_{1,\Delta x}=\sum_i\Delta x_i|u_i|$ and $M(\mathbf u)=\sum_i\Delta x_i u_i$. For ordered densities $\mathbf u\le\mathbf z$, the entering flow is nonincreasing and the exiting flow nondecreasing as density increases, giving $M(T\mathbf z-T\mathbf u)\le M(\mathbf z-\mathbf u)$. Applying this relation to componentwise minimum and maximum states, together with monotonicity, yields

$$
\|T\mathbf u-T\mathbf z\|_{1,\Delta x}\le\|\mathbf u-\mathbf z\|_{1,\Delta x}.
$$

For candidate means $\mathbf h$ and candidate next-step means $\mathbf y$, let $\mathbf r=\mathbf y-T\mathbf h$. The triangle inequality then gives the discrete residual-error relation

$$
\|\mathbf y-T\mathbf z\|_{1,\Delta x}
\le\|\mathbf h-\mathbf z\|_{1,\Delta x}+\|\mathbf r\|_{1,\Delta x}.
$$

The finite comparison combined six prescribed density pairs, four signal-permission pairs, three internal capacity fractions $(0,1/4,1)$ and two time increments $(4.5,9)\,\mathrm{s}$. The shorter segments attain Courant number one at 9 s. Empty, free, critical, congested and jam states were included. Each of the 144 combinations evaluated both density vectors and their componentwise minimum and maximum, giving 576 map evaluations. Independently evaluated scalar flux equations confirmed admissible densities, monotonicity, vehicle balance, the ordered-mass inequality and the two weighted error inequalities. Classical Jacobians were evaluated at 124 updates away from density and active-flow branch ties; for the remaining 452 updates, the comparison used the order and norm relations without a classical derivative. Floating-point comparisons used the prescribed absolute tolerance of $10^{-10}$ in each physical quantity. For the residual relation, $\mathbf h$ was the first density vector and $\mathbf y=(15/16)T\mathbf h+(1/16)\mathbf z$ for the second vector $\mathbf z$.

**Supplementary Table 2 | One-step conservative density comparison.** Maxima are over the prescribed finite comparisons; map evaluations and branch counts are numerical evaluations, not independent traffic events. Scientific values and comparison conditions are supplied in [Source Data](figures/source_data_supplementary_conservative_density.json).

| Quantity | Result |
| --- | ---: |
| Density-pair, permission, capacity and time-step combinations | 144 |
| Conservative map evaluations | 576 |
| Updates with a classical Jacobian / updates at branch ties | 124 / 452 |
| Maximum absolute vehicle-balance residual (veh) | $3.33\times10^{-15}$ |
| Maximum $\|T\mathbf u-T\mathbf z\|_{1,\Delta x}-\|\mathbf u-\mathbf z\|_{1,\Delta x}$ (veh) | 0 |
| Maximum $M(T\mathbf z-T\mathbf u)-M(\mathbf z-\mathbf u)$ for ordered states (veh) | 0 |
| Maximum candidate error minus residual-error bound (veh) | 0 |

### Finite-amplitude fronts in the serial corridor

At the specified comparison times, the last stationary queue fronts were at $1375/26\,\mathrm{m}$ in the upstream half of the third road and $375/26\,\mathrm{m}$ in the second road, measured from the respective segment entrances. Their upstream and downstream densities were zero and $k_j$. The subsequent moving fronts had densities $k_c=9/260\,\mathrm{veh\,m^{-1}}$ and $k_j=3/20\,\mathrm{veh\,m^{-1}}$, with positions

$$
x_2(t)=w(1294.5-t),\qquad x_1(t)=w(1504.5-t).
$$

The corresponding Rankine–Hugoniot speed is $-C/(k_j-k_c)=-25/6\,\mathrm{m\,s^{-1}}$. Independent evaluation of the actual cumulative source coefficients established the full two-state spatial profile and unique interior root at each specified time: the entire relevant exit-source history was constant, the active entrance-source rate gave the stated upstream density, and the spatial derivative of the branch difference was at least $3/26\,\mathrm{veh\,m^{-1}}>0$.

Stationary profiles were compared at 1,270 and 1,490 s. Moving profiles used integer times 1,282–1,294 s in the upstream half of the third road and 1,502–1,504 s in the second road. Each time corresponds to an actual saved step on every grid. Numerical position used the unique upward crossing between actual cell centres at the fixed half-height of the analytical side densities: $3/40\,\mathrm{veh\,m^{-1}}$ for stationary fronts and $6/65\,\mathrm{veh\,m^{-1}}$ for moving fronts. A missing or non-unique crossing left the position unavailable. Speeds used only the specified 1,282–1,290-s and 1,502–1,503-s pairs, with both positions required. Full continuous-profile error was integrated against the two analytical side states, splitting any cell crossed by the exact front before taking absolute differences. This differs from the cell-average projection in equation (S8). All fixed comparisons, including unavailable positions and speeds, are included in Extended Data Table 2c–d and Source Data.

### Finite supply trajectory inference from delayed observations

We used an equally weighted prior over eight distinct internal passage-capacity trajectories on the same signal corridor. Each trajectory retains the initially empty roads, demand, road properties, signal schedules and loss onset at 1,200 s. The capacity fraction during 1,200–2,100 s is either zero or one-quarter. For each initial fraction, the four restoration patterns are: one-quarter capacity during 2,100–2,400 s and full capacity thereafter; the initial reduced capacity until 2,400 s, one-quarter capacity until 2,700 s and full capacity thereafter; full capacity from 2,100 s; or half capacity during 2,100–2,700 s and full capacity thereafter. The evaluation event follows the first pattern with an initially closed passage. Its observations and road-inventory targets come from the 6.25-m/0.25-s cell transmission model; the predictive atoms come from continuous cumulative-flow solutions.

The synthetic initial report gives the loss location and onset, observed at 1,200 s and available at 1,210 s, with severity and restoration unknown. Predictions are issued at 1,270, 1,470 and 2,170 s. Fifteen-second count increments at J1, J2 and the external exit are scheduled from 900 s. Each channel retains one in five records, with its first retained interval ending at 915, 930 or 945 s, respectively; counts become available 5 s after the interval ends. Two additional channels measure spatial mean density in the second road's [100,125)-m zone and the upstream half of the third road's [75,100)-m zone. Their first retained measurements occur at 960 and 975 s, with respective availability delays of 8 and 11 s. These local density averages are obtained by weighting numerical cell densities by their overlap with each fixed physical zone. No observation noise is added.

Only records available by the prediction time enter the likelihood. Executed signal-phase history is available with a 5-s delay; future signal timing is the known fixed plan assumed to remain unchanged. The report supplies no severity or clearance outcome. For candidate $j$, a count prediction is the corresponding cumulative boundary difference over the measured interval. A density prediction over $[a,b)$ is $[N_j(a,t)-N_j(b,t)]/(b-a)$, using the causal cumulative relation in equation (S6) for the relevant homogeneous segment and its empty initial condition. The count and density likelihood scales are fixed at 1 vehicle and $0.01\,\mathrm{veh\,m^{-1}}$, respectively.

The state component comprises the inventories of the three physical roads at the prediction time, each divided by its 37.5-vehicle storage capacity. The two computational halves of the third road are combined. Supply-loss severity is $1-a(t)$, where $a$ is the internal passage-capacity fraction, rather than a signal-red indication or an actual-flow deficit. The recovery component comprises $1-a(t)$ at the common future times 2,250, 2,450 and 2,650 s. The numerical road-inventory targets and prescribed supply-loss targets are used for evaluation, separately from the observed input records. Missing observations are omitted rather than set to zero. If evaluation truth is missing for a component, the combined three-component score is unavailable and the remaining components are not reweighted.

### Causal prefixes for the observation likelihood

For a given prediction time, the traffic solution used to evaluate the likelihood need only extend to the latest measurement time among its available observations. Availability determines which observations enter inference, whereas the physical solution endpoint covers their measurement times and count-interval endpoints. The executed-phase records retain their original availability delays, and the known fixed signal plan is unchanged.

We compared four prescribed admissible capacity histories in the first tuning event, with three prediction times and both observation schemes. The latest required measurement times were 1,260, 1,455 and 2,160 s for predictions at 1,270, 1,470 and 2,170 s. Four complete 5,400-s continuous solutions and twelve truncated solutions gave exactly equal count-increment and density-zone means, and equal original observation likelihoods, in all 24 comparisons. Four comparisons retained zero likelihood rather than being removed. Independent cumulative-flow evaluation found equality on 3,495 affine pieces over the common time domains. The capacity histories and comparison data accompany the Source Data for Supplementary Methods.

### Supply history outside the finite trajectory catalogue

An additional prescribed event has capacity fraction $a=1/8$ during 1,200–2,100 s, $a=3/8$ during 2,100–2,550 s and $a=1$ thereafter. This history is absent from the eight predictive trajectories. The same prior, observation channels, availability delays, likelihood scales, prediction times and future target times are retained. The observations again come from the 6.25-m/0.25-s cell transmission model. The initial report identifies the same loss location and onset but supplies no severity or restoration outcome.

Two state evaluation references are distinguished. Primary scores use the three physical-road inventories from the fine numerical solution. Secondary scores replace only those inventory targets with the continuous cumulative-flow reference for the additional event. The observed inputs and posterior weights remain unchanged, and both evaluations use the same prescribed severity and recovery targets: severity is $7/8$ before 2,100 s and $5/8$ at 2,170 s, while the future loss fractions at 2,250, 2,450 and 2,650 s are $5/8$, $5/8$ and zero. The continuous event reference is an alternative evaluation target, not an additional predictive atom. Posterior calculation and marginal scoring follow equations (S9) and (S10).

### Supply loss inference under an assumed event distribution

Four new development supply histories and 32 predictive histories were drawn independently from the same assumed distribution, retaining the corridor geometry, initially empty traffic state, demand, signal plans and 1,200-s loss onset. Initial passage-capacity fraction $A_0$ is zero with probability $1/4$ and otherwise uniform on $[0,1]$. The first restoration delay $D_1$ is uniform on $[180,1200]\,\mathrm{s}$. Its intermediate capacity is $A_1=A_0+(1-A_0)U$, where $U$ is uniform on $[0,1]$, and the further delay $D_2$ to full restoration is uniform on $[120,900]\,\mathrm{s}$. The random quantities are independent apart from the dependence of $A_1$ on $A_0$. Thus, capacity is $A_0$ from onset to $1200+D_1$, $A_1$ until $1200+D_1+D_2$, and one thereafter. Unit draws on a 53-bit numerical grid are represented as exact fractions before affine transformations; they approximate the stated uniform distributions. Development-event truths are not inserted into the predictive sample.

Continuous cumulative-flow solutions supply the passage-count means, spatial mean densities and evaluation road inventories for each new history. Each 15-s count is drawn from a Poisson distribution with mean equal to its expected passage. Density observations follow a normal distribution centred on the continuous spatial mean, with scale $\sigma=0.005\,\mathrm{veh\,m^{-1}}$, truncated to $[0,k_j]$. Records are conditionally independent given the complete supply and traffic trajectory. One noisy observation stream per event is shared across the three prediction times and both observation designs. The count and density locations, temporal thinning and availability delays remain those specified above; executed phase history and the fixed future signal plan have the same information timing. Only available records enter inference, and evaluation supply and inventory truths remain separate from the observations.

The predictive distribution is a fixed importance approximation with uniform prior weights $1/32$, conditioned using the likelihood in equation (S13). No adaptive resampling changes the predictive histories. The three physical-road inventory fractions, current capacity loss and losses at 2,250, 2,450 and 2,650 s retain their previous definitions. Equation (S10) is applied with 32 atoms, equal weights within each component and weights of $1/3$ across components. Scores are first averaged over the three prediction times and two observation designs within a complete event, then equally across the four events. Central 95% marginal intervals and effective predictive support use the weighted cumulative distribution. If the complete available panel has zero likelihood under every predictive history, the conditioned distribution and score are unavailable; the unconditioned prior score remains defined.

### Early marginalization of unobserved capacity restoration

At the 1,270-s prediction time, all available traffic observations precede the earliest possible first restoration, 1,380 s. Under the ideal continuous restoration distribution, their likelihood depends on initial capacity $A_0$ but not on $(D_1,D_2,U)$ conditional on $A_0$. Hence $p(D_1,D_2,U\mid A_0,\mathcal O_{1270})=p(D_1,D_2,U)$. We retained the same 32 initial-loss values $q_i=1-A_{0i}$ and their unconditioned or observation-conditioned weights, replacing sampled future recoveries with the conditional marginal distribution in equation (S14). Current-state and severity distributions remained unchanged. The same four development events and both observation designs provided the comparison, averaged within each event; only the early future-loss marginals were replaced.

### Stratified sequential supply assimilation

For the first prescribed tuning event, sequential Monte Carlo inference treated the initially zero-capacity and positive-capacity components separately, retaining prior masses $\pi_0=1/4$ and $\pi_+=3/4$. The zero-capacity component has three active coordinates $(D_1,U,D_2)$, whereas the positive-capacity component also includes $A_0$. Each prediction time and observation scheme started from the corresponding component prior and used the full available-data likelihood in equation (S13). Component evidence estimates $\widehat Z_b$ determined their posterior masses,

$$
\widehat m_b=\frac{\pi_b\widehat Z_b}{\sum_c\pi_c\widehat Z_c}.
$$

These masses refer to capacity immediately after loss onset, not to closure at the prediction time. Likelihood calculations used continuous traffic solutions through the latest required measurement time; complete-horizon forecasts were evaluated for retained particles. Identical capacity histories at identical horizons shared forward calculations.

Within each component, adaptive likelihood tempering targeted conditional effective sample size $0.8N$, with resampling below effective sample size $0.5N$ and one Metropolis–Hastings move per particle at each temperature increment. The move mixed reflected Gaussian perturbations of the normalized latent coordinates, with independent coordinate draws and standard deviation 0.1, with prior-uniform proposals of probability 0.1. Temperature increments used 40 bisections and at most 16 increments. We compared $N=32$ and $64$ particles per component, giving 64 and 128 initial particles in total. The 32-particle initial sample was the prefix of the 64-particle sample within each component. The three prediction times and two observation schemes gave twelve inferred distributions and six particle-number pairs, each with the same seven normalized targets. Each marginal pair was compared by Wasserstein distance and the absolute differences of its central 95% interval endpoints, with bounds 0.02 and 0.05, respectively.

Independent calculations reproduced the traffic equations and inference transitions for all twelve distributions, but only 15 of 42 marginal comparisons met both numerical bounds. Thus, neither particle number establishes a numerically sufficient posterior reference for this tuning event. The [Source Data](figures/source_data_stratified_supply_particle_resolution.json) contain every marginal comparison, component probability, ancestral-diversity diagnostic and measured cost; evaluation truths and predictive scores were not used in this numerical comparison.

### Learned traffic-state and supply-loss estimation

The hybrid and data-only estimators receive identical available passage counts, optional density observations, incident reports and executed signal-phase histories at 1,270, 1,470 and 2,170 s. Their representation retains values, missing-record indicators and observation, availability and revision times. Counts are divided by nominal interval passage capacity, densities by jam density and times by 2,170 s. The known fixed signal plan is represented separately from delayed executed phases. Eight training supply-loss events provide 48 observation panels, and four distinct tuning events provide 24 panels. Training supervision comprises the seven normalized targets and the supply-history parameters, shared by both estimators. The unused initial-capacity coordinate under initial closure is omitted from supervision. Event identifiers and tuning targets are absent from prediction features.

The hybrid estimator fits centred ridge regressions to the initial-closure indicator and four transformed supply coordinates, with an unpenalized intercept and ridge coefficient one. Closure probability is bounded to [0.05,0.95]. The physically active coordinates have independent logistic-normal proposal distributions with predicted logit means bounded to [-6,6] and logit standard deviation 1.5. Training coordinates are bounded to [0.0001,0.9999] only for their logit transformation. The learned proposal is mixed with ten percent of the assumed supply prior and corrected as in equation (S15). Each of 32 proposed histories is decoded into nondecreasing passage capacity and propagated using the conservative cumulative-flow model, shared node flows, finite road storage and prescribed signals. The full available-data likelihood retains the truncated-density normalizer in equation (S13). Weighted decoded targets define the inventory, current-loss and future-loss marginals.

The data-only estimator fits seven centred ridge regressions using the same representation and coefficient one. Separate auxiliary regressions receive the shared supply supervision. Every panel of a training event is excluded together when calculating its residuals. Adding the complete 48-residual pool to a new linear prediction and restricting target values to [0,1] gives the empirical marginal distribution in equation (S16). Equal panel counts give equal residual mass to each training event. Both estimators retain the same seven targets and three equally weighted semantic score components. All predictions precede use of tuning targets; scores are averaged over prediction times and observation designs within each event, then equally over the four events. A hybrid sample with zero finite likelihood support has no conditioned distribution or score and is not omitted from the comparison.

### Observation equivalence during supply restoration

Let $\mathcal H$ be a set of capacity histories sharing the known road geometry, initially empty traffic state, demand, event onset, initial report and signal plans. For traffic model $M$ and observation scheme $d$, define the information available at prediction time $\tau$ by

$$
\mathcal O^{M,d}_{\tau}(h)=
\bigl(y_r^M(h):r\in\mathcal R_d,\ a_r\le\tau\bigr),\qquad
[h]^{M,d}_{\tau}=\{\widetilde h\in\mathcal H:
\mathcal O^{M,d}_{\tau}(\widetilde h)=\mathcal O^{M,d}_{\tau}(h)\}.
$$

Here $\mathcal R_d$ is the fixed count and density measurement schedule, $a_r$ is the availability time of record $r$, and $y_r^M$ is its value under the specified traffic model. Equality includes every available count increment and spatial mean density; an unavailable record contributes no value. A target $T^M$ is identifiable from these observations within $\mathcal H$ precisely when its image on the observation-equivalence class,

$$
\{T^M(\widetilde h):\widetilde h\in[h]^{M,d}_{\tau}\},
$$

contains a single value. A pair with equal observations and different target values would establish non-identifiability for this information set and target, independently of the inference algorithm.

The comparison at $\tau=1470\,\mathrm{s}$ concerns two histories with a closed internal passage from 1,200 to 1,424 s. One restores full capacity at 1,424 s, while the other remains closed until 2,100 s. The count and density schedules and availability delays remain as defined above. The primary continuous-model target is current finite-amplitude receiving blockage at J2 throughout the permitted-movement window $W=(1458,1470)\,\mathrm{s}$. It requires a zero downstream delayed receiving margin and $\widetilde q_2>R_{\mathrm{down}}$ throughout $W$, with $\widetilde q_2=\min\{S_{\mathrm{up}},Cp_2\}$. Its unserved sending opportunity is $\int_W(\widetilde q_2-q_2)\,dt$. This target concerns the current receiving constraint, rather than whether spillback occurred earlier or a historical first-arrival time; the opportunity integral is not a count of distinct blocked vehicles.

Observation equivalence and target images are evaluated separately for the continuous cumulative-flow model and the fixed 6.25-m/0.25-s cell transmission model. Continuous observations are compared as exact rational quantities, and numerical observations as equal recorded values within the same discretization. There is no equality criterion between the two models. Numerical discharge and receiving deficits over $W$, current physical-road inventories and local capacity loss are separate numerical targets; a diffused numerical tail is not assigned the continuous finite-amplitude blockage category. The comparison objective is to determine whether the available observations distinguish current supply restoration and its traffic consequences.

## Supplementary Equations

### Demand admission and unused service

Define potential cumulative service $J(t)=\int_0^t h(s)\,ds$, delayed arrivals $A(t)=F((t-T_f)_+)$ and the cumulative admission bound $B(t)=k_jwt$ for $t\le T_b$, or $B(t)=K+G(t-T_b)$ thereafter. The cumulative unadmitted demand $U$ and unused service $V$ satisfy

$$
U(t)=\max\left\{0,\sup_{0\le s\le t}[ds-B(s)]\right\},\qquad
V(t)=\max\left\{0,\sup_{0\le s\le t}[J(s)-A(s)]\right\},
\tag{S4}
$$

$$
F(t)=dt-U(t),\qquad G(t)=J(t)-V(t).
\tag{S5}
$$

Thus $U$ increases only when the admission bound is reached and planned demand exceeds receiving flow. Likewise, $V$ increases only when discharge reaches delayed arrivals and available service exceeds sending flow. Piecewise polynomial solutions preserve the full intervals of these relations. Independent evaluation checks continuity, capacity, phase permission, non-negative queue and receiving margin, vehicle conservation, and $0\le F-G\le K$ throughout each interval rather than only at observation times.

### Interior traffic states and interface position

Within the common causal domain, the Moskowitz function follows the Hopf–Lax cumulative kinematic-wave relation [1](https://arxiv.org/abs/1405.7080),

$$
N(x,t)=\min\{F(\tau),G(\eta)+k_j(L-x)\},\qquad
\tau=t-x/v,\quad \eta=t-(L-x)/w,
\tag{S6}
$$

with density $k=-N_x$. Before both boundary sources are causally available, reconstruction includes the empty initial condition. The region $\tau<0$ remains initially empty; $\tau\ge0$ with $\eta<0$ is determined by the entrance source. Zero discharge before first arrival does not imply that every interior location is empty.

Pairs of boundary source intervals contribute only within their physically reachable domain: $\tau\ge0$, $\eta\ge0$, $-T_f<\tau-\eta<T_b$ and $0<(v\tau+w\eta+L)/(v+w)\le T$. These restrictions retain the road interior and observation period. A candidate source pair may have an empty active domain.

Writing $D=F(\tau)-G(\eta)-k_j(L-x)$, the entrance source is active for $D<0$ and the downstream source for $D>0$. Their equal-value interface has $D=0$. For this example,

$$
D_x=k_j-\frac{F'(\tau)}{v}-\frac{G'(\eta)}{w}
\ge\frac{C-d}{v}=\frac{9}{416}\,\mathrm{veh\,m^{-1}}>0.
\tag{S7}
$$

This inequality makes the equal-value interface unique at each applicable time. Its two density limits are $F'(\tau)/v$ and $k_j-G'(\eta)/w$. The downstream state is strictly congested only when $G'(\eta)<C$; equality gives the critical state. In smooth portions, interface speed follows $(q_+-q_-)/(k_+-k_-)$, where minus and plus denote the upstream and downstream flow and density traces. Contact at $x=0$ or $x=L$ is distinguished from a strictly interior front.

### Density error measures

For the first-red profiles, integrated absolute error is $E_{\mathrm{full}}(t)=\int_0^L|k_{\Delta x}(x,t)-k_{\mathrm{ref}}(x,t)|\,dx$, where $k_{\Delta x}$ is piecewise constant within each cell. The reference step is integrated separately on both sides of its exact front; averaging the step within a cell before taking the absolute difference would conceal subcell errors. Position and profile errors are maximized over the three specified times.

For the full observation period, the comparison at 10-s intervals instead uses projected reference densities,

$$
\bar k_i(t)=\frac{N(z_i,t)-N(z_{i+1},t)}{\Delta x},\qquad
E_{\mathrm{proj}}(t)=\sum_i\Delta x\,|k_i(t)-\bar k_i(t)|,
\tag{S8}
$$

where $z_i,z_{i+1}$ are cell boundaries. This is the error against exact cell averages, not the full continuous-field absolute error. Both density error measures have units of vehicles.

### Finite posterior and marginal probability score

Let $\mathcal O_t$ contain only observations available at prediction time $t$, with observed value $y_r$, candidate mean $\mu_{jr}$ and fixed working scale $\sigma_r$. For prior probabilities $p_j=1/8$, the posterior weights are

$$
w_j(t)=\frac{p_j\exp\!\left[-\frac12\sum_{r\in\mathcal O_t}
\left(\frac{y_r-\mu_{jr}}{\sigma_r}\right)^2\right]}
{\sum_{\ell=1}^{8}p_\ell\exp\!\left[-\frac12\sum_{r\in\mathcal O_t}
\left(\frac{y_r-\mu_{\ell r}}{\sigma_r}\right)^2\right]}.
\tag{S9}
$$

This diagonal Gaussian likelihood is a working observation model. The weights are calculated after subtracting the largest log weight, leaving their normalized values unchanged. Predictive distributions for each scalar state, severity or recovery target use the corresponding eight candidate values with these weights.

For scalar target $z$ and predictive atoms $z_j$, the continuous ranked probability score (CRPS) [2](https://doi.org/10.1198/016214506000001437) and the combined score are

$$
\begin{aligned}
\operatorname{CRPS}(z;\mathbf z,\mathbf w)
&=\sum_{j=1}^{8}w_j|z_j-z|
-\frac12\sum_{j=1}^{8}\sum_{\ell=1}^{8}w_jw_\ell|z_j-z_\ell|,\\
\mathcal S
&=\frac13\sum_{c\in\{\mathrm{state},\mathrm{severity},\mathrm{recovery}\}}
\frac1{m_c}\sum_{r=1}^{m_c}\operatorname{CRPS}(z_{cr};\mathbf z_{cr},\mathbf w),
\qquad (m_{\mathrm{state}},m_{\mathrm{severity}},m_{\mathrm{recovery}})=(3,1,3).
\end{aligned}
\tag{S10}
$$

All scored quantities are dimensionless. Equation (S10) is the score of the weighted discrete cumulative distribution, without a finite-ensemble correction. Central 95% marginal intervals use its 0.025 and 0.975 quantiles, with actual target containment evaluated inclusively at the interval endpoints. Effective predictive support is $1/\sum_jw_j^2$.

### Target error under observational equivalence

Consider two admissible supply histories $h_0,h_1$ in the same observation-equivalence class at a fixed prediction time and within one traffic model. For a scalar target, write $T_i=T(h_i)$ and $\Delta_T=|T_1-T_0|$. Every estimate $z=\widehat T(y)$ based on their common observation vector satisfies

$$
\max\{|z-T_0|,|z-T_1|\}\ge\frac{\Delta_T}{2},
\qquad
\operatorname{diam}\{T(h):h\in[h_0]^{M,d}_{\tau}\}\ge\Delta_T.
\tag{S11}
$$

The first inequality follows from $\Delta_T\le |z-T_0|+|z-T_1|$. The pair midpoint $(T_0+T_1)/2$ attains the first bound on the two-history subset. Any interval containing both attainable values must have length at least $\Delta_T$. If an estimator adds randomization independent of the supply history, its output $Z$ has the same distribution at the common observation vector. Taking expectations of the triangle inequality gives $\max_i\mathbb E|Z-T_i|\ge\Delta_T/2$, without assigning probabilities to the histories.

Current capacity loss $L(h)=1-a(\tau)$ additionally lies in $[0,1]$ for every admissible history. At the observation vector constructed here, the equivalent pair attains zero and one. The complete marginal target image therefore has minimum zero, maximum one and diameter one, and

$$
\inf_{z\in\mathbb R}\ \sup_{h\in[h_0]^{M,d}_{\tau}}|z-L(h)|=\frac12.
\tag{S12}
$$

The endpoints give the lower bound; $z=1/2$ has error at most $1/2$ for every admissible history. Independent randomization cannot reduce the corresponding minimax expected absolute error. This establishes the extrema and minimum covering interval for current capacity loss, not that every intermediate loss value is attainable. For the continuous current J2 category, the two equivalent histories have opposite labels: a deterministic classifier cannot classify both correctly, and a randomized classifier has worst-case error probability at least $1/2$ over the pair.

Road inventories are normalized by the full physical-road jam storage of $75/2$ vehicles, including both computational halves of the third road. Continuous quantities retain exact rational arithmetic. Numerical bounds use the literal recorded binary64 inventories as separate target values; their rational representation preserves those values without identifying them with exact continuous traffic states.

### Poisson and bounded-density observation likelihood

For predictive history $h_j$, let $\lambda_{jr}$ be its expected passage in count interval $r$ and $\kappa_{jr}$ its mean density in measurement zone $r$. Write $\mathcal C_\tau$ and $\mathcal D_\tau$ for the count and density records available at prediction time $\tau$. With standard normal density $\phi$ and cumulative distribution $\Phi$, the likelihood and normalized importance weights are

$$
\begin{aligned}
\mathcal L_j(\tau)
&=\prod_{r\in\mathcal C_\tau}
\frac{e^{-\lambda_{jr}}\lambda_{jr}^{y_r}}{y_r!}
\prod_{r\in\mathcal D_\tau}
\frac{\phi((y_r-\kappa_{jr})/\sigma)}
{\sigma\,[\Phi((k_j-\kappa_{jr})/\sigma)-\Phi(-\kappa_{jr}/\sigma)]},\\
w_j(\tau)
&=\frac{p_j\mathcal L_j(\tau)}
{\sum_{\ell=1}^{32}p_\ell\mathcal L_\ell(\tau)},
\qquad p_j=\frac1{32},\quad j=1,\ldots,32.
\end{aligned}
\tag{S13}
$$

The count observations are non-negative integers and density observations lie in $[0,k_j]$. A zero Poisson mean assigns probability one to a zero count and zero to a positive count. The density normalizer is retained, including at zero and jam-density means. Conditional independence is an assumption of the synthetic observation model. The weights are evaluated in log space, subtracting the largest finite log weight before normalization.

### Early recovery mixture and analytical probability score

For future time $1200+\delta$, with $x_+=\max(x,0)$, the ideal continuous restoration probabilities are

$$
P_1(\delta)=\frac{(\delta-180)_+-(\delta-1200)_+}{1020},
\qquad
P_F(\delta)=\frac{(\delta-300)_+^2-(\delta-1080)_+^2-(\delta-1320)_+^2+(\delta-2100)_+^2}
{2\cdot1020\cdot780}.
$$

The probabilities of no, intermediate and full restoration are $w_N=1-P_1$, $w_I=P_1-P_F$ and $w_F=P_F$, respectively. For initial loss $q>0$, future loss has an atom at $q$ with probability $w_N$, a uniform distribution on $[0,q]$ with probability $w_I$, and an atom at zero with probability $w_F$. For initial-loss weights $\pi_i$, either the original prior or its early conditioned weights, the marginal cumulative distribution and CRPS for future truth $r\in[0,1]$ are

$$
\begin{aligned}
F_\delta(z\mid q)
&=\begin{cases}
0,&z<0,\\
w_F+w_Iz/q,&0\le z<q,\\
1,&z\ge q,
\end{cases}\qquad(q>0),\\
H_\delta(z)&=\sum_{i=1}^{32}\pi_iF_\delta(z\mid q_i),\\
\operatorname{CRPS}(r;H_\delta)
&=\int_0^1\left[H_\delta(z)-\mathbf 1_{\{z\ge r\}}\right]^2\,dz.
\end{aligned}
\tag{S14}
$$

For $q=0$, the distribution is a single atom at zero. Between the distinct breakpoints $0,q_i,1$, the mixture CDF is affine and its jumps retain the point masses. Inserting $r$ among the breakpoints gives a finite analytical score calculation: if the CDF minus the observed step on an interval of width $h$ is $\alpha+\beta u$, its squared integral is $\alpha^2h+\alpha\beta h^2+\beta^2h^3/3$. Marginal quantiles are $\inf\{z:H_\delta(z)\ge p\}$, retaining atoms when their jumps cross the specified probability. Each of the three future marginals is scored separately before averaging; this does not impose independence on the common recovery history.

### Conditional supply proposal and direct target marginals

For input representation $x$ and supply parameters $\theta$, let $q_{\mathrm L}(\theta\mid x)$ denote the learned proposal and $p(\theta)$ the assumed supply prior. The mixture proposal and normalized importance weights are

$$
q_x(\theta)=0.9q_{\mathrm L}(\theta\mid x)+0.1p(\theta),\qquad
\widetilde w_j=\frac{p(\theta_j)\mathcal L(\mathcal O_\tau\mid\theta_j)}{q_x(\theta_j)},\qquad
w_j=\frac{\widetilde w_j}{\sum_{\ell=1}^{32}\widetilde w_\ell}.
\tag{S15}
$$

The prior assigns probability $1/4$ to initial closure and $3/4$ to nonzero initial capacity. Conditional unit coordinates are independent uniforms. Probability densities are taken relative to the three-dimensional coordinate measure on the closure branch and the four-dimensional measure on the nonzero branch, together with counting measure on the branch indicator. The absent initial-capacity coordinate contributes neither a density nor a label under closure. The full mixture mass-density, including branch probability and logistic-normal Jacobians, appears in the denominator. Numerical sampling approximates the stated continuous laws.

For scalar target $k$, let $e_i$ be the event containing training panel $i$, $\widehat f_k$ the full-training ridge prediction and $\widehat f_k^{(-e_i)}$ its fit without any panel from event $e_i$. The data-only marginal distribution is

$$
r_{ik}=y_{ik}-\widehat f_k^{(-e_i)}(x_i),\qquad
F_k(z\mid x)=\frac1{48}\sum_{i=1}^{48}
\mathbf 1\!\left\{\operatorname{clip}_{[0,1]}[\widehat f_k(x)+r_{ik}]\le z\right\}.
\tag{S16}
$$

Equation (S10) scores each marginal before within-component and between-component averaging. Effective hybrid support is $1/\sum_jw_j^2$; it describes weight concentration, not the number of independent events or accuracy of posterior coverage.

### Finite marginal candidate ranges

For each of the eight conservative-estimator predictions at 2,170 s, we compared the seven scalar truths with nested ranges of the original 32 supply proposals. Set $A$ contains all proposals with completed traffic solutions, $L$ contains those with finite log prior density, proposal density and observation likelihood, and $W$ contains those retaining a strictly positive normalized numerical weight. For each scalar target and each set, its range is the closed interval from the smallest to the largest candidate value. Comparisons use the original numerical values and include the interval endpoints.

Each truth belongs to one of five mutually exclusive categories: outside the range of $A$; within that range but outside the range of $L$; within the range of $L$ but outside the range of $W$; within the range of $W$ but outside its original central 95% marginal interval; or inside that interval. A zero observation likelihood is distinct from a finite log importance weight that becomes zero after numerical normalization. The latter is numerical underflow rather than zero likelihood. These comparisons leave the original traffic solutions, likelihoods, importance weights, predictions and scores unchanged.

### Storage criteria with pulsed flow and propagation memory

At closure onset, the downstream prefixes from J2 and J1 to the internal passage were empty. Their remaining storage capacities were $K_2=75/4$ and $K_1=225/4$ vehicles, with backward travel times $b_2=30$ and $b_1=90\,\mathrm{s}$. With $d=75/416\,\mathrm{veh\,s^{-1}}$, the reflected mean-demand queue and its storage pressure are

$$
Q_\delta(t)=\max_{t_0\le s\le t}\int_s^t[d-c_\delta(u)]\,du,
\qquad E^{\mathrm{mean}}_{j,\delta}(t)=Q_\delta(t)-K_j,
\quad t\ge t_0.
\tag{S17}
$$

Let $F_j^0$ be undisturbed cumulative passage through signal $j$ and $A_I^0$ undisturbed cumulative arrival at the internal passage, where the undisturbed solution has no queue at that passage. The infinite-buffer discharge approximation and associated delayed storage pressure are

$$
D_\delta(t)=\inf_{0\le s\le t}\left\{A_I^0(s)+\int_s^t c_\delta(u)\,du\right\},
\qquad E^{\mathrm{phase}}_{j,\delta}(t)=F_j^0(t)-D_\delta(t-b_j)-K_j.
\tag{S18}
$$

The second criterion preserves pulsed arrivals and backward propagation delays, whereas equation (S17) uses mean demand. Both apply the same green and positive-undisturbed-discharge eligibility condition. Equation (S18) does not recursively resolve the disturbed corridor or give an exact receiving theorem across the intermediate signal.

Define $Q_{p,\delta}=A_I^0-D_\delta$ and $N_j^0=F_j^0-A_I^0$, with $N_j^0(t_0)=0$ in these scenarios. The intermediate pressure is $E^{\mathrm{instant}}_{j,\delta}=F_j^0-D_\delta-K_j$. The exact difference between the delayed and mean-demand pressures is

$$
E^{\mathrm{phase}}_{j,\delta}(t)-E^{\mathrm{mean}}_{j,\delta}(t)
=\big[Q_{p,\delta}(t)-Q_\delta(t)\big]
+\big[N_j^0(t)-N_j^0(t_0)\big]
+\big[D_\delta(t)-D_\delta(t-b_j)\big].
\tag{S18a}
$$

The terms are the change from mean to pulsed backlog, the change in undisturbed prefix inventory, and the retarded-departure contribution. The last term is exactly $E^{\mathrm{phase}}-E^{\mathrm{instant}}$; it is nonnegative because cumulative departure is nondecreasing.

### Complete demand accounting and reductions in signal service

Consider an initially empty serial FIFO corridor with common fixed triangular fundamental diagrams, a common external supply-loss history and a fixed cumulative attempted demand $A(t)$, extended by zero to $t<0$. All attempted travellers remain in the population: demand awaiting admission forms an external FIFO queue and may enter later. Let $F_0^\pi(t)$ and $E^\pi(t)$ be cumulative admission and exit under policy $\pi$, and let $T_{\mathrm{ff}}$ be the common unconstrained travel time. External waiting inventory and total unfinished demand are respectively $A-F_0^\pi$ and $A-E^\pi$. A finite-horizon delay measure is

$$
D_H^\pi=\int_0^H\left[A(t-T_{\mathrm{ff}})-E^\pi(t)\right]\,dt,
\qquad \overline D_H^\pi=\frac{D_H^\pi}{A(H)},\quad A(H)>0.
\tag{S19}
$$

For a traveller attempting entry at $a$ and exiting at $e\ge a+T_{\mathrm{ff}}$, the contribution to $D_H^\pi$ is $[\min(e,H)-a-T_{\mathrm{ff}}]_+$, taking $e=+\infty$ for a journey unfinished at $H$. Thus equation (S19) retains the delay already incurred beyond free-flow completion, including a lower bound on eventual delay for unadmitted and unfinished journeys. Its denominator is common attempted demand, not policy-dependent admissions or completed trips. The endpoint itself contains no subtraction of a comparator.

Suppose the only policy action reduces the prescribed signal-service limit pointwise, $0\le c_i^\pi(t)\le c_i^0(t)$ at every controlled boundary, with all other services unchanged. There is no compensating green at another time, competing movement, diversion or route change. For work-conserving link transmission and cell transmission solutions under these conditions, all boundary cumulative flows satisfy $N_i^\pi(t)\le N_i^0(t)$. In particular,

$$
E^\pi(t)\le E^0(t),\qquad
D_H^\pi-D_H^0=\int_0^H[E^0(t)-E^\pi(t)]\,dt\ge0.
\tag{S20}
$$

A direct discrete proof uses cumulative flow rather than componentwise density order. For initially empty equal-length cells, $\rho_i^n=(N_{i-1}^n-N_i^n)/\Delta x$. With $\alpha=v\Delta t/\Delta x$, $\beta=w\Delta t/\Delta x$, cell storage $K=k_j\Delta x$ and an interface service limit $c_i^n\le C$, the conservative Godunov update becomes

$$
N_i^{n+1}=\min\left\{
(1-\alpha)N_i^n+\alpha N_{i-1}^n,
(1-\beta)N_i^n+\beta N_{i+1}^n+\beta K,
N_i^n+\Delta t\,c_i^n
\right\}.
\tag{S21}
$$

The CFL conditions $\alpha,\beta\le1$ make every coefficient non-negative. At an entrance retaining waiting demand, the analogous update is the minimum of $A^{n+1}$, the receiving expression and the entrance service increment; the exit uses the sending expression and common exit service. Every update is therefore nondecreasing in the preceding cumulative flows and service limits. Induction from the common zero state establishes equation (S20) on the grid.

For the continuous model, number links $1,\ldots,m$, with boundary $i$ between links $i$ and $i+1$. The cumulative sending and receiving upper bound at an internal boundary is

$$
M_i(t)=\min\{N_{i-1}(t-T_{f,i}),\ N_{i+1}(t-T_{b,i+1})+K_{i+1}\},
\qquad
N_i(t)=\inf_{0\le s\le t}\left\{M_i(s)+\int_s^t c_i(u)\,du\right\}.
\tag{S22}
$$

Here $c_i$ includes the fixed capacities of the adjacent links as well as the prescribed node permission. The entrance upper bound is $\min\{A(t),N_1(t-T_{b,1})+K_1\}$, and the exit upper bound is $N_{m-1}(t-T_{f,m})$; cumulative histories are zero before time zero. These min-plus service expressions are nondecreasing in their cumulative upper bounds and in every service integral. All free-flow and backward-wave travel times are strictly positive. Induction over intervals no longer than their minimum therefore orders every delayed upper bound, and hence every boundary cumulative flow, giving the continuous comparison in equation (S20). The argument is pathwise and also applies to feedback restrictions based only on currently available information, provided their realized service remains pointwise below the reference schedule. A restriction may leave cumulative exit unchanged; strict deterioration is not required.

### Cumulative count uncertainty and road inventory

We constructed conservative road-inventory intervals from the count-only observations of the first tuning event at 1,270, 1,470 and 2,170 s. The three panels contained 15, 23 and 51 available 15-s counts, respectively, drawn from one shared stream. The simultaneous family comprised the 51 distinct counts and nine channel-wise sums over non-overlapping measured intervals, one sum per channel and prediction time. Pooling used only measurements already available at the corresponding prediction time.

For a Poisson count $Y=y$ with mean $\lambda$, inversion of the tail bounds $\Pr\{Y-\lambda\ge\sqrt{2\lambda t}+t\}\le e^{-t}$ and $\Pr\{\lambda-Y\ge\sqrt{2\lambda t}\}\le e^{-t}$ gives the conservative limits

$$
L(y)=\begin{cases}0,&y\le8,\\y-\sqrt{16y-64},&y>8,\end{cases}
\qquad
U(y)=\begin{cases}8,&y=0,\\y+8+\sqrt{64+16y},&y>0.\end{cases}
\tag{S24}
$$

The zero-count upper limit follows directly from $\Pr_\lambda(Y=0)=e^{-\lambda}$. Taking $t=8$ bounds the probability of any mean falling outside its interval by $120e^{-8}<0.05$ across all 60 quantities, without assuming independence between overlapping sums or prediction times. Poisson additivity within a sum uses the conditional independence of the specified synthetic observation model. Square roots are rounded upwards to multiples of $10^{-6}$ and the interval expanded by $n2^{-40}$ vehicles on each side, where $n$ is its number of counts, to include conversion of the exact passage means to binary64. Negative lower limits are replaced by zero.

Let $B_i(t)$ denote the five cumulative boundary passages, and let $K_i$, $f_i$ and $b_i$ be segment storage, free-flow time and backward-wave time. Both comparisons impose initially zero cumulative flows, non-negative increments bounded by the known demand or signal-service integral, and $0\le B_{i-1}(t)-B_i(t)\le K_i$. An observed interval bounds the corresponding cumulative increment. For a channel-wise sum, its lower limit also bounds the increment from the first measured interval's start to the last interval's end; the upper limit is augmented by permitted service in the unobserved gaps. The second comparison additionally imposes $B_i(t)\le B_{i-1}(t-f_i)$ and $B_{i-1}(t)\le B_i(t-b_i)+K_i$ wherever the required times are represented, with zero pre-initial cumulative history. Both use the same time set: zero, the prediction time, all visible count endpoints and their non-negative single backward shifts by 9, 18, 30 and 60 s. Fixed signal plans are assumed known and unchanged.

Each inequality has the form $B_v-B_u\le c_{uv}$. Shortest paths in this finite difference-constraint graph give inventory bounds $-d(a,b)\le B_a-B_b\le d(b,a)$ for a road's entrance $a$ and exit $b$. Feasible potentials and tight paths independently establish these finite-graph extrema; the two halves of the third road are combined. All six graphs were nonempty. Every individual and pooled mean interval contained its continuous reference mean, and all 18 inventory intervals contained their reference inventory. Nevertheless, every inventory interval was exactly $[0,75/2]$ vehicles. Adding propagation constraints reduced none of the nine paired interval widths. Complete inventory values and intervals are provided in Source Data (`source_data_cumulative_count_envelope.json`).

These are outer confidence sets under the prescribed continuous physics and synthetic count-error model. Necessary flow constraints do not enforce every work-conserving relation, so their feasible cumulative values need not form realizable traffic histories. The uninformative ranges therefore combine observation uncertainty and physical relaxation; they are neither full identifiability bounds nor joint histories adequate for competing-traffic intervention. One event's containment is not an empirical calibration assessment, and the Poisson assumption is not a measured real-detector error law.

### Spatial support and age of local density observations

We combined the preceding count intervals with the latest available observation from each of the two 25-m density zones. Selection used measurement and availability times, not density values. At the three prediction times, the B observations were 10, 60 and 10 s old, and the C_UP observations were 70, 45 and 70 s old. Their respective footprints are [100,125] m in the second road and [75,100] m in the third physical road; both roads are 250 m long. A local mean is not a whole-road density.

For a road of length $L$ and jam density $k$, suppose the mean density on $[a,b]$ at time $s$ belongs to $[\ell,u]$. The triangular flux satisfies $0\le q\le v\rho$ and $q\le w(k-\rho)$. Vehicles move downstream, whereas vacancy density $\eta=k-\rho$ obeys $\partial_t\eta-\partial_xq=0$ and moves upstream at speed no greater than $w$. The vehicles initially in the observed zone cannot leave the road before $s+(L-b)/v$, and its vacancies cannot leave before $s+a/w$. Shared flux at the internal capacity-limited point preserves both balances. Let $\mathcal C_{\rm out}(r,t)$ and $\mathcal C_{\rm in}(r,t)$ be the integrals of the known exit and entrance service upper bounds, respectively, with zero integral when $r\ge t$. Conservation of these two initial populations gives

$$
\max\!\left\{0,(b-a)\ell-\mathcal C_{\rm out}\!\left(s+\frac{L-b}{v},t\right)\right\}
\le N(t)\le
\min\!\left\{kL,kL-(b-a)(k-u)+\mathcal C_{\rm in}\!\left(s+\frac{a}{w},t\right)\right\}.
\tag{S25}
$$

The synthetic density law is a normal distribution with location equal to the physical spatial mean and $\sigma=0.005\,\mathrm{veh\,m^{-1}}$, truncated to $[0,k]$. Its location is not the mean after truncation. We used $[y-4\sigma-\epsilon,y+4\sigma+\epsilon]\cap[0,k]$, where $\epsilon=2^{-40}\,\mathrm{veh\,m^{-1}}$ includes numerical location conversion. The truncation probability is at least $\Phi(30)-1/2>0.49$, so the Gaussian tail bound limits each density interval's failure probability to $(200/49)e^{-8}$. Combining the six predetermined density records with the 60 count quantities bounds their joint failure probability by $(120+1200/49)e^{-8}<0.05$. This bound does not require independence across the resulting intervals.

At 1,270 and 2,170 s, the B records' vehicles could reach J2 after 9 s, but J2 remained red over the remaining interval; their vacancies required at least 24 s to reach the entrance. Equation (S25) therefore retained both local vehicle and vacancy bounds. Intersecting with the count ranges changed the second-road inventory interval from [0,37.5] to [0,34.25730849] vehicles at 1,270 s and to [3.00565467,37.5] vehicles at 2,170 s, reducing widths by 3.24269151 and 3.00565467 vehicles. The other seven road–time intervals remained [0,37.5]. All six density intervals contained their reference spatial means, and all nine combined inventory intervals contained their reference inventories. Complete paired intervals accompany the Source Data (`source_data_lagged_density_bounds.json`).

These results concern one tuning event under the specified continuous dynamics and synthetic error law. The two reduced marginal ranges do not establish exact identification, empirical calibration, a joint set of realizable histories or an intervention guarantee. Older local observations can lose the restrictions supplied by their spatial support as vehicles and vacancies leave the road. The transport bounds assume the stated homogeneous fundamental diagram and no unmodelled within-road sources or sinks; they provide no additional guarantee for current supply loss or future restoration.

### Independent evaluation of inventory ranges

We evaluated the preceding inventory procedures on 256 newly drawn supply-loss events, separate from the eight training and four tuning events. The supply distribution, continuous traffic dynamics and synthetic observation laws were those specified under “Supply loss inference under an assumed event distribution”; no events were selected or replaced according to their supply severity, traffic response or noisy measurements. Supply and observation draws used separate random streams. All methods and the sample size were specified before these events were generated. The comparison comprised the physical storage range $[0,37.5]$ vehicles, the count-derived ranges with signal-service and propagation constraints, and their intersections with equation (S25). Each event supplied one common observation stream at 1,270, 1,470 and 2,170 s, with the same 51 distinct counts, nine pooled quantities and six time-selected density measurements. Evaluation inventories were used only after construction of all three prediction-time ranges. Current capacity loss and losses at the three future times retained the full range $[0,1]$ and were excluded from the inventory-width comparison.

The primary outcome was simultaneous containment of all three road inventories at all three prediction times within an event. Two-sided 95% Clopper–Pearson intervals used the 256 independent events, not the 2,304 dependent road–time targets. The analytical failure bound $(120+1200/49)e^{-8}$ applies to this nine-target event outcome under the declared observation law, rather than simultaneous coverage of the entire sample. Empty sets were assigned non-containment and undefined width; widths were averaged over nonempty ranges with their denominator reported. Paired width differences first averaged the nine storage-normalized widths within an event, then averaged over events with all nine ranges nonempty for both methods. All 256 events were evaluable and no empty sets occurred.

**Supplementary Table 3 | Independent inventory-range evaluation.** Width is divided by the 37.5-vehicle storage capacity. Each method has 2,304 nonempty road–time ranges. Simultaneous containment requires all nine targets in the same event; the confidence interval is for that event-level probability. Complete aggregate and event-level results accompany the [Source Data](figures/source_data_inventory_outer_evaluation.json).

| Inventory information | Events with all nine targets contained | 95% confidence interval | Events with an empty set | Mean normalized width | Ranges equal to full storage |
|---|---:|---:|---:|---:|---:|
| Physical storage only | 256/256 | [0.985694, 1] | 0/256 | 1.00000000 | 2,304/2,304 |
| Counts, signal service and propagation | 256/256 | [0.985694, 1] | 0/256 | 0.99979663 | 2,232/2,304 |
| Counts plus lagged local density | 256/256 | [0.985694, 1] | 0/256 | 0.98176033 | 1,788/2,304 |

Across all 256 eligible event pairs, counts reduced mean normalized width relative to storage alone by 0.00020337. Adding local density reduced it by a further 0.01803630, giving a total reduction of 0.01823967 relative to storage alone. The additional density information was localized to the second road at 1,270 and 2,170 s: its mean normalized widths changed from 0.99895448 to 0.91610541 and from 0.99926885 to 0.91979126, respectively. The density-augmented ranges were narrower than full storage for all 256 events at each of these two targets. Density provided no additional narrowing for the other seven road–time targets. All three roads retained full-storage ranges at 1,470 s under both observation-based methods. Thus, simultaneous containment was accompanied by broad ranges, including perfect containment from the uninformative storage-only comparator.

### Observation uncertainty and benefit to competing traffic

At an issue time $\tau$, let $h$ specify the spatial traffic state and the subsequent exogenous supply and attempted-demand histories of all affected movements over a common horizon. Consider a nonempty outer set $\mathcal U_\tau(y)$ containing the true history, given the available observations $y$. Future histories are alternatives for evaluating a decision, not information supplied to the decision rule. An action or nonanticipating programme $u$ and its reference $u_0$ use the same available information and belong to a specified legal signal-action class.

For each affected traffic group $g$, define $\Delta J_g(u,h)=J_g(u,h)-J_g(u_0,h)$ using the same exogenous history, admission convention and full attempted-demand population. Fixed attempted-demand weights define the total. A conservative sufficient condition for a total improvement of at least $\delta>0$ without increasing any group's loss is

$$
\sup_{h\in\mathcal U_\tau(y)}\Delta J_{\mathrm{total}}(u,h)\le-\delta,
\qquad
\sup_{h\in\mathcal U_\tau(y)}\Delta J_g(u,h)\le0\quad\text{for every }g,
\tag{S23}
$$

together with all hard signal and safety constraints holding for every history in the set. The conclusion follows by evaluating the inequalities at the true history. Positive group tolerances would instead describe explicitly permitted increases. If $J$ uses equation (S19), the conclusion concerns the finite-horizon delay lower bound, not eventual completed-trip delay.

This condition is sufficient rather than necessary. An empty feasible set indicates model–observation incompatibility; failure to support an action on a nonempty set does not prove that effective intervention is impossible. Finite candidate ranges and separate marginal intervals do not establish a joint-history enclosure. In particular, different receiving states under identical observations need not favour different actions. Retaining the reference schedule also does not establish its safety. The present measurement results do not yet provide the required joint enclosure. The following competing-movement comparison instead evaluates two prescribed futures sharing the same known history.

### Committed service redistribution under uncertain clearance

We retained the three 250-m main roads and the capacity-limited point halfway along the third road, and added a crossing path of two 250-m roads at each signal. All paths shared the stated triangular fundamental diagram and empty initial condition. They interacted only through mutually exclusive signal permissions, with no turns or shared downstream lanes. Each path was propagated continuously from time zero using the link transmission model. Fourteen distinct path solutions combined into twelve complete network scenarios; identical components were reused exactly.

The 60-s cycle had main and crossing displayed greens of 25 s each, separated in both directions by 3.5 s of yellow and 1.5 s of all-red. No new entry occurred during clearance intervals or the first 2 s of green. Baseline effective green was therefore 23 s for each movement. Offsets at J1 and J2 remained 0 and 18 s. The clearance choices used the engineering relationships in the FHWA timing manual [4]: at a speed of $125/9$ m/s, level grade, reaction time 1 s and deceleration 3.048 m/s², the yellow calculation gives about 3.278 s; a 14-m crossing width and 6-m vehicle give 1.44 s of clearance travel. Values were rounded upwards to the prescribed intervals. Displayed-green bounds were 15–35 s. These are synthetic assumptions, not measurements of an operating junction. Finite-storage blocking of permitted movements has also been considered in capacity-aware signal control [5]; the present comparison concerns clearance uncertainty and distributional consequences of a fixed transfer.

Let $C=25/52$ veh/s and $c_0=23C/60$. Constant main-direction attempted demand was $0.85c_0=391/2496$ veh/s. Both crossing directions had demand $0.50c_0=115/1248$ or $0.95c_0=437/2496$ veh/s. A complete main-road blockage began at 1,200 s and ended at either 1,500 or 2,100 s, immediately restoring full capacity. The horizon was 5,400 s. The two histories were identical through the commitment time, 1,470 s; future clearance was not available. Three predetermined schedules applied to J2's cycle [1,518,1,578) s: unchanged displayed greens (25,25), a transfer to the crossing movement (17,33), and a transfer towards the main direction (33,17). Other cycles and J1 were unchanged. The commitment was not revised using clearance information arriving before implementation.

Independent evaluation checked phase permission, sending and receiving restrictions, finite storage, shared boundary flow and exact demand accounting on all fourteen components, using 23,478 joint intervals. Eleven pair comparisons checked common cumulative-flow prefixes through commitment or implementation, as appropriate. All twelve network cases and thirty-six traffic-group records were retained. For each group, the eleven quantities defined in the attempted-demand accounting were obtained both by joint-cut integration and by cumulative-flow increment time moments. The main and crossing free-flow times were 54 and 36 s. Network cost was the sum of raw group vehicle-seconds divided by the fixed total attempted demand, not an unweighted mean of directional costs.

Relative to unchanged service under the same future, a transfer was classified as conditionally beneficial only if total delay lower bound decreased strictly and no group increased its delay lower bound, unadmitted demand or unfinished demand. Comparisons used exact rational values. All eight non-default paired comparisons left unadmitted and unfinished demand unchanged in every group. Under the later clearance, both loads benefited from transferring green to the crossing movement, reducing total loss by 30.095 and 72.694 vehicle-seconds. Under earlier clearance, that transfer instead increased total loss by 4,731.676 and 4,689.078 vehicle-seconds. The reverse transfer reduced total loss after earlier clearance by 4,145.320 and 3,425.153 vehicle-seconds but increased crossing loss by 37.391 and 757.559 vehicle-seconds; under later clearance, these crossing increases were uncompensated by any main-direction reduction. The intersection of beneficial non-default actions across the two futures was empty at both loads. Complete exact directional and network quantities accompany the Source Data (`source_data_competing_service.json`).

Inventory and permitted-green diagnostics clarify this result. After earlier clearance, the crossing-directed transfer increased maximum first-road main-direction inventory from 18.904 to 22.750 vehicles. The reverse transfer increased high-load J2 crossing entrance-road inventory from 9.629 to 12.923 vehicles. None exceeded its physical storage. During continued closure, J2's receiving-restricted interval within the altered cycle lasted 23, 15 and 31 s for unchanged, crossing-directed and main-directed service, respectively, although the main-direction loss endpoints were identical. Shortening a blocked green shortened the opportunity to count receiving restriction; it did not demonstrate removal of the queue. Main-direction unadmitted demand under the later clearance remained $211645/2496$, approximately 84.794 vehicles, under every action.

### Supply-status messages before service implementation

We evaluated a finite information replay of these same traffic outcomes, allowing one revised decision at 1,517 s, one second before implementation. All schedules have identical cumulative flows before 1,518 s, so selecting a schedule at the new deadline retains its original complete trajectory without splicing solutions. Four information conditions were compared: the original commitment at 1,470 s; an exact status observed and delivered at 1,517 s; an exact status observed at 1,457 s and delivered at 1,517 s; and no delivered message. The 60-s message age corresponds to one signal cycle. These conditions represent prescribed information regimes, not observed communication delays.

A message contains its observation time, availability time and whether local supply is closed or restored. Only messages available by the decision enter the choice. A candidate history is compatible if its supply status at the observation time agrees with the message; supply is restored at and after the specified clearance time. Missing or late messages impose no new restriction. The rule uses the known load, the compatible histories and all three schedules' model-conditional outcomes, without the actual future identifier. A transfer is selected only if it strictly reduces the total delay lower bound and increases none of the three loss endpoints for any direction in every compatible history. If neither transfer meets these conditions, the reference schedule is retained. An empty compatible set instead denotes model–message incompatibility and does not justify a benefit claim.

The 16 combinations of information, load and actual clearance yielded the choices below. Current status distinguished the two prescribed histories. Continued closure supported transfer towards the crossing movement, reducing its and total loss by $37950/1261$ and $721050/9919$ vehicle-seconds at low and high loads, respectively; all main-direction and J1 crossing endpoint changes were zero. Current restoration did not support either transfer without directional harm. The old report was CLOSED for both histories and did not support treating the passage as still closed at decision time. All reference choices had zero paired changes by definition, not strict benefit. Every selected choice preserved each group's unadmitted and unfinished demand relative to its reference. Exact rows and original outcome associations accompany the [Source Data](figures/source_data_clearance_message_reselection.json); the three fixed-action comparators remain in the preceding comparison's Source Data.

| Information condition | Compatible clearance times at 1,500-s actual clearance | Selected service | Compatible clearance times at 2,100-s actual clearance | Selected service |
|---|---|---|---|---|
| Original commitment | 1,500 and 2,100 s | Reference | 1,500 and 2,100 s | Reference |
| Current exact status | 1,500 s | Reference | 2,100 s | Transfer to crossing movement |
| One-cycle-old exact status | 1,500 and 2,100 s | Reference | 1,500 and 2,100 s | Reference |
| Missing message | 1,500 and 2,100 s | Reference | 1,500 and 2,100 s | Reference |

Choices were the same at both loads. Independent calculations reconstructed message visibility and compatible histories, evaluated support from the original directional levels, and checked exact association with the original cost and peak-inventory records. This was a retrospective finite-model comparison after the physical outcomes were known. The assumed exhaustive two-history class, exact messages and 1-s command lead do not establish realistic forecast coverage, message reliability, operational latency or safety. In particular, current closure would not imply continued closure over the execution window in a broader history class. The small crossing gains did not reduce main-direction loss or demonstrate spillback relief.

### A service window protected by finite propagation time

Let $F$ and $G$ denote cumulative entrance and exit flow of the 125-m segment between J2 and the capacity-limited passage. Its backward travel time is $b=30\,\mathrm{s}$ and its storage is $K=75/4\,\mathrm{veh}$. Suppose that the exact past at a decision time $s$ satisfies

\[
G(s-b)+K-F(s)=0,\qquad G(u)=G(s-b)\quad(s-b\le u\le s).
\]

For $s\le t<s+b$, the finite-storage relation and monotonicity of cumulative entrance flow give

\[
F(s)\le F(t)\le G(t-b)+K=F(s).
\]

Consequently, no additional vehicles can enter during this interval, regardless of subsequent passage capacity. This statement applies to every common future capacity fraction in $[0,1]$ with finitely many changes, not only the two clearance histories in the preceding comparison. If a service reduction is confined to this zero-flow interval, the original main-road solution still satisfies the altered minimum-flux node relation. All other main-road equations and exogenous inputs remain unchanged. Causal uniqueness of the deterministic link transmission solution then gives identical main-road cumulative flows for each paired continuation, including after the altered cycle.

The longer-closure history satisfies these conditions at $s=1517\,\mathrm{s}$:

\[
F(s)=\frac{495277}{2496},\qquad
G(s-b)=G(s)=\frac{448477}{2496},\qquad
G(u)=\frac{448477}{2496}\quad(1487\le u\le1517).
\]

These past-flow quantities were read independently from the saved cumulative-flow segments using exact rational arithmetic. Baseline main-road effective service was $[1520,1543)$ s and the crossing-directed transfer retained $[1520,1535)$ s. The removed interval $[1535,1543)$ lies inside the receiving-constrained interval $[1517,1547)$. Crossing service increased from $[1550,1573)$ to $[1542,1573)$ s. Because that crossing path has no incident-capacity dependence in this model, its previously calculated paired demand costs apply unchanged to every such future. The delay-lower-bound differences were $-37950/1261$ and $-721050/9919$ vehicle-seconds for the low and high loads. Main-road and J1 crossing costs were unchanged, as were all directions' unadmitted and unfinished demand. These are the same crossing benefits reported above, now supported conditionally beyond the two specified clearance times, not additional independent observations. Exact values and directional demand accounts are provided in `figures/source_data_causal_service_window.json`.

For a homogeneous segment satisfying the same traffic assumptions, the physical scales are $b=L/w$ and $K=Lk_j$. Let $d$ be the information cutoff for a decision and let $\mathcal H_d$ be the nonempty set of physical past histories compatible with records available by $d$, their joint measurement and timing uncertainty, and the model inputs. Each history $h$ supplies a past time $s_h\le d$, travel time $b_h$, storage $K_h$ and cumulative flows satisfying the delayed-storage relation. Counts that start from zero at a common time also require the initial inventory or an equivalent cumulative-count offset: $N(t)=N(t_0)+C_{\mathrm{in}}(t)-C_{\mathrm{out}}(t)$. A common clock origin alone does not determine inventory or establish that the delayed-storage relation applies.

If the zero-margin and constant-exit-flow conditions above hold for every $h\in\mathcal H_d$, their common protected interval is

\[
I_d=\bigcap_{h\in\mathcal H_d}[s_h,s_h+b_h).
\]

For every compatible history and possible implementation time, the actual withdrawal of main-road service must lie within $I_d$, with all other main-road service and constraints unchanged. Information age, computation, transmission and actuation are represented on this common time axis; an execution delay already included in the withdrawal time is not subtracted again from the protected interval. Interval length alone is insufficient: the change must fit the signal's permitted phase sequence, minimum green, clearance times and command-submission deadline. A set that merely contains a zero-margin, zero-passage history does not meet the sufficient condition. Main-road invariance and benefits to competing movements remain separate conclusions, requiring paired complete demand accounts.

The result retains the prescribed fundamental diagram, demands, independent crossing paths and removed-demand boundary treatment. It is a sufficient condition within that model; the illustrative observation and command timings do not establish operational applicability. Joint counting-error, initial-inventory and command-latency evidence is not yet available to evaluate this condition in practice. The available noisy measurements do not establish it, and the crossing benefits do not imply reduced main-road spillback.

### Historical closure and bounded counts can establish a service window

A structurally known interval of zero exit passage supplies information different from an isolated closure-status report. Consider the two serial main-road segments adjoining J2, retaining the initially empty triangular-flow model and consistent cumulative-count origins. Let $A$ denote cumulative entry into the upstream segment, $F$ its exit and entry into the target segment, and $G$ exit from the target segment. Write $\tau$ for upstream free-flow travel time and $b,K$ for target backward travel time and storage. The following argument applies after the initial-condition terms in the cumulative sending and receiving relations have elapsed.

Suppose records available at decision time $d$ establish that passage through the actual downstream supply point was physically prevented throughout a common past interval $[r_0,r_1]$, with $r_1\le d$. Endpoint clock uncertainty is included by using the common inner interval. Thus $G_h(t)=g_h$ on this interval for every history $h$ in a nonempty compatible physical set. Each compatible past is considered with every subsequent supply continuation in the stated admissible class. Its delayed receiving ceiling $B_h=g_h+K$ is constant on $[r_0+b,z]$, where $z=r_1+b$. Choose a count anchor $a$ according to the information specification, with $r_0+b\le a\le d<z$. Joint count and timestamp bounds available by $d$ provide

\[
F_h(a)\ge\underline F,\qquad
A_h(a-\tau)\ge\underline A,\qquad
g_h\le\overline G.
\]

These are bounds on actual entries, not attempted demand. Monotonicity permits lower bounds from records whose latest possible measurement time precedes the required argument; a count within the common closure interval can bound $g_h$. Counting offsets, timestamp uncertainty and dependence between records must remain consistent. Define

\[
\overline B=\overline G+K,\qquad
U=\overline B-\underline F\ge0,\qquad
M=\underline A-\overline B>0.
\]

Let $\underline c(t)$ be a common lower bound on executed main-road service, including start-up exclusion and phase-timing uncertainty. If, for some $a\le s\le d$,

\[
V(a,s)=\int_a^s\min\{C_B,C_{C\_UP},\underline c(t)\}\,dt>U,
\]

then $F_h(t)=B_h$ for all $s\le t<z$ and every compatible history. Consequently $[d,z)$ permits no additional entry, regardless of the subsequent supply continuation.

To prove the claim, delayed receiving gives $F_h(t)\le B_h\le\overline B$ throughout the platform. Cumulative entry is nondecreasing, so

\[
A_h(t-\tau)-F_h(t)\ge\underline A-\overline B=M>0\qquad(a\le t<z).
\]

This is positive upstream sending accumulation, which gives sending capacity $C_B$ in the continuous link-transmission model [1]. The target margin $\gamma_h(t)=B_h-F_h(t)$ is nonnegative and nonincreasing. While it is positive, target receiving equals $C_{C\_UP}$ and actual entry is at least the integrand defining $V$. If the margin remained positive at $s$, cumulative entry over $[a,s]$ would exceed $U$, although its initial margin was at most $U$, a contradiction. Once the ceiling is reached, monotonicity keeps $F_h$ constant to $z$. The argument uses previously entered vehicles and executed service, rather than future arrivals or an assumed successful intervention. Zero delayed margin need not mean current physical inventory equals $K$ if exit flow has since changed.

The conditions allow positive count errors. A physically reachable saturated downstream state with positive upstream sending accumulation, subsequent known permitted service before the decision, and strict timing slack admits a positive neighbourhood of counting and timestamp errors within this closure-information class. The errors increase $U$, reduce $M$ and shorten the common interval; they do not require a measured count difference to equal zero. This argument establishes conditional mathematical feasibility; the frequency of usable windows is evaluated separately below.

If every possible implementation withdraws main-road service only within $[d,z)$ and leaves its other service unchanged, the preceding causal-uniqueness argument preserves the whole main-road cumulative-flow history for every common future. The original crossing-directed transfer increases crossing service pointwise. For the independent serial crossing path with unchanged demand and unrestricted destination, cumulative entry and completion cannot decrease; its unadmitted demand, unfinished demand and complete attempted-demand delay lower bound therefore cannot increase. Strict total benefit additionally requires a positive completion advantage over a positive-duration interval before the horizon for every history to which the benefit claim applies. Other accounting components, such as time inside the road system, need not all decrease.

Actual implementation must preserve phase order, minimum green, clearance times and the submission deadline. For the original cycle, an uncertain main-green cutoff $t_m$ would give withdrawal $[t_m,1543)$ s and crossing effective service $[t_m+7,1573)$ s only if cycle endpoints and the stated clearance and start-up times remain unchanged. These relationships describe implementation uncertainty of the original command, not a search for a different transfer. The entire withdrawal must be protected for every allowed execution. With the original $d=1517$ s and $b=30$ s, protecting its end requires $r_1\ge1513$ s: the guaranteed past interval may end at most 4 s before the decision. This is a timing requirement, not measured reporting capability.

The decisive added assumption is physically prevented passage over the past interval. A planned closure, issued command, current CLOSED label or absence of detected passage does not establish it. If the information still allows an unobserved release, this result cannot be used. The known model parameters, count alignment and execution conditions also require justification in an application. No detector specification, operational reliability or independent intervention effectiveness follows from the sufficient condition; the earlier crossing-benefit values are not transferred to a new timing-error model.

### Independent evaluation of the historical-closure service rule

We drew 400 new independent supply histories from the full $A_0,A_1,D_1,D_2$ distribution described under "Supply loss inference under an assumed event distribution", retaining the competing-movement geometry, demand, initial state and 5,400-s horizon. Events were not conditioned on initial closure or satisfaction of the service-window condition. The two crossing-demand levels, 0.50 and 0.95 of baseline effective capacity, were paired within each event rather than counted as independent samples. The sample size provides approximately five-percentage-point worst-case planning precision for a binary probability, not power for a practically important control benefit. The original training, tuning and inventory-evaluation events were not reused.

For each event, a common clock offset $\theta\sim\mathrm{Uniform}[-0.5,0.5]$ s and count offset $\beta\sim\mathrm{Uniform}[0,1)$ were independent of supply. A record with reported one-second time bucket $k$ was acquired at $t=k+u-\theta$, with an independent uniform $u\in[0,1)$; its physical-time bound was $[k-0.5,k+1.5]$ s. Cumulative readings were $n_X=\lfloor N_X(t)+\beta+1/2\rfloor$ for $X\in\{A,F,G\}$, each bounding $N_X(t)+\beta$ within half a vehicle. The three records shared the initial cumulative origin, so the unknown common offset cancels in differences. Their time buckets were 1,440, 1,458 and 1,450 s, respectively, and delivery followed acquisition by 1.5 s. These quantized fluid counts differ from the Poisson observations in the earlier estimation comparisons.

The closure record was acquired in bucket 1,514 s and delivered after 1.5 s. It reported whether the supply point had physically prevented passage continuously from the 1,200-s onset to acquisition; its clock bounds defined the common inner interval $[r_0,r_1]$. Executed effective main service over [1,460,1,483] s was reported with the same clock offset, endpoint quantization and delivery delay, with capacity lower bound $25/52\,\mathrm{veh\,s^{-1}}$. The rule used $d=1517$ s, $a=1460$ s, $s=1483$ s, $\tau=18$ s, $b=30$ s and $K=75/4$ vehicles. The count bounds give $U=K+n_G-n_F+1$ and $M=n_A-n_G-K-1$; $V$ integrates only the executed service guaranteed by the endpoint bounds. All records used had arrived by the decision. The observed records and choice were fixed before evaluating the transfer outcome, and no subsequent supply parameters or action consequences entered selection. The realized physical history was independently checked against the observation bounds.

The nominal 8-s transfer retained the original phase order, cycle [1,518,1,578] s, 3.5-s yellow, 1.5-s all-red, 2-s start-up exclusion and 15–35-s displayed-green bounds. Command acceptance was required by 1,518 s. Actual main-green cutoff could lie anywhere in [1,535,1,536] s, with crossing green ending at 1,573 s. Transfer was selected only when every allowed withdrawal interval lay inside the protected receiving window and the legal timing conditions held; otherwise service was unchanged. Outcomes used the latest cutoff, 1,536 s, which supplies the least additional crossing service in this execution interval. All earlier allowed cutoffs remain inside the protected main-road window and provide at least that crossing service. This bounded execution model does not measure a controller's response time.

Each new supply history was evaluated under unchanged service and the fixed transfer. Unchanged crossing-path components were shared deterministic accounts, not additional incident samples. The selected rule was compared with unchanged service and unconditional application of the same transfer. The latter's realized consequences are a fixed-action comparison, not an oracle choosing the best action or a guarantee over compatible futures. Strict benefit required a reduction in total finite-horizon delay lower bound and no increase in any direction's delay lower bound, unadmitted demand or unfinished demand. All eleven complete-demand accounting fields were retained; paired differences used exact cumulative-flow integrals. Binary rates use event-level two-sided 95% Clopper–Pearson intervals, with the supported subset reported separately.

**Supplementary Table 4 | Independent historical-closure service evaluation.** All 400 events were evaluable. Negative changes indicate reduced total finite-horizon delay lower bound relative to unchanged service; the seconds-per-attempt column divides the pooled difference by all attempted demand in the indicated load condition. Directional non-increase requires all three endpoints in all three directions. The two load conditions share the same 400 supply histories. Complete aggregate accounting for the full population and the 78 supported events is supplied in [Source Data](figures/source_data_historical_closure_evaluation.json).

| Service rule | Crossing load | Strict benefit | Directional non-increase | Main-direction harm | Mean total change (veh s per event) | Pooled change (s per attempt) |
|---|---|---:|---:|---:|---:|---:|
| Unchanged service | Low | 0/400 | 400/400 | 0/400 | 0 | 0 |
| Unchanged service | High | 0/400 | 400/400 | 0/400 | 0 | 0 |
| Past-information rule | Low | 78/400 | 400/400 | 0/400 | −5.212790 | −0.002831 |
| Past-information rule | High | 78/400 | 400/400 | 0/400 | −12.591313 | −0.004601 |
| Unconditional fixed transfer | Low | 165/400 | 165/400 | 235/400 | 107.981964 | 0.058651 |
| Unconditional fixed transfer | High | 165/400 | 165/400 | 235/400 | 70.143384 | 0.025630 |

The rule supported transfer in 78/400 events, or 19.5% (95% interval, 15.73–23.73%); the other 322 lacked the specified record of past physically prevented passage. All 78 supported events benefited at both loads, giving a conditional strict-benefit frequency of 100% (95% interval, 95.38–100%). Their mean reductions were 26.732256 and 64.570836 veh s, equivalent to 0.014520 and 0.023594 s per attempted vehicle at low and high load. Across all events, directional non-increase was 400/400 (95% interval, 99.08–100%); retaining service in unsupported events contributes to this frequency but is not strict benefit. The unconditional transfer increased main-direction delay in 235 events at both loads, without increasing unadmitted or unfinished counts. Thus the specified past information distinguished a subset with useful service redistribution, while the measured benefit remained small.

### Historical closure can suffice without count records in the prescribed population

Consider removing the three count records while retaining the known empty initial state, constant main-road demand, executed baseline signals, geometry, fundamental diagram and full supply before the incident. The delivered historical-closure record supplies a common zero-passage interval starting no later than 1,201.5 s and ending no earlier than 1,513.5 s. These bounds retain the one-second timestamp buckets and common clock uncertainty. The following argument establishes the same main-road protection window from these remaining inputs alone.

Write $C=25/52$ and $\lambda=391/2496$ vehicles per second. J1 effective greens are $[60k+2,60k+25)$ s; the J2 greens are exactly 18 s later, matching the intervening road's free-flow travel time. After the initial arrival transient, the signal queue clears in $37\lambda/(C-\lambda)=14467/809<23$ s and each subsequent complete green passes $60\lambda$ vehicles. Under the hypothesis that the target segment has not reached its receiving ceiling, the first upstream road's delayed storage difference is at most $115\lambda<75/2$ vehicles. For the next road, a 78-s interval contains at most 41 s of effective green, giving a difference at most $41C<75/2$ vehicles. Thus the candidate transmitting all these flows satisfies both finite-storage constraints until the target first reaches its ceiling.

The last pre-incident J2 green ends at 1,183 s; its final vehicles leave the target segment by 1,192 s. The segment is empty at 1,200 s, and the next possible arrival at its outlet is at 1,229 s. Consequently, the short gap before the conservative closure-record start allows no extra passage. Let $g$ be cumulative outlet passage at 1,192 s; the record then gives constant passage $g$ through 1,513.5 s. Before 1,222 s, the target's delayed storage difference is bounded by $F(t)-F(t-39)\le23C<K=75/4$. Thereafter its receiving ceiling is the constant $g+K$. If that ceiling were not reached by 1,303 s, the two complete J2 greens $[1220,1243)$ and $[1280,1303)$ would admit $120\lambda=1955/104>K=1950/104$ vehicles while outlet passage remained constant. This contradicts storage feasibility. The ceiling must therefore have been reached, and cumulative-flow monotonicity keeps target entry fixed until $1513.5+30=1543.5$ s, independently of subsequent supply. The complete withdrawal interval $[1535,1543)$ lies inside that protected window.

This provides a simpler sufficient rule under the evaluation's deterministic background inputs. Count measurements are unnecessary for establishing this particular window; the analytical conclusion neither adds another independent evaluation nor changes the original count-based rule's recorded outcomes. Unknown initial traffic, arrivals or executed service would remove the deterministic reconstruction used here. The bounded-count condition remains a different sufficient condition when those cumulative quantities need to be established from observations.

### Benefit bounds over the permitted execution interval

Once main-road protection holds, main-road and J1-crossing accounts are unchanged. Let the actual main-green cutoff be $m\in[1535,1536]$ s and define the crossing-service advance $\delta=1543-m\in[7,8]$ s. The J2 crossing's effective green becomes $[1550-\delta,1573)$ s instead of $[1550,1573)$ s. For its known constant arrival rate $\lambda$, define waiting accumulation at the signal by $q(t)=\lambda(t-18)_+-D(t)$, where $D$ is cumulative signal passage. This quantity excludes vehicles still travelling freely upstream and differs from road inventory.

The baseline no-service interval is $R=37$ s. Since $60\lambda<23C$, queues clear in every cycle after the initial transient and $q\le37\lambda$. The source's full-admission candidate is feasible on the finite upstream road because

\[
A(t)-D(t-60)\le\lambda(18+60+37)=115\lambda<K_s=75/2.
\]

The inequality holds at both declared crossing loads; earlier times have a tighter bound. Increasing crossing service preserves this positive receiving margin. The empty downstream road receives at no more than capacity and has an unrestricted destination, so cumulative completion is $E(t)=D(t-18)$.

Both schedules have zero waiting accumulation at 1,513 s. The service advance replaces one no-service interval $R$ by $R-\delta$. Integrating the queue triangle during red and its clearance gives $W(R)=\lambda C R^2/[2(C-\lambda)]$. The baseline clears before 1,573 s, and the completion-flow difference ends before 1,591 s, within the common 5,400-s horizon. The resulting complete attempted-demand benefit is therefore

\[
\Gamma(\delta)=\int_0^H[E_\delta(t)-E_0(t)]\,dt
=\frac{\lambda C}{2(C-\lambda)}\left[R^2-(R-\delta)^2\right].
\]

Its derivative is $\lambda C(R-\delta)/(C-\lambda)>0$ throughout the allowed interval. Thus the latest cutoff gives a strictly positive guaranteed minimum, while the nominal cutoff gives the maximum for this action and these crossing inputs (Supplementary Table 5). For any common supply history lacking main-road protection, pointwise withdrawal of main-road service cannot increase cumulative main-road completion, by the serial cumulative-flow order relation established above. Its network benefit is consequently $\Gamma(\delta)-\Delta J_{\rm MAIN}\le\Gamma(\delta)$. More accurate action selection cannot exceed this per-action bound within the stated model.

**Supplementary Table 5 | Analytical benefit bounds for the original service transfer.** Values are reductions in finite-horizon delay lower bound. The 7-s advance agrees with the independently evaluated latest execution; the 8-s advance is the previously evaluated nominal execution. The endpoints are analytical bounds, not additional incident observations. Seconds per attempt use the entire main and both crossing demands, with denominators $191475/104$ and $284625/104$ vehicles at low and high crossing load, respectively. Exact values and assumptions are supplied in [Source Data](figures/source_data_service_benefit_bounds.json).

| Crossing load | Minimum benefit, 7-s advance (veh s) | Maximum benefit, 8-s advance (veh s) | Minimum (s per attempt) | Maximum (s per attempt) |
|---|---:|---:|---:|---:|
| Low | $269675/10088\approx26.732256$ | $37950/1261\approx30.095163$ | 0.014520 | 0.016346 |
| High | $731975/11336\approx64.570836$ | $721050/9919\approx72.693820$ | 0.023594 | 0.026562 |

These positive bounds require the stated crossing demand, initial state and unrestricted downstream passage. Main-road records alone cannot guarantee positive benefit when the receiving crossing movement's demand and discharge conditions are unknown: an admissible empty movement can have zero benefit. The analytical bounds therefore describe both an actionable condition and the small benefit scale available from this single-cycle opportunity.

### Arrival-free service reallocation with a shared receiving road

Consider a deterministic node with donating movements $D$, recipient movements $R$ and unchanged movements $U$. Each movement has its own point-fluid buffer of capacity $K_g>0$, a common FIFO order, work-conserving service and maximal insertion whenever space becomes available. All attempted demand not yet inserted is retained. Ready arrivals are action-independent; movements do not block one another on incoming lanes. One inserted recipient stage and its complete return replace part of a donor stage, including all required transitions. The absolute reference timing is then resumed. Every movement losing service during any part of this replacement belongs to $D$. Recipient offered service is pointwise no smaller than reference service, and $U$ service is unchanged.

**An arrival-free interval.** Suppose the entire upstream approach suffix, node buffer and ready external waiting queue of each donor are empty at $t_e$. Actual passage is zero at every suffix entry during $[t_e,s]$, there are no hidden entries, and any later entrant needs at least $\tau_{\min}$ to reach the node. No donor can then be ready for service in $[t_e,s+\tau_{\min})$, irrespective of subsequent supply restoration. All intervals of reduced donor service, under every allowed execution time, must lie inside this half-open interval. Every record establishing these premises must be delivered by the decision time. These are spatial and temporal premises, not consequences of silence at a single detector.

**Shared receiving capacity.** The movements discharge into one road of length $L$ with triangular flow–density relation, free-flow speed $v$, critical density $k_c$ and capacity $C=vk_c$, followed by unrestricted exit. The common initial total density lies in $[0,k_c]$. A uniform bound on the sum of potential requests *before* receiving allocation satisfies $\sum_g d_g^a(t)\le C$ under the reference and every permitted execution. Requests include the movement's available sending and offered service; all requests are fulfilled when jointly feasible. The bound is supplied independently of realized action flows. With $q(t)=\sum_g d_g^a(t)$, the free-flow solution is

\[
k(x,t)=
\begin{cases}
k_0(x-vt),&t<x/v,\\
q(t-x/v)/v,&t\ge x/v.
\end{cases}
\]

It stays in $[0,k_c]$, so the road continues to offer receiving capacity $C$ and all potential requests can indeed be served. This establishes the absence of receiving competition rather than inferring it from the tautological bound on admitted flow.

**Cumulative-flow comparison.** Let $A_g(t)$ count ready arrivals, including common initial queue-side demand, and let $F_g(0)=0$ be node departures. Maximal insertion gives $I_g(t)=\min\{A_g(t),K_g+F_g(t)\}$. For an offered rate $c$ with cumulative service $S_c(t)=\int_0^t c(u)\,du$, work-conserving departures satisfy

\[
F_c(t)=\min\left\{S_c(t),\inf_{0\le u\le t}
\left[A_g(u)+S_c(t)-S_c(u)\right]\right\}.
\]

If $c^a\ge c^0$ pointwise, every candidate on the right is nondecreasing, hence $F_g^a\ge F_g^0$ and $I_g^a\ge I_g^0$ for recipients. Restoring the donors' withdrawn offers changes no actual service because no donor is ready during those intervals. Donor flows are therefore equal; unchanged movements also retain equal flows. Shared receiving capacity does not alter these movement-wise comparisons under the preceding bound.

Let $T=L/v$ and let $k_{g0}$ be the common initial density of movement $g$ in the receiving road. Cumulative completed demand is

\[
E_g(t)=M_g(t)+F_g((t-T)_+),\qquad
M_g(t)=\int_{\max(0,L-vt)}^L k_{g0}(x)\,dx.
\]

The initial-vehicle term is retained and is identical under both schedules. Thus $E_g^a\ge E_g^0$. Let $N_g(H)$ include all planned attempts and both queue-side and receiving-road initial cohorts, and let $Z_g$ be the common initial receiving-road cohort. Uninserted demand is $N_g(H)-Z_g-I_g(H)$ and unfinished attempted demand is $N_g(H)-E_g(H)$; neither increases. Unready attempts remain in $N_g-Z_g-A_g$ and are not omitted. Internal inventory $Z_g+I_g-E_g$ need not decrease, which is distinct from the complete-demand endpoint.

For the same planned departures, free-flow lower bounds and horizon $H$, the finite-horizon cost difference is

\[
J_g^a-J_g^0=-\int_0^H\left[E_g^a(t)-E_g^0(t)\right]dt\le0.
\]

Common initial vehicles use their remaining free-flow lower bounds in both accounts. Strict benefit requires a recipient's completion advantage to have positive area before $H$. In particular, advancing completion of mass $m$ by at least $\Delta$, with both completions before $H$, contributes at least $m\Delta$ of benefit. This separates a physically unused donor-service interval from the additional demand and timely completion needed for useful recipient service.

### Resolution of zero passage from bounded-error counts

Fix an observation anchor $s$ before seeing the data, with decision cutoff $d\ge s$. Consider known initial conditions and cumulative-count offsets, exact clocks, and the fixed triangular flow–density relation with $b=L/w$ and $K=Lk_j$. The available traffic observations are finitely many boundary counts $z_i(h)\in\{F_h(t_i),G_h(t_i)\}$ at $t_i\le s$, all delivered by $d$. Assume $y_i=z_i(h)+e_i$ with $|e_i|\le\varepsilon_i$ and $\varepsilon_i>0$. This error set permits record-specific variation in continuous-flow counts; no exact supply-status observation or integer-count restriction is added. Signal schedules and other exogenous inputs are unchanged. Supply fractions admit finitely many changes within $[0,1]$ after the known event onset.

**Local ambiguity of zero passage.** Let a compatible history $h_0$ satisfy the zero-margin and zero-passage conditions at $s$, with strictly positive residual margin $m=\min_i\{\varepsilon_i-|y_i-z_i(h_0)|\}$. Suppose there exist $r\in(s-b,s)$ after the known onset and $0<\eta<s-r$ such that, at $r$, a jam-density region extends upstream from the outlet by a distance $\ell$ satisfying $w(s-r)<\ell<L$. Baseline outlet supply is zero on $[r,s]$ and is the sole cause of zero outlet flow: upstream sending is positive, downstream receiving permits an arbitrarily small discharge pulse on $[r,r+\eta)$, and no independent red signal or other constraint prohibits it. Then a second admissible history is compatible with the same observations but has nonzero exit passage during $[s-b,s]$.

To prove this, choose a discharge rate $0<q<C$ below the available downstream receiving rate, with $q\eta<m$. Change only the unknown outlet supply to $q$ on $[r,r+\eta)$ and restore it to zero afterwards. The resulting congested density is $\rho_q=k_j-q/w$. Both $\rho_q$ and $k_j$ lie on the linear congested branch; the opening and closing contact discontinuities each have Rankine–Hugoniot speed $q/(\rho_q-k_j)=-w$ and satisfy its entropy condition. Up to $s$, the perturbation remains within the jammed region and has the form

\[
\rho_q(x,t)-\rho_0(x,t)
=-\frac{q}{w}\,\mathbf 1\!\left\{r\le t-\frac{L-x}{w}<r+\eta\right\},\qquad r\le t\le s.
\]

The first backward influence reaches the entrance only at $r+b>s$. Hence, for $t\le s$,

\[
\Delta F(t)=0,\qquad
\Delta G(t)=q\min\{(t-r)_+,\eta\}.
\]

The spatial integral of the density perturbation is $-\Delta G(t)$, preserving vehicle conservation. In particular, $\Delta G(s-b)=0$ and $\Delta G(s)=q\eta>0$: the delayed storage margin remains zero, but constant past exit flow no longer holds. Every exit-count record changes by at most $q\eta<m$, and entrance counts do not change. Both histories therefore satisfy the same measurement bounds, which proves the claim using admissible traffic solutions rather than unconstrained cumulative curves.

If the synthetic joint error distribution has a density with respect to Lebesgue measure on this error box, its boundary has probability zero. For a class of true histories in which every history satisfying the zero conditions also permits the stated pulse, the fixed-anchor sufficient rule almost surely cannot support a non-reference withdrawal. A true history that violates the conditions itself prevents universal agreement; a true history that satisfies them has the compatible alternative just constructed. This is an analytical implication of the specified information model, not a simulated or observed abstention frequency.

The conclusion concerns this sufficient rule and the stated local release conditions. Error-boundary observations, exactly correlated offsets that preserve accurate differences, or other exact information can exclude the release. A separate zero-receiving constraint, absent sending or restrictions on the supply-history class can also prevent the construction. Alternative anchors and other sufficient control conditions are not covered. Failure to establish the zero-passage condition neither invalidates the exact-past service-window result nor proves that a particular withdrawal causes harm.

### A compatible release can make service withdrawal harmful

Consider the fixed corridor and the bounded-error count model above, with $s=d=1517$ s. Let $h_0$ share the previously established fully closed history through $s$, and suppose its residual margin $m$ is positive. Write $F_*=F_{h_0}(s)$. The J2–supply segment has $L=125$ m, $K=75/4$ vehicles, free-flow time $\tau=9$ s and backward travel time $b=30$ s. J2 permits no main-direction entry between 1483 and 1520 s. Because the internal passage has been closed since 1200 s and $F_{h_0}(1517)-G_{h_0}(1517)=K$, the segment was already at jam density at 1483 s.

Specify one alternative history $h_\delta$: supply permits flow $q$ on $[1511,1512)$ s, returns to zero until 1517 s, and then equals full capacity $C=25/52$ vehicles per second. Take the same full-capacity continuation after 1517 s in $h_0$. Choose $0<q<\lambda=391/2496$ vehicles per second, with $\delta=q(1\,\mathrm{s})<m$. The downstream 125-m segment is unrestricted and has cleared before the pulse. The congested-branch construction above therefore applies: all observed entrance counts are unchanged and exit counts differ by at most $\delta$. Both histories are compatible with the same readings. The pulse vacancy reaches J2 on $[1541,1542)$ s, within the fixed withdrawal $[1535,1543)$ s.

Upstream sending is positive in this window without changing the empty initial condition or demand. Each of the two 250-m upstream segments has $\tau_u=18$ s, $b_u=60$ s and $K_u=75/2$ vehicles. Its downstream main signal supplies at most 41 effective green seconds in any 78-s interval, giving $K_u-41C=925/52>0$ vehicles. If receiving limits its entry at $u$, the delayed storage constraint gives $F(u)=G(u-60)+K_u$, so its sending accumulation at $t=u+18$ is

\[
F(t-18)-G(t)=K_u-[G(t)-G(t-78)]\ge K_u-41C>0.
\]

Consequently, a zero sending accumulation at $t$ implies that the entry at $t-18$ was not restricted by receiving; its sending then equals that delayed inflow. Applying this first to the source-fed segment establishes sending of at least $\lambda$ at J1. Applying it to the next segment for $t\in[1541,1542)$ uses J1 entry times $[1523,1524)$, within its effective green $[1502,1525)$. J2 therefore has sending at least $\lambda>q$ almost everywhere in the pulse-arrival interval. KEEP admits the released volume $\delta$; the crossing-directed transfer admits none of it.

Now compare these two schedules under the same history $h_\delta$. Full restoration at 1517 s first affects J2 receiving at 1547 s, after KEEP's main green ends at 1543 s. The next effective main green starts at 1580 s. Until then,

\[
F_a(t)=F_*,\qquad
F_0(t)=F_*+q\min\{(t-1541)_+,1\,\mathrm{s}\},\qquad1517\le t<1580,
\]

where $a$ denotes the transfer and $0$ denotes KEEP. At restoration both schedules have $G_*=G(1517)=F_*-K+\delta$. With downstream capacity $C$, the work-conserving cumulative departure relation on the 125-m segment is

\[
G_j(t)=\min\{G_*+C(t-1517),\,F_j(t-9)\},\qquad j\in\{0,a\},\quad1517\le t<1589.
\]

The inflow slopes are at most $C$, so the delayed-input term in the cumulative service envelope attains its minimum at the current time. KEEP's additional delayed input arrives during 1550–1551 s, before either departure stream becomes input-limited. Since $K/C=39$ s and $\delta/C<1$ s, the transfer's initial traffic clears at $1556-\delta/C$ s, whereas KEEP continues to discharge at capacity until 1556 s. Hence $G_0(t)-G_a(t)=\delta$ for $1556\le t<1589$. The final unrestricted 125-m segment adds a free-flow delay of 9 s, giving

\[
E_0(t)-E_a(t)=\delta,\qquad1565\le t<1598.
\]

For identical attempted demand and free-flow time, the complete finite-horizon delay difference is $\Delta J_{\mathrm{MAIN}}=\int_0^{5400}[E_0(t)-E_a(t)]\,dt$. The cumulative comparison for pointwise reduced main-direction service ensures $E_0-E_a\ge0$ throughout the horizon. Therefore

\[
\boxed{\Delta J_{\mathrm{MAIN}}\ge(33\,\mathrm{s})\delta>0.}
\]

The pulse-free history, with the same restoration after 1517 s, satisfies the exact-past service-window condition and has unchanged main-direction costs. The observation-compatible histories thus differ in whether the fixed transfer harms the main direction. Future restoration is an alternative over which the guarantee is tested, not information supplied to the action selector. This construction concerns the fixed corridor, action, continuous-flow error model and residual-interior readings; arbitrarily small strict harm is not an estimate of operationally significant harm or its frequency. It does not exclude other information structures or service reallocations. The complete-demand endpoint retains the prescribed treatment of unadmitted demand and the finite observation horizon.

### Equal total green does not ensure equal directional cost

Consider two fixed service reallocations over the adjacent J2 cycles $[1518,1578)$ and $[1578,1638)$ s. The first applies the crossing-directed split followed by the main-directed split; the second reverses that order. Displayed main and crossing greens are therefore 17 and 33 s in one cycle and 33 and 17 s in the other, preserving each movement's total green relative to two reference cycles. The phase order, yellow and all-red intervals, startup loss and all other cycles are unchanged. Both sequences satisfy the specified 15–35 s displayed-green limits.

For the low crossing demand, $\lambda_s=C(23/120)=115/1248$ vehicles per second. Reference effective crossing greens are $[50+60n,73+60n)$ s. From the empty initial state, first arrivals reach the signal at 18 s; the resulting 32-s accumulation clears within $32\lambda_s/(C-\lambda_s)=736/97<23$ s of green. Subsequent 37-s no-service intervals also clear each cycle. The two reallocations produce no-service intervals of 29 and 45 s, in opposite orders, instead of 37 and 37 s. Even the longer interval clears in $45\lambda_s/(C-\lambda_s)=1035/97<15$ s, shorter than the minimum effective green in either sequence.

This cumulative service solution is consistent with finite road storage. Let $D$ be passage through the crossing signal and $Q(t)=\lambda_s(t-18)_+-D(t)$ the unserved free-flow arrivals. Taking source entry $F_s(t)=\lambda_s t$ gives $Q\le45\lambda_s$. On the 250-m approach, the delayed receiving margin for $t\ge78$ s obeys

\[
D(t-60)+K_s-F_s(t)
\ge K_s-\lambda_s(60+18+45)
=\frac{10885}{416}>0\ {\rm vehicles},
\]

where $K_s=75/2$ vehicles. Before 78 s, $D\ge0$ gives an even larger lower bound. Thus source entry is never restricted; the solution does not replace a finite road with an unbounded queue. The unrestricted downstream 250-m segment contributes another 18 s of free-flow travel.

A no-service interval $R$ starting from an empty queue and followed by sufficient service contributes

\[
W(R)=\frac{\lambda_s C}{2(C-\lambda_s)}R^2
\]

to complete demand delay. Both sequences therefore give

\[
\Delta J_{\mathrm{SIDE,J2}}
=W(29\,{\rm s})+W(45\,{\rm s})-2W(37\,{\rm s})
=\frac{9200}{1261}\ {\rm vehicle\,seconds}>0.
\]

Signal passage rejoins the reference cumulative count by 1633 s and final exit passage by 1651 s, before the 5400-s horizon. Unadmitted and terminal unfinished demand are unchanged, but the accrued time cost is not. This is an analytical consequence of unequal service spacing, independent of the main-road supply history.

Later compensation can also fail on the main road. For the crossing-first sequence, use the preceding observation-compatible pulse and restore full capacity from 1517 until 1556 s, then close the internal passage until the horizon, identically under both schedules. The first-cycle exit deficit reaches $\delta$ at 1565 s. Extra main green during $[1603,1611)$ cannot pass vehicles through the closed passage, so the deficit persists and $\Delta J_{\mathrm{MAIN}}\ge(3835\,\mathrm{s})\delta>0$.

The low-demand crossing result already rejects both sequences as directionally non-worsening throughout the original two-load range. It does not determine their high-demand consequences, justify a high-demand-only rule, or rule out other service schedules. These analytical counterexamples are not a new independently sampled control evaluation.

### Delayed traffic observations and directional loss

Consider the same two competing-movement histories, with clearance at 1,500 or 2,100 s, a fixed crossing-demand level and a decision at 1,517 s. Apply the count-and-density observation schedule specified above, with 15-s count intervals, one retained record per five intervals per channel, and the original channel-specific delivery delays. The initial incident report gives the common onset and location but no severity or restoration outcome. No additional current supply-status message is supplied. The latest visible measurements are:

| Measurement | Observation interval or time (s) | Availability time (s) |
|---|---:|---:|
| J1 count | [1425,1440] | 1445 |
| J2 count | [1440,1455] | 1460 |
| Corridor exit count | [1455,1470] | 1475 |
| Second-road density, 100–125 m | 1485 | 1493 |
| Third-road upstream density, 75–100 m | 1500 | 1511 |

All count intervals and second-road density measurements precede the first clearance. The last density on the upstream portion of the third road is measured at that clearance time, but its physical dependencies are earlier. Let $F$ and $G$ be entrance and exit cumulative flows of this 125-m portion, and $N(x,t)$ its cumulative-count field. The continuous triangular-diagram solution gives

\[
N(75,1500)=\min\{F(1494.6),G(1488)+7.5\},\qquad
N(100,1500)=\min\{F(1492.8),G(1494)+3.75\}.
\]

The observed spatial mean is $[N(75,1500)-N(100,1500)]/25$. Every boundary time in these expressions is strictly less than 1,500 s, when the two histories first differ. Their earlier density measurements also share the same causal past. Executed phases available through 1,512 s, the fixed signal plan, known demand and initial incident report are identical. Thus all visible count means and density location parameters coincide between histories. Conditional record independence, identical Poisson count laws and identical truncated-normal density laws imply equality of the full visible observation distributions, denoted $P_{1500}=P_{2100}$.

For any same-information policy with action probabilities $\pi_a(y)$, including independent internal randomization,
\[
\Pr_{1500}(A=a)=\int\pi_a(y)\,dP_{1500}(y)
=\int\pi_a(y)\,dP_{2100}(y)=\Pr_{2100}(A=a).
\]
The previously evaluated action consequences then give a finite decision implication. Transfer towards the crossing movement increases main-direction loss under earlier clearance. Transfer towards the main direction increases crossing loss. Among the three schedules, only unchanged service is non-worsening for every direction in both histories; no schedule gives strict total improvement with that property. This reasoning connects the specified measurement schedule to the competing-movement consequences without requiring a fitted estimator or a new traffic realization.

The conclusion is restricted to these histories, information fields and actions. It is an analytical comparison, not an additional independently sampled policy evaluation. It does not transfer inventory-interval coverage guarantees to a new observation time or require a confidence procedure to retain both histories on every realization. Unchanged service has zero paired changes by definition, not strict benefit or an operational safety guarantee. Additional timely supply information can distinguish the histories, as in the preceding message comparison.

## Supplementary Notes

Independent evaluation covered the constant and gradually changing boundary sources, their physically reachable domains, active branches and attachment to the equal-value interface throughout $0<t\le T$ and $0<x<L$. Characteristic propagation occurs at $v$ for entrance sources and $-w$ for downstream sources. Only positive-length active interior contacts represent internal waves; source partitions and zero-length boundary contacts are not additional queues or independent observations.

Reduced service produced first entrance contact and sustained receiving restriction at exactly $1650\,\mathrm{s}$. There were seven receiving-limited intervals, compared with none under unchanged service. At $T$, $U(T)=22527/208\,\mathrm{veh}$, equal to the cumulative discharge deficit. Both scenarios retained $2625/208\,\mathrm{veh}$ on the road. Receiving restriction is identified by $\gamma=0$ and $R<d$ over a positive-duration interval, not by a red indication alone. Inventory recovery and cumulative service recovery are therefore separate quantities.

Across the coarse, intermediate and fine grids, reduced-service maximum projected density errors were 20.498, 16.778 and 12.524 vehicles. Final unadmitted demand was 105.319, 105.745 and 106.350 vehicles, compared with the continuous value of 108.303 vehicles. All six numerical cases passed independent evaluation of stepwise boundary flows, demand and vehicle balances, phase permission, and the density and inventory at retained observation times. The maximum vehicle-balance residual was $4.55\times10^{-13}\,\mathrm{veh}$.

The entrance-flow precursor also affected demand admission (Extended Data Table 1c). During the 10 s immediately preceding the continuous $1650\,\mathrm{s}$ entrance contact, the coarse, intermediate and fine grids had already removed 0.773, 0.578 and 0.385 vehicles of planned demand, respectively. When potential service returned to its original value at $2700\,\mathrm{s}$, projected density errors were still 16.791, 14.092 and 10.552 vehicles, and inventory exceeded the continuous reference by 2.988, 2.558 and 1.952 vehicles. These spatial and cumulative differences distinguish numerical entrance restriction from physical queue arrival, and restoration of potential service from restoration of the traffic state.

### Closure duration and delayed receiving restriction

The continuous propagation patterns were none, J2 alone, and J2 before J1 for the 60-, 180-, and both longer closures, respectively. J2's total receiving-restricted green duration was 0, 47.5, 99.5 and 151.5 s; J1's was 0, 0, 51.5 and 103.5 s. All four continuous scenarios retained $2025/208$ vehicles at $5400\,\mathrm{s}$, but their cumulative unadmitted demand and paired exit-passage deficit were respectively $0$, $0$, $125/52$ and $625/26$ vehicles. These cumulative losses persisted despite equal final road inventory. The complete occurrence and timing comparison is in Extended Data Table 7.

The instantaneous pulsed-flow criterion matched seven of eight occurrence decisions and all four first-restriction times for which both it and the reference predicted restriction. Like the mean-demand criterion, it missed J1 for the 300-s closure; the delayed criterion matched all eight occurrences and all five first times (Extended Data Table 7d). At that omitted onset, $t=1504.5\,\mathrm{s}$, the mean pressure was $-225/64$ vehicles, while the three terms in equation (S18a) were respectively $-675/832$, $225/104$ and $225/104$ vehicles. Thus $E^{\mathrm{instant}}=-225/104$ and $E^{\mathrm{phase}}=0$ at the onset boundary, followed by a positive-length strictly positive interval. At the other four observed onsets, the retarded-departure contribution was zero and the instantaneous pressure was already at its zero crossing. The additional occurrence distinction therefore arose from propagation memory within this fixed comparison, rather than from another change to the pulsed arrival input.

Complete attempted-demand accounting further distinguishes final passage recovery from accumulated time cost (Extended Data Table 7c). Although the 180-s closure left no final exit-passage deficit relative to the undisturbed corridor, its additional delay lower bound was 10.2579259 s per attempted vehicle. Raw lower bounds for no closure and the 60-, 180-, 300- and 420-s closures were respectively 15.2420741, 15.6069259, 25.5000000, 61.1280494 and 152.4447901 s per attempted vehicle. Subtracting the undisturbed value once gave increments of 0, 0.3648519, 10.2579259, 45.8859753 and 137.2027160 s per attempted vehicle. The two longest closures also left 2.4038462 and 24.0384615 vehicles unentered, contributing 8,941.025641 and 88,094.871795 vehicle-seconds of unentered-demand exposure. Equal final road inventory therefore does not imply equal time cost for the full attempted-demand population.

### Probability measurements under sparse delayed observations

At 1,270, 1,470 and 2,170 s, the count-only inputs contained 15, 23 and 51 available records; adding the two density zones gave 24, 37 and 84 records. The prior three-component CRPS values were 0.066370, 0.084176 and 0.094686. Conditioning on counts gave 0.055007, 0.043810 and 0.015318, respectively. Adding density observations gave 0.055007, 0.043811 and 0.015318 (Extended Data Table 3a–b). Thus, the additional local density measurements left the combined score unchanged at two times and slightly worsened it at 1,470 s.

The recovery component was less favourable before restoration began. Its prior CRPS was 0.126302; count-conditioned values were 0.127148 at 1,270 s and 0.130204 at 1,470 s, with 0.130208 after including density at the latter time. Within either initial-capacity group, all four recovery trajectories retained exactly equal conditional weights of one-quarter at both early prediction times. Their observed pasts were identical, so inference from those pasts could not distinguish the future restoration patterns. At 2,170 s, the recovery CRPS was 0.033255 under either observation scheme. Effective predictive support for counts was 7.401, 4.003 and 1.803 atoms; adding density changed the intermediate value to 4.000 but left the other two unchanged.

For both observation schemes, none of the three numerical state targets lay within the central 95% marginal intervals at either early time; two of three were contained at 2,170 s. The severity target and all three recovery targets were contained at all three times. State interval containment remained strict despite small continuous–numerical differences, including differences of approximately $2.2\times10^{-8}$ in normalized first-road inventory at the early times. Lower CRPS therefore coexisted with inadequate state-interval containment in this realization. The largest standardized discrepancy between any candidate and any available observation reached 15 with the density observations; this is a maximum over the entire candidate library, not the discrepancy of the prescribed supply trajectory.

### Probability measurements for a supply history absent from the prior

For the additional event, the primary prior three-component CRPS at 1,270, 1,470 and 2,170 s was 0.073314, 0.090712 and 0.097880. Count-conditioned scores were 0.073336, 0.128170 and 0.099654, all less favourable than their corresponding priors (Extended Data Table 3c–d). Adding the two density zones gave 0.073336, 0.132000 and 0.090305. Density observations therefore had no effect at the earliest time, worsened the intermediate-time score and improved the latest-time score.

The continuous-state evaluation gave prior scores of 0.072906, 0.090712 and 0.097695, count-conditioned scores of 0.072950, 0.128118 and 0.099101, and density-augmented scores of 0.072950, 0.131944 and 0.090866. The deterioration after conditioning at 1,470 s remained under both state references. The continuous-minus-numerical inventory differences for the three roads at that time were approximately $-8.37\times10^{-7}$, $-0.025841$ and $0.007168$ vehicles, respectively. Thus, the intermediate-time score deterioration also occurs when the numerical inventory targets are replaced by the continuous event reference.

For both observation schemes, the primary state intervals contained one of three targets at 1,270 s, none at 1,470 s and one at 2,170 s. The secondary state intervals contained all three at 1,270 s and one at each later time. At 1,470 s, neither observation scheme's severity interval contained the prescribed loss fraction of 0.875; with density observations the interval was the single value 0.75. Count-conditioned recovery intervals contained all three future targets at every prediction time. At 2,170 s, the density-augmented recovery interval for 2,450 s was [0,0.5], excluding its target loss fraction of 0.625; the other two recovery targets were contained. Severity and recovery containment results apply identically to both state evaluations because their supply targets are shared.

Within each initial-capacity group, the four recovery trajectories again retained conditional weights of exactly one-quarter at 1,270 and 1,470 s. Their equality reflects the identical available past within each group, despite the additional event's capacity history being outside the prior. Effective predictive support for counts was 7.967, 4.193 and 3.000 atoms; with density observations it was 7.967, 4.000 and 2.077. Concentration of the finite posterior therefore did not ensure improved scoring or containment of the prescribed supply loss.

### Probability measurements for newly drawn supply histories

After averaging prediction times and both observation designs within each of the four events, the mean combined CRPS decreased from 0.1621569 to 0.0744905. State CRPS decreased from 0.1167202 to 0.0149635 and current-severity CRPS from 0.2562790 to 0.0478584; future-restoration CRPS increased from 0.1134713 to 0.1606497 (Extended Data Table 5). The combined event means for Cases 1–4 decreased from 0.1819648, 0.1714075, 0.1273715 and 0.1678836 to 0.0691325, 0.0394065, 0.0826178 and 0.1068053, respectively. These are four development events, with repeated prediction times and observation designs averaged within each event.

The favourable combined mean did not extend to all components or conditions. With counts alone at 2,170 s, Case 3's combined CRPS increased from 0.1391419 to 0.1451855. At 1,470 s, adding density measurements increased the combined score relative to counts alone in Cases 1, 3 and 4, while decreasing it in Case 2. In Case 4, the event-averaged future-restoration CRPS increased from 0.0838205 to 0.2982356 despite improvement in its combined score.

At 2,170 s with density measurements, effective predictive support for Cases 1–4 was 1.1082127, 1.0000000006, 1 and 3.0837038, respectively. The central 95% marginal intervals contained 0/3, 3/3, 2/3 and 3/3 state truths; 0/1, 0/1, 1/1 and 1/1 current-severity truths; and 0/3, 0/3, 3/3 and 0/3 future-restoration truths. Interval containment uses the actual targets and inclusive endpoints. All observation panels yielded a conditioned distribution, but concentration of predictive weight did not ensure containment of the true supply or traffic state.

### Early recovery probabilities after conditional marginalization

At 1,270 s, after averaging both observation designs within each of the same four events, conditioned recovery CRPS decreased from 0.1428529 with sampled recoveries to 0.0807780 with the integrated marginals. The early three-component score decreased from 0.0708495 to 0.0501578, with state and severity scores unchanged (Extended Data Table 5d). Each case's mean conditioned recovery score decreased: Cases 1–4 changed from 0.1605888, 0.0353360, 0.2096809 and 0.1658060 to 0.1488699, 0.0279575, 0.0791771 and 0.0671073, respectively. Mean prior recovery CRPS decreased from 0.1134713 to 0.0823249, but Case 1's prior score worsened from 0.1664542 to 0.1826789. All three future truths lay within their respective integrated central 95% marginal intervals under both observation designs for all four events. The later 1,470-s and 2,170-s distributions and scores were unchanged.

### Learned inference from delayed traffic measurements

Both learned estimators used the same eight training events and predicted all 24 panels formed by four separate tuning events, three prediction times and two observation schemes. The conservative estimator decoded 32 proposed supply histories per panel, giving 768 new continuous traffic solutions in total; the direct estimator made no traffic-solver calls. Seven marginal targets were evaluated with the same normalized inventory and supply-loss definitions. Component means were averaged within each event and then equally over the four events.

The mean combined CRPS was 0.1155917 for conservative learned-supply inference and 0.1641219 for direct marginal regression. The corresponding state, current-loss and recovery means were 0.0449220, 0.0694336 and 0.2324196, versus 0.0904762, 0.1444212 and 0.2574682 (Extended Data Table 6a). Combined scores for Events 1–4 were 0.0784163, 0.0941154, 0.1986327 and 0.0912024 for the conservative estimator, compared with 0.1524914, 0.1271536, 0.2435621 and 0.1332804 for direct regression (Extended Data Fig. 3 and Extended Data Table 6b). All eight late-time conditions are retained in Extended Data Table 6c.

The combined model-fitting step took 0.1824 s, and prediction across all 24 panels, including conservative traffic decoding, took 765.23 s on one CPU core. These are development costs for the specified implementations, not a latency comparison against a sufficiently developed traffic-assimilation method.

The finite-range comparison at 2,170 s contained 27 scalar truths within their original central 95% intervals, 14 within the positively weighted candidate range but outside those intervals, six within the completed range but outside the finite-log range, two within the finite-log range but outside the positive-weight range, and seven outside the completed range (Extended Data Table 6d). All seven targets for count-only Event 3 lay outside the completed range. With density observations for Event 1, five targets were inside the completed range but outside the finite-log range; its two remaining targets, future loss at 2,450 and 2,650 s, were inside the finite-log range but outside the positive-weight range. This panel had 24 zero-likelihood proposals and seven additional proposals whose finite log weights underflowed to zero, leaving one positive numerical weight. These are separate proposal-level counts, not additional target comparisons or events.

### Observational equivalence with different current receiving constraints

Both observation schemes at 1,470 s yielded identical vectors between continued closure and full restoration at 1,424 s: 23 count records and 37 count-plus-density records. Equality held in exact rational arithmetic for the continuous model and in the recorded values for the fixed fine-grid CTM, separately within each model (Extended Data Table 4). The initial report and available executed permission history were identical; the restoration truth was not included in the observations.

The latest J1 count interval was [1425,1440] s, and the latest J2 interval was [1440,1455] s. Both studied movements were red throughout the interiors of their respective intervals; the new green at the J1 right endpoint has zero integration measure. The latest available downstream-exit count ended at 1,395 s, and second-road density was measured at 1,410 s. The third-road upstream density zone, at coordinates 75–100 m from the road's beginning, was measured at 1,425 s. With the restored internal passage at 125 m, the backward release first reaches the nearest edge of that footprint at 1,430 s. In the 6.25-m/0.25-s CTM, the nearest measured cell is the fifth cell affected by one-step upstream dependence, so its first possible change is at 1,425.25 s, after the retained state. All earlier measurements share the same causal prefix.

At restoration, the upstream half of the third road contained $75/4$ vehicles, exactly its jam storage. The restored passage discharged at $C$ over the required 1,424–1,440-s history. The resulting density jump from $k_j=3/20$ to $k_c=9/260\,\mathrm{veh\,m^{-1}}$ has magnitude $3/26\,\mathrm{veh\,m^{-1}}$ and Rankine–Hugoniot speed $-25/6\,\mathrm{m\,s^{-1}}$. It reaches J2 at 1,454 s. In the permitted window [1458,1470] s, upstream sending is $C$ in both histories, but downstream receiving is zero under closure and $C$ after restoration. The continuous sending-opportunity losses are therefore $12C=75/13$ vehicles and zero. These are service-opportunity integrals, not counts of distinct blocked vehicles.

Continuous road inventories at the prediction time were $(825/208,3675/104,75/4)$ vehicles under continued closure and $(825/208,3075/104,175/26)$ vehicles after restoration. The second- and third-road targets therefore take distinct values in the same observation-equivalence class, as does current supply loss. Fine-grid inventories also differed (Extended Data Table 4). Its J2 discharge over the window was approximately $2.23\times10^{-13}$ vehicles under closure and $75/13$ vehicles after restoration, with respective sending-opportunity losses of approximately $75/13$ and zero. The numerical comparison retains the very small closure discharge; it does not determine a sharp release-front contact time.

Applying equation (S11), the continuous second- and third-road inventory fractions have target separations $2/13$ and $25/78$, and worst-case absolute-error lower bounds $1/13$ and $25/156$, respectively. The fine-grid bounds are approximately 0.0769231 and 0.1596794. Both traffic models give current capacity-loss extrema zero and one and minimax error $1/2$ for either observation scheme. The first-road target has zero separation in this pair (Extended Data Table 4c).

## Limitations

The 400-event historical-closure evaluation estimates support frequency and complete-demand benefit within one prescribed supply population, geometry, demand pattern and measurement-and-execution model. The physical-closure record, shared count origin, bounded clock error and command lateness are synthetic information assumptions, not demonstrated device or communication properties. With the prescribed initial traffic, demand and executed service known, historical physical closure alone suffices for the protected window; the count-based evaluation therefore establishes no incremental control advantage from the count readings. This analytical simplification does not apply automatically when those background inputs are uncertain. The two crossing loads are paired factors, and unchanged crossing components are deterministic shared accounts. The sample size concerns descriptive probability precision rather than a pre-established engineering benefit threshold. The small improvements and observed absence of directional harm do not establish practical sufficiency, field effectiveness, robustness to other traffic models or transfer to other networks. The per-action benefit bounds retain the prescribed crossing arrivals and downstream receiving conditions; their positivity is not implied by main-road records alone. The theoretical guarantee still requires every compatible past and every allowed execution to satisfy its premises; the sampled realized futures do not enumerate that full set.

The arrival-free-window proposition uses a different analytical domain: separate finite point-fluid buffers with retained waiting, action-independent ready arrivals, no incoming lane blocking and a common receiving road in free flow. Its pre-allocation joint request bound excludes downstream competition; a bound on realized admitted flow cannot replace it. Complete approach emptiness, all-entry actual passage, minimum travel time, applicable transitions and absolute timing reconnection need their own input evidence. No independent target-junction evaluation or practical benefit scale has been established for this condition. It does not extend the preceding 400-event evaluation to shared-lane microscopic traffic.

The 256-event inventory evaluation assesses unchanged outer-range procedures under one prescribed supply distribution, continuous traffic model and synthetic observation-error law. Its event-level confidence intervals quantify sampling uncertainty in simultaneous containment under those assumptions; they do not establish operational detector calibration or robustness to a different supply population or traffic physics. The full-storage comparator also contained every target, so high containment alone does not demonstrate informativeness. Most observation-based ranges remained equal to full storage, and the observed density increment was confined to two road–time targets. Necessary cumulative-flow constraints can admit states that are not realizable traffic histories; their broad ranges therefore do not establish fundamental non-identifiability or exact attainable inventory sets. Current supply loss and future restoration were left at their physical ranges. This inventory evaluation supplies neither a joint set of future traffic and supply histories nor evidence for action selection or directional non-increase of harm; those require a separate same-information comparison.

The competing-movement results concern a fixed finite set of futures and committed schedules with the complete history known at commitment. They do not use the earlier noisy-observation inventory ranges as a joint uncertainty set, establish empirical coverage, or test reconsideration after a new incident report. The phase bounds and clearance assumptions define a straight-movement model without pedestrians or priority vehicles, not compliance with a particular jurisdiction's requirements. The intersection result excludes the two tested transfers, not all possible adaptive interventions. Non-increase of the three directional loss endpoints does not guarantee every form of safety or welfare. Unadmitted demand is discarded without readmission; its recorded exposure is a finite-horizon lower bound rather than an external queue or eventual journey outcome. The two demand levels and two futures are paired synthetic cases, not independent sampled incidents.

The complete-demand comparison in equations (S19)–(S22) concerns retained external waiting, whereas the prescribed reference experiments remove unadmitted demand without readmission. Their recorded unadmitted counts and exposure are not a simulated external queue. The five-scenario accounting retains these attempted trips as uncompleted through $H$; its time-cost lower bound does not estimate their actual waiting, rerouting or eventual completion after $H$. The traveller-level interpretation of equation (S19) additionally requires the physical free-flow arrival bound; finite-grid numerical diffusion can violate that bound even though cumulative-flow order and the paired integral identity remain valid. That pointwise-service-reduction comparison excludes redistribution of green across time, competing traffic movements, turning flows and route choice, and does not establish operational signal safety. It rules out an aggregate service or delay benefit for pointwise service reductions in the stated serial model, rather than for signal control in general. Receiving-restricted green duration is also action-dependent: suppressing a green interval removes an opportunity to count receiving restriction. A smaller value of that diagnostic alone therefore cannot establish reduced physical queue propagation or reduced harm to the attempted-demand population.

The four closure durations describe one known-supply corridor with identical onset phase and immediate capacity restoration, rather than independent incidents or a precisely identified transition duration. Their integer-cycle spacing does not identify an effect of phase offset. The instantaneous intermediate criterion and pressure decomposition are a post-hoc explanation of these same histories, not an independent confirmation set. They isolate propagation memory within the specified approximation while holding its pulsed input and moving inventory fixed; they do not estimate the causal effect of changing actual signal service or attribute percentages of physical delay to the three algebraic terms. Exact timing agreement in these cases does not establish a general receiving theorem, issue-time prediction with unknown clearance, safe signal intervention or a physics-informed neural-network advantage. The fine-grid model retains small numerical rate precursors, including J2 reduction for the 60-s closure and J1 reduction for 180 s, where the continuous reference has no receiving restriction. Those precursors are not finite-amplitude arrival times or propagation categories. The four fixed-grid comparisons provide numerical sensitivity, not a new grid-convergence result.

In the single-road comparison, the three-grid decrease in maximum first-red position and density errors and in propagation-speed error does not establish an asymptotic convergence order or uniform improvement at every time. Successive position-error orders, calculated as $\log_2(E_{\Delta x}/E_{\Delta x/2})$, were 1.594 and 0.258. At 54 s, position errors were 0.480, 0.527 and 0.497 m. Numerical diffusion also caused discharge before the physical 36-s arrival time: 0.002899, $9.279\times10^{-5}$ and $2.117\times10^{-7}$ vehicles, respectively. Entrance-flow restriction diagnostics occurred at 1639, 1643 and 1645.75 s; these are not physical queue-front arrival times and do not replace the continuous 1650-s result. Interior Godunov flows were not independently recalculated at every numerical step in that comparison; independent interior density and inventory evaluation covers its retained observation times.

The two-signal corridor additionally covers interacting finite-storage road boundaries and complete stepwise numerical fluxes. Its disturbed numerical receiving-rate diagnostics begin at 1,233, 1,233.5 and 1,235 s at J2 and at 1,450, 1,450.5 and 1,450.75 s at J1. These small-rate precursors do not measure finite-amplitude queue arrival and do not establish the spatial propagation error across signal nodes. Ten of the 54 fixed finite-front comparisons lack a numerical position, and second-road speed is available only on the fine grid. Refinement is not uniformly beneficial: stationary second-road position errors are 0.899, 1.650 and 1.325 m, while full-profile errors are 1.888, 0.344 and 0.346 vehicles. Located profiles therefore do not establish a complete three-grid propagation comparison near either signal boundary, and density-front positions are not extrapolated into arrival-time estimates. Decreasing projected density errors and cumulative-flow errors likewise do not establish full-horizon continuous-field convergence.

These references represent prescribed signal service and an analytical internal passage loss, not observed incidents or a complex urban road network. The single-road reference establishes interior source-field coverage, but a complete birth-to-termination history of every traffic wave is not established. The comparisons do not establish adaptive signal-control benefits, cross-city generality or the predictive advantage of physics-informed neural networks. Planned demand removal also differs from systems with external queues and subsequent readmission.

The finite-catalogue probability measurements comprise one synthetic event whose capacity history is included in the prior and one additional history absent from it. Both share known geometry, initial traffic, demand, loss location, onset and signal plans. The eight predictive capacity histories omit the additional event's intermediate fractions and restoration time; its comparison provides a specific counterexample to uniformly beneficial conditioning, rather than performance over a population of unrepresented incidents. The deterministic numerical observations have no added measurement noise, and the working likelihood scales are not estimated instrument errors. Continuous–numerical discrepancy is retained but is not itself represented by the predictive state atoms, allowing narrow marginal intervals to miss numerical state targets even when their absolute errors are small. Replacing the state evaluation target does not remove numerical discrepancy from the observed inputs and likelihood; these comparisons do not isolate its causal contribution to posterior concentration from that of the finite supply catalogue. The primary numerical and secondary continuous state evaluations remain separate; neither is an independently observed operational endpoint. Prediction times, scalar targets and observation schemes are dependent descriptions within each prescribed event, and the two examples do not constitute a sampled incident population. Their interval containment is not population calibration, and marginal CRPS does not identify joint posterior dependence. Predictive performance beyond this trajectory catalogue requires independently observed supply losses, executed signal phases and high-frequency traffic-state measurements.

The newly drawn probability measurements comprise four development events from an assumed mathematical supply distribution, not an empirically estimated incident population. Three draws, Cases 1, 3 and 4, have zero capacity immediately after loss onset, although the assumed probability of initial closure is $1/4$; this small sample composition does not represent the population severity distribution. Their repeated prediction times and observation designs are dependent within-event comparisons. The prescribed Poisson counts, truncated-normal density errors and conditional independence are synthetic assumptions rather than measured detector characteristics. Using the same continuous traffic model for truth and prediction excludes continuous–numerical discrepancy from this comparison but does not establish robustness to misspecified traffic physics or observation errors. The 32 fixed predictive histories provide a finite importance approximation, not an established strong traffic-assimilation baseline. Improved event-averaged CRPS, small effective support and the observed marginal interval containment do not establish predictive calibration, joint posterior accuracy or population coverage. The four events were used for development rather than independent calibration or final performance evaluation; they do not demonstrate operational generalization or a learned-method advantage. Early recovery integration uses ideal continuous uniforms, whereas the original histories use numerical-grid uniforms; the two distributions are not exactly identical. The initial-capacity approximation remains finite, and the same used events provide the integration comparison rather than new confirmation. The 24 future targets across eight dependent observation panels are not 24 independent calibration samples. The early likelihood factorization is not valid at 1,470 or 2,170 s, when restoration can already affect available traffic measurements.

The observation-equivalence construction concerns one prediction time and a specified current J2 receiving-blockage category. Both capacity histories previously caused spillback; they are not distinguished by whether spillback ever occurred, and this comparison does not establish different historical two-signal cascade categories. Restoration of receiving capacity also leaves substantial upstream road inventory. The equivalent pair establishes an information limitation, not a population error rate, a calibrated probability distribution or a general assessment of sensor layouts. The inventory separations give lower bounds on full attainable-set diameters, not their complete extrema; equal first-road inventory in the pair does not establish identifiability over the admissible class. Current capacity-loss extrema are determined because the witnessed values attain its physical bounds, but neither its full marginal image nor the joint traffic-state image is enumerated. The pair midpoint is not thereby an optimal inventory estimate over all admissible histories, and the covering intervals are not confidence intervals. The histories belong to the same prescribed development corridor rather than independent observed incidents.

The learned estimators use eight training events and four tuning events from the same assumed supply distribution. Improvement varied across components and observation conditions: Event 4's recovery mean increased from 0.1144748 to 0.1468858, and count-only Event 3 at 2,170 s had combined CRPS 0.5768972 versus 0.2196443 for direct regression. The latter prediction and density-augmented Event 1 excluded all seven truths from their central 95% intervals. Density-augmented Events 2 and 4 also scored less favourably than direct regression at that time (Extended Data Table 6c). Late-time effective sample sizes ranged from approximately one to 2.2513, despite 32 distinct proposals per panel. Concentrated weights and these interval omissions limit the interpretation of favourable event means. The residual pool defines seven separate marginals, not an established calibrated joint predictive distribution. The two observation schemes use separate predefined proposal draws, so their differences are not a paired causal estimate of adding density measurements alone. The finite candidate ranges describe only these proposals: enclosing a truth does not establish a nearby candidate, dense marginal support or joint support across the seven targets, and the range categories do not causally attribute predictive error. The 56 late-time marginal comparisons remain dependent descriptions of four used tuning events, not independent calibration samples. This comparison does not establish population coverage, superiority over sufficiently developed traffic-assimilation methods or a physics-informed neural-network advantage; no independent calibration or final evaluation sample enters it.

The causal-prefix equality applies to the four specified supply histories and the available observations of one tuning event. It does not establish posterior numerical sufficiency, probability calibration or an advantage of a learned physical model. No additional independent event enters that calculation. The instantaneous point-capacity comparison establishes neither time-evolution stability nor network convergence or neural-model performance.

The conservative density result concerns a one-step cell-average map with identical prescribed demand, exit supply and passage permissions for paired states. Its real-arithmetic monotonicity and weighted $L^1$ relation are distinct from the finite floating-point comparisons. The residual-error bound controls this discrete map, not continuous-field entropy, spatial discretization error or posterior error. No complete traffic trajectory, new reference trajectory or neural training enters this comparison; it therefore supplies a physical discretization prerequisite rather than evidence of a physics-informed neural-network advantage.

The stratified particle comparison comprises one tuning event, not 42 independent observations of predictive performance. Its completed inference and independent numerical evaluation did not establish particle-number agreement. Resampling can restore a high effective sample size without restoring distinct initial ancestors, and the estimated initial-closure component mass is not the probability of current closure. Neither particle number is an established posterior reference. Without evaluation truths or scores, this comparison establishes numerical sensitivity rather than predictive calibration, traffic-assimilation superiority or a physics-informed neural-network advantage.

## Supplementary Reference

1. Jin, W.-L. Continuous formulations and analytical properties of the link transmission model. *Transportation Research Part B: Methodological* **74**, 88–103 (2015). https://doi.org/10.1016/j.trb.2014.12.006

2. Gneiting, T. & Raftery, A. E. Strictly proper scoring rules, prediction, and estimation. *J. Am. Stat. Assoc.* **102**, 359–378 (2007). https://doi.org/10.1198/016214506000001437

3. Colombo, R. M., Goatin, P. & Rosini, M. D. Conservation laws with unilateral constraints in traffic modeling. https://www-sop.inria.fr/members/Paola.Goatin/P2.pdf

4. Federal Highway Administration. *Traffic Signal Timing Manual*, Chs 3, 5–6 (2008). https://ops.fhwa.dot.gov/publications/fhwahop08024/

5. Grégoire, J., Qian, X., Frazzoli, E., de La Fortelle, A. & Wongpiromsarn, T. Capacity-aware backpressure traffic signal control. *IEEE Transactions on Control of Network Systems* **2**, 164–173 (2015). https://doi.org/10.1109/TCNS.2014.2378871
