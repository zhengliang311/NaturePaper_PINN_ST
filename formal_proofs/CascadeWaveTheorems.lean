/-
  CascadeWaveTheorems.lean
  Machine-checked Lean 4 (v4.36.0) formal proofs of the analytical theorems
  and counterexamples in:
    "Upstream congestion after road incidents and the timing of signal control"

  Zero external dependencies (pure Lean 4 core + exact `Rat`/`Int` arithmetic),
  zero `sorry`, zero axioms beyond Lean's standard core.

  Verified theorems:
    1. Two-front intersection and exact junction first-reach criterion
       (crediting Taylor et al. 2017 Eq. (10) for maximum reach x*), strictly
       separating non-zero contact duration (open lower bound) from zero-measure
       grazing contact (boundary equality), and separating first-arrival lag
       (L/s - Delta) from two-front catch-up lag (s*Delta/(w - s)).
    2. Signal-averaged secant speed w_bar(gamma): exact strict inequality
       w_bar < gamma * w, exact rational corner bounds [1.949, 2.495] m/s for
       w=5, vf in [15,18], gamma in [0.46,0.56], and a formal machine-checked
       counterexample proving that reducing green ratio gamma does NOT
       universally increase s / w_bar under demand coupling.
    3. Observability horizon-inversion necessary lead-time condition and
       monotone contraction under spatial offset, aggregation, and reporting delay.
    4. Exact discrete cumulative-count vehicle conservation identity and
       finite-storage upstream holding non-overflow sufficiency condition.
-/

namespace CascadeWaveTheorems

/-! ## Helper exact-arithmetic lemmas over `Int` and `Rat` -/

/-- Positive product of positive rationals (using cross-multiplied integer form for core Lean 4). -/
structure PosRat where
  num : Int
  den : Int
  num_pos : 0 < num
  den_pos : 0 < den

/-- Exact rational equality via cross-multiplication: a/b = c/d iff a*d = c*b. -/
def req (a b c d : Int) : Prop := a * d = c * b

/-- Exact rational strict inequality for positive denominators: a/b < c/d iff a*d < c*b. -/
def rlt (a b c d : Int) : Prop := a * d < c * b

/-- Exact rational non-strict inequality for positive denominators: a/b <= c/d iff a*d <= c*b. -/
def rle (a b c d : Int) : Prop := a * d ≤ c * b

/-! ## Theorem 1: Two-Front Intersection, First-Reach Criterion, and Grazing Separation -/

/--
  Theorem 1a (Two-Front Meeting Identity; cf. Taylor et al. 2017 Eq. (10)):
  For growth speed `s > 0`, release speed `w > s`, and restriction duration `Delta > 0`,
  let catch-up lag be `t_catch = s * Delta / (w - s)` (so `t* = Delta + t_catch = w * Delta / (w - s)`),
  and maximum queue reach be `x* = s * w * Delta / (w - s)`.
  Then at `t*`, the growing queue tail `s * t*` and the post-clearance release front
  `w * (t* - Delta)` are algebraically identical and both equal `x*`.
-/
theorem theorem_1a_two_front_exact_meeting (s w Delta : Int)
    (_hs : 0 < s) (_hsw : s < w) (_hd : 0 < Delta) :
    let x_tail_num := s * (w * Delta)
    let x_rel_num  := w * (s * Delta)
    let x_star_num := s * w * Delta
    x_tail_num = x_star_num ∧ x_rel_num = x_star_num := by
  constructor
  · -- s * (w * Delta) = s * w * Delta
    exact (Int.mul_assoc s w Delta).symm
  · -- w * (s * Delta) = s * w * Delta
    rw [← Int.mul_assoc w s Delta, Int.mul_comm w s]

/--
  Theorem 1b (Strict Post-Clearance Junction Contact vs. Zero-Measure Grazing):
  Let an upstream junction lie at distance `L > 0` from the bottleneck.
  - First arrival time of the queue tail at `L`: `t_arr = L / s`.
  - Arrival time of the release front at `L`:    `t_rel = Delta + L / w = (Delta * w + L) / w`.
  - Contact duration at `L` (scaled by `s * w > 0`):
        `D_scaled = s * w * (t_rel - t_arr) = s * w * Delta - L * (w - s)`.
  - First-arrival post-clearance lag (scaled by `s > 0`):
        `Lag_arr_scaled = s * (t_arr - Delta) = L - s * Delta`.

  We prove:
  (i)  Strict open lower bound `1 - s/w < s*Delta/L < 1` (equivalently `s*Delta < L` and
       `L*(w - s) < s*w*Delta`) implies BOTH strictly positive post-clearance arrival lag
       (`L - s*Delta > 0`) AND strictly positive contact duration (`D_scaled > 0`).
  (ii) Boundary equality `s*Delta/L = 1 - s/w` (equivalently `L*(w - s) = s*w*Delta`) implies
       exact ZERO contact duration (`D_scaled = 0`, instantaneous grazing) AND exact equality
       between first-arrival lag `L/s - Delta` and two-front catch-up lag `s*Delta/(w - s)`.
