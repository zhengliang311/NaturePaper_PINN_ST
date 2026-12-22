#!/usr/bin/env python3
"""Read-only checks for NaturePaper_PINN_ST, v26.2 at 3ee2c8fc30f4221ba99066b6d0ff4c25a5e5a3b1.
Run with Python 3.10+ and SciPy, from outside the checkout:
    python V262_B3_Delta_Checks.py /path/to/NaturePaper_PINN_ST
    python V262_B3_Delta_Checks.py /path/to/NaturePaper_PINN_ST --csv movements.csv
The optional output must be new. No repository modules, remote services or simulation are used.
All CIs in the CSV are paired, two-sided Bonferroni t intervals within a contrast and stratum.
Rank tests follow the declared rule, with exact decimal differences before handling tied ranks.
Noisy is the lagged sensor arm. Delay units are vehicle-hours per 90-minute shift.
This derivative audit is independent of the publisher and does not certify scheduling chronology.
"""
import argparse
import csv
import json
import math
import random
import re
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from statistics import mean, stdev
from scipy.stats import norm, t

cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("root", type=Path)
cli.add_argument("--csv", type=Path, help="Write the movement contrasts to a new CSV file")
opt = cli.parse_args()
root = opt.root.resolve()
ev = root / "artifacts" / "remote_evidence"
v25 = ev / "v25_closure_20261219"
v12 = ev / "v12_closure_20261207"
paper = root / "paper"
def j(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))
def dec(x):
    return Decimal(str(x))
def ratio_pair(x, y):
    return 100 * mean(x) / mean(y)

keys = dict(F="Baseline_Fixed", A="Always_Meter", C="Mondrian_Aug_Censored",
            P="Mondrian_Aug_IPW20", B="Cancel_Only_PreAct_IPW20",
            G="Cond_PreAct_Gated_IPW20", S="Censored_PreAct_Obs", N="Cond_PreAct_SensorNoise_IPW20")
names = {"main_affected":"Affected arterial", "main_opposing":"Opposing arterial",
         "crit_cross":"Critical cross", "upstream_cross":"Upstream cross",
         "downstream_cross":"Downstream cross", "bypass_diverted":"Bypass diverted"}
strata = {"bcn1875_b0":"BCN 0%", "slc_b0":"SLC 0%", "slc_b20":"SLC 20%",
          "bcn1875_b0_oos":"BCN unseen 0% bypass", "bcn1875_b20_oos":"BCN unseen diversion"}
original = j(v25 / "v25_1_armB_and_true_cont_summary.json")["strata"]
unseen = j(v25 / "v25_2_oos_transfer_and_sensor_summary.json")["strata"]
data = {**original, **unseen}
assert set(data) == set(strata)
ms = (paper/"manuscript_v26_nature_cities.md").read_text(encoding="utf-8-sig")
si = (paper/"supplementary_information_v26.md").read_text(encoding="utf-8-sig")
refs = list(map(int,re.findall(r"^(\d+)\. ",ms.split("## References")[-1], re.M)))
assert refs == list(range(1,51))
for s in ["NA_zero_ctrl","statistically null","101..120","fork parity","Stage-1","Stage-2"]:
    assert s not in ms+si, s
print("Reference list 1-50 and prose cleanup checked.")
with (paper/"source_data_v26/Source_Data_Fig2.csv").open(encoding="utf-8-sig") as f:
    missing = [z["aux"] for z in csv.DictReader(f) if "NA_zero_ctrl" in z["aux"]]
counts = [int(re.search(r"n_ctrl=(\d+)",s)[1]) for s in missing]
assert counts == [107,118,40,54,170] and all("ctrl_rate=0.0000" in s for s in missing)
print("SI 59: zero control events, not zero observations. Control denominators:",counts)

# Upper bounds on significance levels are in thousandths. No effect sizes inferred from them.
pools = j(v12 / "v12_c1a_connected_endpoint_bundles.json")["strata"]
def quant(cell, y, a):
    scores = pools[cell][f"cal_s{y}_sorted"]
    k = math.ceil(Fraction((len(scores)+1)*(1000-a),1000))
    return dec(1 if k>len(scores) else scores[k-1])
