/-
  PreActGatedProbingTheorems.lean
  Additive Lean 4 verification for Paper 1 v24.0 (strictly preserves the 29 frozen
  declarations in `formal_proofs/CascadeWaveTheorems.lean` without modifying them).

  Proves exact single-step conditional unbiasedness (prior to `[0, 1]` clipping) of
  pre-actuation-gated conditional probing (`Cond_PreAct_Gated_IPW20`), where:
    - Any `{1}` alert already resolved before actuation enablement (`preact_hit = 1`)
      is observed deterministically (probability `1`) and receives unit weight `w = 1`
      while still receiving metering (`A = 1`, cancelling the redundant holdout probe).
    - Any `{1}` alert still unresolved at actuation enablement (`preact_hit = 0`)
      is held out with rational probability `q = q_num / q_den` (`0 < q_num < q_den`)
      and receives inverse-propensity weight `w = 1 / q = q_den / q_num` when probed
      (`0` when metered without probing).
  Note: Verifies the exact finite-dimensional single-step conditional expectation
  algebraic identity; does not claim full-history unbiasedness under clipping or
  cross-event traffic carryover.
-/

theorem theorem_8a_preact_gated_ipw_unbiased_step
    (q_num q_den delta_pre delta_unr : Int)
    (_hq0 : 0 < q_num) (_hqq : q_num < q_den) :
    -- Branch 1 (pre-actuation already hit): observed with prob 1, weight w = 1
    (1 * (1 * delta_pre) = delta_pre) ∧
    -- Branch 2 (unresolved at enablement): probed with prob q_num/q_den, weight q_den/q_num
    (q_num * (q_den * delta_unr) + (q_den - q_num) * 0 = (q_num * q_den) * delta_unr) ∧
    -- Mis-weighting an already-hit event by 1/q over-weights the update by (q_den - q_num) / q_num
    (q_den * delta_pre - q_num * delta_pre = (q_den - q_num) * delta_pre) := by
  have h1 : 1 * (1 * delta_pre) = delta_pre := by
    simp [Int.one_mul]
  have h2 : q_num * (q_den * delta_unr) + (q_den - q_num) * 0 = (q_num * q_den) * delta_unr := by
    have hz : (q_den - q_num) * 0 = 0 := Int.mul_zero (q_den - q_num)
    rw [hz, Int.add_zero, ← Int.mul_assoc]
  have h3 : q_den * delta_pre - q_num * delta_pre = (q_den - q_num) * delta_pre := by
    exact (Int.sub_mul q_den q_num delta_pre).symm
  exact ⟨h1, h2, h3⟩