-/
theorem theorem_1b_open_contact_positive_duration (s w Delta L : Int)
    (_hs : 0 < s) (_hsw : s < w) (_hd : 0 < Delta) (_hL : 0 < L)
    (h_post : s * Delta < L)
    (h_open : L * (w - s) < s * w * Delta) :
    0 < L - s * Delta ∧ 0 < s * w * Delta - L * (w - s) := by
  constructor <;> omega

theorem theorem_1b_grazing_equality_zero_duration (s w Delta L : Int)
    (_hs : 0 < s) (_hsw : s < w) (_hd : 0 < Delta) (_hL : 0 < L)
    (h_graze : L * (w - s) = s * w * Delta) :
    -- 1. Contact duration is identically zero
    s * w * Delta - L * (w - s) = 0 ∧
    -- 2. First-arrival lag (L - s*Delta)/s equals catch-up lag (s*Delta)/(w - s)
    (L - s * Delta) * (w - s) = s * (s * Delta) := by
  constructor
  · omega
  · have h1 : (L - s * Delta) * (w - s) = L * (w - s) - (s * Delta) * (w - s) :=
      Int.sub_mul L (s * Delta) (w - s)
    have h2 : (s * Delta) * (w - s) = s * Delta * w - s * Delta * s :=
      Int.mul_sub (s * Delta) w s
    have h3 : s * Delta * w = s * w * Delta := by
      rw [Int.mul_assoc s Delta w, Int.mul_comm Delta w, ← Int.mul_assoc s w Delta]
    have h4 : s * Delta * s = s * (s * Delta) := by
      rw [Int.mul_comm (s * Delta) s]
    omega

/--
  Theorem 1c (Strict Ordering Between First-Arrival Lag and Catch-Up Lag):
  On the entire post-clearance shadow band `s*Delta < L` and `L*(w - s) <= s*w*Delta`,
  the first-arrival lag `L/s - Delta` is strictly positive and never exceeds the
  two-front catch-up lag `s*Delta/(w - s)`:
      `0 < (L - s*Delta) / s  <=  (s*Delta) / (w - s)`,
  expressed exactly over positive denominators `s > 0` and `w - s > 0`.
-/
theorem theorem_1c_lag_ordering (s w Delta L : Int)
    (_hs : 0 < s) (_hsw : s < w) (_hd : 0 < Delta)
    (h_post : s * Delta < L)
    (h_reach : L * (w - s) ≤ s * w * Delta) :
    0 < L - s * Delta ∧ (L - s * Delta) * (w - s) ≤ s * (s * Delta) := by
  constructor
  · omega
  · have h1 : (L - s * Delta) * (w - s) = L * (w - s) - (s * Delta) * (w - s) :=
      Int.sub_mul L (s * Delta) (w - s)
    have h2 : (s * Delta) * (w - s) = s * Delta * w - s * Delta * s :=
      Int.mul_sub (s * Delta) w s
    have h3 : s * Delta * w = s * w * Delta := by
      rw [Int.mul_assoc s Delta w, Int.mul_comm Delta w, ← Int.mul_assoc s w Delta]
    have h4 : s * Delta * s = s * (s * Delta) := by
      rw [Int.mul_comm (s * Delta) s]
    omega

/-! ## Theorem 2: Signal-Averaged Secant Speed Exact Bounds & Non-Monotonicity Counterexample -/

/--
  Theorem 2a (Exact Secant Deficit):
  Whenever `v_f > 0`, `w > 0`, and `0 < gamma < 1`, the secant denominator
  `v_f + (1 - gamma) * w` is strictly larger than `v_f`, so `w_bar < gamma * w`.
  Using integer cross-multiplication with `gamma = g_num / g_den`, `0 < g_num < g_den`:
    `w_bar = (g_num * w * vf) / (g_den * vf + (g_den - g_num) * w)`
  strictly lies below `gamma * w = (g_num * w) / g_den`.