def draws(offset,h):
    rng=random.Random(offset*100+37*h+1207)
    out=[]
    for _ in range(4):
        rng.random()
        for _ in range(4):
            rng.randint(-30,30)
            rng.randint(60,480)
            rng.random()
            out.append(round(rng.random(),6))
    return sum(u<.2 for u in out[:15])
bcn="bcn1875_b0"
gap=quant(bcn,0,160)+quant(bcn,1,400)-1
assert gap == dec(".047270")
print("Barcelona guaranteed margin",gap,". The displayed >= 0.0473 rounds upwards.")
for cell,offset in [("slc_b0",95100),("slc_b20",95400)]:
    r=max(draws(offset,h) for h in range(1,21))
    minimum=min((quant(cell,0,100+4*i)+quant(cell,1,100+4*(15-i)+16*min(r,15-i))-1,i) for i in range(16))
    assert r==6 and minimum==(dec(".014329"),9)
    print(cell,"draw cap and minimum margin at j",r,minimum)

def signed(ds):
    # Exact enumeration under independent fair signs with no ties. Otherwise use the
    # tie-corrected Gaussian approximation, with no continuity correction.
    nz=sorted((abs(x),int(x>0)) for x in ds if x)
    n=len(nz)
    if not n:
        return None
    if len(set(x for x,_ in nz))==n:
        total=n*(n+1)//2
        w=sum(i*s for i,(_,s) in enumerate(nz,1))
        ways=[1]+[0]*total
        for rank in range(1,n+1):
            for a in range(total,rank-1,-1):
                ways[a]+=ways[a-rank]
        return min(1,2*sum(ways[:min(w,total-w)+1])/2**n)
    ranks={}
    i=0
    while i<n:
        end=i+1
        while end<n and nz[end][0]==nz[i][0]:
            end+=1
        ranks[nz[i][0]]=(i+1+end)/2
        i=end
    z=sum((2*s-1)*ranks[x] for x,s in nz)/math.sqrt(sum(ranks[x]**2 for x,s in nz))
    return float(2*norm.sf(abs(z)))
def holm(ps):
    p={k:(x if x is not None else 1.) for k,x in ps.items()}
    out={}
    running=0.
    for i,k in enumerate(sorted(p,key=p.get)):
        running=max(running,min(1.,p[k]*(len(p)-i)))
        out[k]=None if ps[k] is None else running
    return out
def difference(v,ab):
    x,y=(v[keys[a]] for a in ab)
    assert len(x)==len(y)==20
    return [dec(a)-dec(b) for a,b in zip(x,y)]
def stats(ds,m=1):
    x=[float(z) for z in ds]
    mu=mean(x)
    width=t.ppf(1-.025/m,19)*stdev(x)/math.sqrt(20)
    return mu,mu-width,mu+width
def tally(ds):
    return [sum(z<0 for z in ds),ds.count(0),sum(z>0 for z in ds)]

# Parse the actual printed cells rather than agreeing with the manuscript generator.
def parse_cell(field):
    plain=re.sub(r"\\times\s*10\^\{(-?\d+)\}",r"e\1",field.replace(" ",""))
    nums=re.findall(r"[+-]?\d+(?:\.\d+)?(?:e-?\d+)?",plain)
    if len(nums)==3 and "—" in field: nums.append(None)
    assert len(nums)==4,field
    return nums
def check_display(value,s,is_p):
    if s is None: return value is None
    if value is None: return False
    half_ulp=.5*10**dec(s).as_tuple().exponent
    # Archived tables round SE to 6 places before multiplying by the critical value
    # and round the interval endpoints to 4 places before printing.
    return abs(float(s)-value) <= half_ulp+(1e-13 if is_p else 0.0000525)
printed={}
for line,txt in enumerate(si.splitlines(),1):
    if not (206 <= line <= 220 or 248 <= line <= 256): continue
    st,approach,*fields=[x.strip() for x in txt.strip().strip("|").split("|")]
    cols=["GP","GC","GA","GF","PC"] if line<=220 else ["GP","GA","GF","NP"]
    assert len(cols)==len(fields)
    for ab,field in zip(cols,fields):
        if field=="—": continue
        k=(st,approach,ab)
        assert k not in printed
        printed[k]=(line,parse_cell(field))
assert len(printed)==106 and sum(k[2]=="GF" for k in printed)==24

