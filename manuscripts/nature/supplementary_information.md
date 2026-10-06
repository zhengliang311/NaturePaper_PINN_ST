# Supplementary information

## Supplementary Methods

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

## Supplementary Notes

Independent evaluation covered the constant and gradually changing boundary sources, their physically reachable domains, active branches and attachment to the equal-value interface throughout $0<t\le T$ and $0<x<L$. Characteristic propagation occurs at $v$ for entrance sources and $-w$ for downstream sources. Only positive-length active interior contacts represent internal waves; source partitions and zero-length boundary contacts are not additional queues or independent observations.

Reduced service produced first entrance contact and sustained receiving restriction at exactly $1650\,\mathrm{s}$. There were seven receiving-limited intervals, compared with none under unchanged service. At $T$, $U(T)=22527/208\,\mathrm{veh}$, equal to the cumulative discharge deficit. Both scenarios retained $2625/208\,\mathrm{veh}$ on the road. Receiving restriction is identified by $\gamma=0$ and $R<d$ over a positive-duration interval, not by a red indication alone. Inventory recovery and cumulative service recovery are therefore separate quantities.

## Limitations

This reference represents prescribed signal service on one homogeneous road, not an observed incident or an interacting urban road network. It establishes continuous boundary relations and interior source-field coverage, but not a complete birth-to-termination history of every traffic wave. It does not establish multi-road numerical convergence, adaptive signal-control benefits, cross-city generality or the predictive advantage of physics-informed neural networks. Planned demand removal also differs from systems with external queues and subsequent readmission.

## Supplementary Reference

1. Jin, W.-L. *Continuous formulations and analytical properties of the link transmission model*. arXiv:1405.7080 (2014). https://arxiv.org/abs/1405.7080