-/
theorem theorem_2a_secant_strictly_below_linear (vf w g_num g_den : Int)
    (_hvf : 0 < vf) (hw : 0 < w) (hg0 : 0 < g_num) (hg1 : g_num < g_den) :
    (g_num * w * vf) * g_den < (g_num * w) * (g_den * vf + (g_den - g_num) * w) := by
  have hdiff : 0 < g_den - g_num := by omega
  have hgw : 0 < g_num * w := Int.mul_pos hg0 hw
  have hextra : 0 < (g_den - g_num) * w := Int.mul_pos hdiff hw
  have hprod : 0 < (g_num * w) * ((g_den - g_num) * w) := Int.mul_pos hgw hextra
  have h1 : (g_num * w) * (g_den * vf + (g_den - g_num) * w)
      = (g_num * w) * (g_den * vf) + (g_num * w) * ((g_den - g_num) * w) :=
    Int.mul_add (g_num * w) (g_den * vf) ((g_den - g_num) * w)
  have h2 : (g_num * w * vf) * g_den = (g_num * w) * (g_den * vf) := by
    rw [Int.mul_assoc (g_num * w) vf g_den, Int.mul_comm vf g_den]
  omega

/-- Exact numerator and positive denominator of `w_bar(vf, w, g_num / g_den)`:
    `w_bar = (g_num * w * vf) / (g_den * vf + (g_den - g_num) * w)`. -/
def wBarNum (vf w g_num : Int) : Int := g_num * w * vf
def wBarDen (vf w g_num g_den : Int) : Int := g_den * vf + (g_den - g_num) * w

/--
  Theorem 2b (Exact Corner Evaluation Curing the v5.0 Arithmetic Error):
  For `w = 5 m/s`, `v_f in [15, 18] m/s`, and `gamma in [0.46, 0.56]`:
  - Lower corner `(vf=15, w=5, gamma=46/100)` equals `115/59`, strictly in `(1.9491, 1.9492)`
    (NOT `2.30 m/s`!).
  - Upper corner `(vf=18, w=5, gamma=56/100)` equals `252/101`, strictly in `(2.4950, 2.4951)`
    (NOT `2.80 m/s`!).
  All equalities and inequalities are verified in Lean 4's pure kernel via exact integer
  cross-multiplication (no floating point, no `native_decide`).
-/
theorem theorem_2b_exact_secant_corner_bounds :
    let n_lo := wBarNum 15 5 46
    let d_lo := wBarDen 15 5 46 100
    let n_hi := wBarNum 18 5 56
    let d_hi := wBarDen 18 5 56 100
    0 < d_lo ∧ 0 < d_hi ∧
    req n_lo d_lo 115 59 ∧
    rlt 19491 10000 n_lo d_lo ∧
    rlt n_lo d_lo 19492 10000 ∧
    req n_hi d_hi 252 101 ∧
    rlt 24950 10000 n_hi d_hi ∧
    rlt n_hi d_hi 24951 10000 := by
  unfold wBarNum wBarDen req rlt
  omega

/--
  Theorem 2c (Formal Counterexample to Universal Shadow-Wedge Widening Under Lower Green Ratio):
  Under a triangular fundamental diagram with `v_f = 15 m/s`, `w = 5 m/s`, `k_j = 1 veh/m`
  (hence `Q_cap = 15/4`), bottleneck discharge `q_i = (1/2) Q_cap = 15/8`, and demand-coupled
  arrival `q_0(gamma) = (4/5) gamma Q_cap = 3 * gamma`:
    - At `gamma = 1`:      `q_0 = 3`, `k_0 = 1/5`, `k_b = 5/8`, `s = (9/8)/(17/40) = 45/17`,
                           `w_bar = 5`, so `s / w_bar = 9 / 17` (~0.52941).
    - At `gamma = 65/100`: `q_0 = 39/20`, `k_0 = 13/100`, `k_b = 5/8`,
                           `s = (3/40)/(99/200) = 5/33`,
                           `w_bar = (13/20 * 5 * 15) / (15 + 7/20 * 5) = 195/67`,
                           so `s / w_bar = (5/33) / (195/67) = 67 / 1287` (~0.05206).
  We machine-verify EVERY intermediate algebraic identity and prove that BOTH operating points
  satisfy `q_i < q_0 < gamma * Q_cap`, yet reducing `gamma` from `1` to `0.65` STRICTLY DECREASES
  `s / w_bar` from `9/17 ∈ (0.529, 0.530)` down to `67/1287 ∈ (0.052, 0.053)`!