out=[]
seen=set()
tallies={ab:Counter() for ab in ["GA","GC","GP"]}
n_opp=actions=disagreements=0
for cell,st in strata.items():
    obj=data[cell]
    v=obj["per_history_20_vectors"]
    totals=v["total_shift_mean_vehh"]
    raw=v["class_shift_mean_vehh"]
    cs=obj["active_classes"]
    diff=lambda ab:difference(totals,ab)
    assert not any(diff("GB"))
    if cell in original:
        assert not any(diff("SC"))
        g=obj["new_arm_diagnostics"][keys["G"]]
        n_opp+=g["n_metered_events"]-g["n_preact_hit_among_s1"]
        actions+=g["n_events_later_action_diff_under_true_online"]
        disagreements+=g["n_disagree_true_online_vs_fixed_future_pi_cont"]
    if cell.startswith("bcn"):
        assert all(x+y==z for x,y,z in zip(diff("CA"),diff("GC"),diff("GA")))
        for ab,h in tallies.items(): h.update({i:c for i,c in enumerate(tally(diff(ab)))})
        print(st,"C-A / G-A, %",round(ratio_pair(diff("CA"),diff("GA")),4),
              "G-C",stats(diff("GC")),"Wilcoxon",signed(diff("GC")))
    if cell=="slc_b0":
        a=diff("GP")
        assert tally(a)==[2,18,0] and signed(a)==.5
        print(st,"nonzeros",list(filter(bool,a)),"mean dropping largest saving",float((sum(a)-min(a))/19))
    if cell=="slc_b20": assert not any(diff("GP"))
    if cell in unseen:
        g=obj["arm_diagnostics"][keys["G"]]
        print(st,"pre-hits / alerts",g["n_preact_hit_among_s1"],g["n_singleton_1_alerts"],
              "green changed / cancelled",g["n_cancelled_nonzero_exec_green_delta_vs_P"],g["n_cancelled_preact_probes"])
    if keys["N"] in totals:
        print(st,"noisy minus exact",stats(diff("NG")),signed(diff("NG")),tally(diff("NG")))
        sen=obj["arm_diagnostics"][keys["N"]]
        assert sen["coverage_3worlds"]["world_pi0"]["neg_frac"]=="5/5"
        assert sum(sen["sensor_s1_confusion_counts"].values())==199
    contrasts=["GP","GC","GA","GF","PC","BP","GB"]
    if keys["N"] in raw: contrasts+=["NP","NG","NC","NA"]
    for ab in contrasts:
        ds={c:difference({k:y[c] for k,y in raw.items()},ab) for c in cs}
        ps={c:signed(a) for c,a in ds.items()}
        corrected=holm(ps)
        for c,vals in ds.items():
            k=(st,names[c],ab)
            mu,lo,hi=stats(vals,len(cs))
            p=corrected[c]
            line=""
            if k in printed:
                line,terms=printed[k]
                for i,(value,s) in enumerate(zip([mu,lo,hi,p],terms)):
                    assert check_display(value,s,i==3),(line,k,i,s,value)
                seen.add(k)
            fmt=lambda x:"" if x is None else f"{x:.10g}"
            out.append([st,ab[0] if ab[0]!="N" else "G_noisy",ab[1],names[c],20,len(cs),
                        fmt(mu),fmt(lo),fmt(hi),fmt(ps[c]),fmt(p),*tally(vals),line])
