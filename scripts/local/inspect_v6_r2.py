import json
import pathlib

d = json.loads(pathlib.Path("artifacts/remote_evidence/v6_audit_20261204/v6_r2_ca_zero_leakage_summary.json").read_text(encoding="utf-8"))
print("GOV:", d["governance"])
for mk, mv in d["h1_by_month"].items():
    fr, mr, pl = mv["full_real"], mv["matched_real_only"], mv["placebo"]
    wmr, wpl = mr["wedges"]["shadow_wedge"], pl["wedges"]["shadow_wedge"]
    print(
        f"{mk:24s} | N_full={fr['n']:5d} N_match={mr['n']:5d} rescued_FN={fr['rescued_long_fn_count']:2d} | "
        f"prop={100*mr['prop_rate']:5.2f}% vs {100*pl['prop_rate']:5.2f}% ({mr['prop_rate']/max(1e-6,pl['prop_rate']):.2f}x) | "
        f"sh_b={100*mr['sh_b_all']:4.2f}% vs {100*pl['sh_b_all']:4.2f}% ({mr['sh_b_all']/max(1e-6,pl['sh_b_all']):.2f}x) | "
        f"sh_n={100*mr['sh_n_all']:4.2f}% (gt:{100*mr['sh_n_strict_gt_all']:4.2f}%) vs {100*pl['sh_n_all']:4.2f}% | "
        f"wedge_u={100*wmr['sh_b_all']:4.2f}% vs {100*wpl['sh_b_all']:4.2f}% ({wmr['sh_b_all']/max(1e-6,wpl['sh_b_all']):.2f}x) | "
        f"wedge_c={100*(wmr['sh_b_given_prop'] or 0):4.1f}%({wmr['n_prop']}) vs {100*(wpl['sh_b_given_prop'] or 0):4.1f}%({wpl['n_prop']})"
    )

for sk, sv in d["h2_zero_leakage_ladders"].items():
    meta = {k: v for k, v in sv.items() if k != "rungs"}
    print(f"\n=== H2 {sk} {meta} ===")
    for rk, rv in sv["rungs"].items():
        for mn, mv in rv.items():
            c_a = mv["cal_2023_10"]["auroc"]
            v_a = mv["val_2024_05"]["auroc"]
            l_a = mv["unopened_test_2024_10"]["auroc"]
            l_e = mv["unopened_test_2024_10"].get("ece")
            l_b = mv["unopened_test_2024_10"].get("brier")
            print(f"  {rk:28s} | {mn:20s} | cal={c_a} | val={v_a} | UNOPENED_24_10={l_a} (brier={l_b}, ece={l_e})")
            if "split_conformal_unopened_2024_10" in mv:
                sc = mv["split_conformal_unopened_2024_10"]
                sm = sc["marginal_split_conformal"]
                mo = sc["mondrian_class_conditional_conformal"]
                ac = sc["online_aci_gibbs_candes"]
                print(
                    f"     SplitConf: marg={sm['marginal_coverage']} pos={sm['positive_class_coverage']} "
                    f"amb={sm['ambiguous_two_label_rate']} s_neg={sm['singleton_neg_rate']} s_pos={sm['singleton_pos_rate']} "
                    f"triv_neg={sm['trivial_always_neg_coverage']}"
                )
                print(
                    f"     Mondrian : marg={mo['marginal_coverage']} pos={mo['positive_class_coverage']} "
                    f"amb={mo['ambiguous_two_label_rate']} s_neg={mo['singleton_neg_rate']} s_pos={mo['singleton_pos_rate']}"
                )
                print(
                    f"     OnlineACI: marg={ac['marginal_coverage']} pos={ac['positive_class_coverage']} "
                    f"amb={ac['ambiguous_rate']}"
                )