-/
theorem theorem_2c_green_ratio_non_monotonicity_counterexample :
    -- Exact rational parameters (num, den) with positive denominators:
    -- Q_cap = 15/4, q_i = 15/8
    let qcap_n : Int := 15;  let qcap_d : Int := 4
    let qi_n   : Int := 15;  let qi_d   : Int := 8
    -- High-green point: gamma_hi = 1/1 -> q0_hi = 3/1, k0_hi = 1/5, kb = 5/8
    let q0_hi_n : Int := 3;  let q0_hi_d : Int := 1
    let gcap_hi_n : Int := 15; let gcap_hi_d : Int := 4
    -- Exact Rankine-Hugoniot s_hi = (q0_hi - qi) / (kb - k0_hi) = (9/8) / (17/40) = 45/17
    -- Exact w_bar_hi = wBar(15, 5, 1/1) = 5/1 -> r_hi = s_hi / w_bar_hi = 9/17
    let dq_hi_n : Int := q0_hi_n * qi_d - qi_n * q0_hi_d  -- 9
    let dq_hi_d : Int := q0_hi_d * qi_d                    -- 8
    let dk_hi_n : Int := 5 * 5 - 1 * 8                     -- 17 (since kb=5/8, k0=1/5)
    let dk_hi_d : Int := 8 * 5                             -- 40
    let s_hi_n  : Int := dq_hi_n * dk_hi_d
    let s_hi_d  : Int := dq_hi_d * dk_hi_n
    let wb_hi_n : Int := wBarNum 15 5 1
    let wb_hi_d : Int := wBarDen 15 5 1 1
    let r_hi_n  : Int := s_hi_n * wb_hi_d
    let r_hi_d  : Int := s_hi_d * wb_hi_n
    -- Low-green point: gamma_lo = 65/100 = 13/20 -> q0_lo = (4/5)*(13/20)*(15/4) = 39/20,
    -- k0_lo = q0_lo / 15 = 13/100, kb = 5/8
    let q0_lo_n   : Int := 39;   let q0_lo_d   : Int := 20
    let gcap_lo_n : Int := 195;  let gcap_lo_d : Int := 80  -- (13/20)*(15/4)
    let dq_lo_n : Int := q0_lo_n * qi_d - qi_n * q0_lo_d
    let dq_lo_d : Int := q0_lo_d * qi_d
    let dk_lo_n : Int := 5 * 100 - 13 * 8
    let dk_lo_d : Int := 8 * 100
    let s_lo_n  : Int := dq_lo_n * dk_lo_d
    let s_lo_d  : Int := dq_lo_d * dk_lo_n
    let wb_lo_n : Int := wBarNum 15 5 13
    let wb_lo_d : Int := wBarDen 15 5 13 20
    let r_lo_n  : Int := s_lo_n * wb_lo_d
    let r_lo_d  : Int := s_lo_d * wb_lo_n
    -- 1. Check fundamental diagram capacity Q_cap = vf*w*kj / (vf + w) = 15/4 and q0 = (4/5)*gamma*Q_cap
    req (15 * 5 * 1) (15 + 5) qcap_n qcap_d ∧
    req (4 * 1 * qcap_n) (5 * 1 * qcap_d) q0_hi_n q0_hi_d ∧
    req (4 * 13 * qcap_n) (5 * 20 * qcap_d) q0_lo_n q0_lo_d ∧
    req (13 * qcap_n) (20 * qcap_d) gcap_lo_n gcap_lo_d ∧
    -- 2. Check kb = kj - qi/w = 1 - (15/8)/5 = 5/8 and k0_lo = q0_lo / 15 = 13/100
    req (1 * 40 - 15) 40 5 8 ∧
    req q0_lo_n (q0_lo_d * 15) 13 100 ∧
    -- 3. Both operating points satisfy strict queue growth: qi < q0 < gamma * Q_cap
    rlt qi_n qi_d q0_hi_n q0_hi_d ∧ rlt q0_hi_n q0_hi_d gcap_hi_n gcap_hi_d ∧
    rlt qi_n qi_d q0_lo_n q0_lo_d ∧ rlt q0_lo_n q0_lo_d gcap_lo_n gcap_lo_d ∧
    -- 4. Exact reduced ratios: r_hi = 9/17 in (0.529, 0.530), r_lo = 67/1287 in (0.052, 0.053)
    0 < r_hi_d ∧ 0 < r_lo_d ∧
    req r_hi_n r_hi_d 9 17 ∧
    req r_lo_n r_lo_d 67 1287 ∧
    rlt 529 1000 r_hi_n r_hi_d ∧ rlt r_hi_n r_hi_d 530 1000 ∧
    rlt 52 1000 r_lo_n r_lo_d ∧ rlt r_lo_n r_lo_d 53 1000 ∧
    -- 5. Strict non-monotonicity: lowering gamma from 1 to 0.65 STRICTLY REDUCES s / w_bar!
    rlt r_lo_n r_lo_d r_hi_n r_hi_d := by
  unfold wBarNum wBarDen req rlt
  omega