assert len(seen)==106
assert (n_opp,actions,disagreements)==(236,8,0)
assert [[tallies[x][i] for i in range(3)] for x in ["GA","GC","GP"]]==[[0,0,60],[6,35,19],[47,10,3]]
print("S9b and S10b match across 106 estimates, 212 interval endpoints, 100 adjusted P values and 6 undefined tests.")
print("G-F subset: 24 movement estimates and 96 numeric fields matched.")
print("Gated unresolved metered bound, changed later actions, label disagreements",n_opp,actions,disagreements)
print("G vs A/C/P aggregated wins, ties, losses",[[tallies[x][i] for i in range(3)] for x in ["GA","GC","GP"]])
ref=j(v12/"v12_c1b_decisive_causal_bifurcation.json")["strata"][bcn]["arms"][keys["C"]]
alerts=ref["n_alert_s1"]
both=round(ref["n_events"]*ref["frac_abstain_01"])
zeros=ref["n_events"]-alerts-both-round(ref["n_events"]*ref["frac_empty"])
assert (alerts,both,zeros)==(207,90,23)
print("Original Barcelona C sets {1},{0,1},{0}",alerts,both,zeros)
v24=j(ev/"v24_closure_20261219"/"v24_1_bcn_path_ab_summary.json")
proof=j(v25/"v25_zero_sim_and_readonly_audit.json")
tier=proof["bcn_v24_1_persistence_excl_counts_and_v14_recon"]["table_s16g_two_tier_reconciliation"]
vals=(v24["max_marginal_err"],tier["tier1_internal_per_vehicle_vs_cell_max_err_vehh"],tier["tier2_max_abs_diff_vs_unrounded_v14_vehh"])
assert vals==(2.9e-8,0,6.25e-10)
print("S8b requires distinction. v24 within replay, v25 absent-key fallback, between-archive means:",vals)
if opt.csv:
    with opt.csv.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f)
        w.writerow(["stratum","first_policy","minus_policy","movement","paired_histories","family_size",
                    "mean_veh_h_per_shift","bonferroni_95_low","bonferroni_95_high","signed_rank_p","holm_p",
                    "lower_delay","equal_delay","higher_delay","printed_SI_line"])
        w.writerows(out)
    print("Wrote",len(out),"movement contrasts to",opt.csv)

# Links between the two headline decompositions, for single-action replays only.
sub=proof["path_c_per_probe_join"][bcn]["shift_avg_20hist_stats"]
early=sub["pre70_cohort_post"]
late=sub["unresolved_cohort_post"]
assert dec(early["mean"])+dec(late["mean"])==dec("7.002652")
for row in [early,late]:
    width=float(t.ppf(.975,19))*row["sd"]/math.sqrt(row["n_histories"])
    assert max(abs(a-b) for a,b in zip(row["ci95_t"],[row["mean"]-width,row["mean"]+width]))<2e-6
print("Early-hit share of the later-cohort sum (descriptive), mean and CI:",
      early["mean"]/7.002652,early["mean"],early["ci95_t"])
with (paper/"source_data_v26/Source_Data_Fig5.csv").open(encoding="utf-8-sig") as f:
    f5=list(csv.DictReader(f))
for st,expected in [("slc_b0",[169,165,144]),("slc_b20",[168,166,151])]:
    negative={r["series"]:int(r["aux"].split("/")[1]) for r in f5
              if r["panel"]=="5d_3worlds" and r["x"]==st+"__uncond_probing_20"}
    pos=[320-negative[z] for z in ("world_bar0","world_pi0","world_true_online_pi_cont")]
    assert pos==expected
    print("P positive counts in all-off, fixed-holdout and live continuation worlds",st,pos)
v10=j(ev/"v10_closure_20261205"/"v10_master_statistics.json")["v10_r2"]
slc=v10["v10_2b_matched_policy_ppv"]["b0_0pct"]["SA_WH_Dir__devcal"]["tp_d360_vs_base_vehh"]
assert (slc["n"],slc["pct_change_of_mean"],slc["pct_change_pct_boot_95ci"])==(20,-23.91,[-49.42,16.99])
print("Directional soft hold vs fixed timing, 20 seeds, v10 bootstrap",slc["pct_change_of_mean"],slc["pct_change_pct_boot_95ci"])
variants=v10["v10_2a_movement_level_pressure"]["slc_700e_sb_osm"]["dir_b0"]["policies"]
for k,p in [("Varaiya_2013_MP_IncAware_Exact_Dir",49.53),("Gregoire_2015_CA_BP_IncAware_Exact_Dir",-5.30)]:
    assert variants[k]["pos_excess_vehh"]["pct_change_of_mean"]==p
with (paper/"source_data_v26/Source_Data_Fig4.csv").open(encoding="utf-8-sig") as f:
    plotted=[float(r["y"]) for r in csv.DictReader(f) if r["panel"]=="4b" and r["x"].startswith("SLC 0%")]
assert set(plotted).isdisjoint({-23.91,49.53,-5.30}) and 13.95 in plotted
print("SLC 0% changes in Figure 4b relative to fixed timing",plotted)
