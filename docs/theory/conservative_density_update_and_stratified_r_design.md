# Conservative density updates and atom stratified supply inference

This finite development step preserves the three physical roads, two signals, the internal point-capacity constraint and the original triangular fundamental diagram. It establishes discrete density-field prerequisites and a new probabilistic traffic-assimilation prototype, not a new traffic event population. The eight training and four tuning events retain their development roles.

## Density field update

For four control-volume means, let shared passage rates be the minimum of upstream demand, downstream receiving supply and prescribed signal or point-capacity permission. With fixed boundary demand and supply, the update is

$$T_i(\rho)=\rho_i+\frac{\Delta t}{\Delta x_i}(q_i-q_{i+1}).$$

At $\max(v,w)\Delta t/\Delta x_i\le1$, the triangular diagram gives a nondecreasing map in each density: below critical density only outgoing demand depends on the cell's own density; above critical density only incoming supply does. The diagonal slopes are at least $1-v\Delta t/\Delta x_i$ and $1-w\Delta t/\Delta x_i$, respectively, and neighbour slopes are nonnegative. Continuity extends monotonicity through branch changes. The empty-state image is nonnegative, and the jam-state image is at most jam density, proving the invariant interval without density clipping.

Shared interior rates cancel in the total vehicle balance. For ordered $a\le b$, entering flow is nonincreasing and exiting flow is nondecreasing in the corresponding boundary density, giving $M(Tb)-M(Ta)\le M(b)-M(a)$, where $M(\rho)=\sum_i\Delta x_i\rho_i$. Applying this inequality to componentwise minimum and maximum envelopes yields $\|Tu-Tz\|_{\Delta x}\le\|u-z\|_{\Delta x}$ for arbitrary admissible pairs. A candidate next field with discrete residual $r^n=\widehat\rho^{n+1}-T_n(\widehat\rho^n)$ consequently satisfies

$$\|\widehat\rho^m-\rho^m\|_{\Delta x}\le\|\widehat\rho^0-\rho^0\|_{\Delta x}+\sum_{n<m}\|r^n\|_{\Delta x}.$$

The field and reference must share boundary conditions and time-dependent permissions, and each candidate input mean must remain in the density interval. This is a discrete cell-mean bound, not a continuum entropy, supply-posterior or predictive-score bound. The fixed finite comparison uses six density pairs, twelve permission combinations and two legal time steps, including the limiting CFL value. It evaluates 144 combinations and their four envelope updates without a full traffic trajectory or neural training.

## Atom stratified causal traffic assimilation

The zero-initial-capacity branch has prior mass $1/4$ and three latent coordinates; the positive-capacity branch has mass $3/4$ and four coordinates. Each branch starts from its conditional prior. Its initial finite-likelihood support fraction and successive tempering normalization factors enter the evidence estimate $Z_b$. Branch posterior probabilities are $p_bZ_b/\sum_c p_cZ_c$. A sampled empty support is unresolved finite-sample support, not evidence that the physical branch has zero probability.

Within each branch, independently reflected Gaussian coordinates and a prior-uniform mixture preserve the uniform latent measure, so Metropolis moves use the tempered likelihood ratio. The visible likelihood is evaluated only on its causal measurement prefix; complete trajectories are produced for retained forecast particles. Exact horizon and capacity-stage tuples share physical calculations. This changes computational factorization and prior stratification while preserving the observation model, signal permissions and supply population.

The canonical first tuning event uses all three issue times and both observation schemes, with 32 and 64 particles in each branch. Independent readout closes physical equations, original likelihoods, tempering evidence, resampling ancestry, acceptance and forecasts panel by panel. The original Wasserstein and central-interval comparisons remain 0.02 and 0.05. Budgets are 19,584 prefix callbacks, 1,152 complete forecast calls, zero CTM trajectories, and 5,400 seconds with 512 MiB for each construction and independent readout. This is a separate new method attempt; the earlier incomplete SMC remains unchanged. No evaluation labels, calibration events or final held-out events enter this numerical comparison.