/-! ## Theorem 3: Observability Horizon-Inversion Necessary Lead-Time Condition -/

/--
  Theorem 3 (Observability Horizon-Inversion Condition & Monotone Contraction):
  Scaled by `s > 0`, actionable lead time is
      `Lambda_scaled = L - (L_det + s * (dt_agg + tau_rep + tau_exec))`.
  Actionability (`Lambda_scaled > 0`) holds iff the cascade arrival time strictly
  exceeds the sum of wave-to-detector travel time and sensing/reporting/execution lags,
  and any non-negative increase in `L_det`, `dt_agg`, `tau_rep`, or `tau_exec`
  monotonically reduces actionable lead time.
-/
theorem theorem_3_horizon_inversion_monotone
    (s L L_det dt_agg tau_rep tau_exec dL dAgg dRep dExec : Int)
    (hs : 0 < s) (hL : 0 ≤ dL) (hA : 0 ≤ dAgg) (hR : 0 ≤ dRep) (hE : 0 ≤ dExec) :
    let lam1 := L - (L_det + s * (dt_agg + tau_rep + tau_exec))
    let lam2 := L - ((L_det + dL) + s * ((dt_agg + dAgg) + (tau_rep + dRep) + (tau_exec + dExec)))
    lam2 ≤ lam1 := by
  have hsum : 0 ≤ dAgg + dRep + dExec := by omega
  have hmul : 0 ≤ s * (dAgg + dRep + dExec) := Int.mul_nonneg (by omega) hsum
  have hexp : s * ((dt_agg + dAgg) + (tau_rep + dRep) + (tau_exec + dExec))
      = s * (dt_agg + tau_rep + tau_exec) + s * (dAgg + dRep + dExec) := by
    have hre : (dt_agg + dAgg) + (tau_rep + dRep) + (tau_exec + dExec)
        = (dt_agg + tau_rep + tau_exec) + (dAgg + dRep + dExec) := by omega
    rw [hre, Int.mul_add]
  omega

/-! ## Theorem 4: Discrete Cumulative-Count Conservation & Upstream Storage Non-Overflow Condition -/

/--
  Theorem 4a (Exact Attempted-Demand Vehicle Conservation Identity):
  For cumulative attempted arrivals `A`, cumulative admitted inflows `N_in`,
  and cumulative exits `N_out`, defining external unentered queue `Q_ext = A - N_in`
  and link vehicle inventory `I = N_in - N_out`, total attempted demand satisfies
  exact conservation `Q_ext + I + N_out = A` identically at every time step.
-/
theorem theorem_4a_exact_vehicle_conservation (A N_in N_out : Int) :
    (A - N_in) + (N_in - N_out) + N_out = A := by
  omega

/--
  Theorem 4b (Finite-Storage Upstream Holding Non-Overflow Boundary):
  Suppose upstream holding restricts corridor outflow from `c_base` to `c_hold < c_base`
  over a holding interval of length `H_hold > 0` while upstream arrivals occur at rate `q_up > c_hold`.
  Let `I_0` be initial upstream link inventory and `K_up` be upstream link jam storage capacity.
  Then holding prevents upstream spillback onto the next upstream junction iff the remaining
  buffer space `K_up - I_0` covers the net accumulated queue `(q_up - c_hold) * H_hold`:
      `(q_up - c_hold) * H_hold <= K_up - I_0`.
  Whenever `(q_up - c_hold) * H_hold > K_up - I_0`, fixed-duration holding necessarily
  exhausts upstream storage by a strictly positive overflow deficit.
-/
theorem theorem_4b_upstream_storage_phase_boundary
    (K_up I_0 q_up c_hold H_hold : Int)
    (_hH : 0 < H_hold) (_hq : c_hold < q_up) :
    let I_end := I_0 + (q_up - c_hold) * H_hold
    (I_end ≤ K_up ↔ (q_up - c_hold) * H_hold ≤ K_up - I_0) ∧
    (K_up < I_end ↔ K_up - I_0 < (q_up - c_hold) * H_hold) := by
  constructor <;> omega

end CascadeWaveTheorems
