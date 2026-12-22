#!/usr/bin/env python3
"""Read-only B3 checks for NaturePaper_PINN_ST, commit 422bc30da33feab80d97c8bc90e18ea52b070b91.

Usage: python V261_B3_Checks.py /path/to/NaturePaper_PINN_ST
Python 3.10+, numpy and scipy. No network, simulator, checkpoint loads or repository module imports.
Inputs: archived summary JSON and the six-decimal history means in Source Data Fig. 6.
This checks the finite schedule, paired outcomes, and selected field counts. It cannot
independently regenerate traffic, certify dispatch chronology or check every replay.
"""
import argparse, csv, hashlib, json, math, random
from collections import defaultdict
from fractions import Fraction
from itertools import product
from pathlib import Path
from statistics import mean, stdev
import numpy as np
from scipy.stats import t, binomtest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('root', type=Path, nargs='?', default=Path('.'))
root = parser.parse_args().root.resolve()
ev = root / 'artifacts/remote_evidence'
v25 = ev / 'v25_closure_20261219'
v12 = ev / 'v12_closure_20261207'
v8 = ev / 'v8_audit_20261205'
def read(p):
    return json.loads(p.read_text(encoding='utf8'))

frozen = read(v25 / 'manifests/pre_dispatch_protocol_freeze.json')
for name, expected in frozen['files_sha256_lf'].items():
    data = (root / name).read_bytes().replace(b'\r\n', b'\n')
    assert hashlib.sha256(data).hexdigest() == expected, name
print('v25 local protocol and worker file hashes match the three freeze entries.')
pools = read(v12 / 'v12_c1a_connected_endpoint_bundles.json')['strata']
live = read(v12 / 'v12_c1b_decisive_causal_bifurcation.json')['strata']
orig = read(v25 / 'v25_1_armB_and_true_cont_summary.json')['strata']
oos = read(v25 / 'v25_2_oos_transfer_and_sensor_summary.json')['strata']
audit = read(v25 / 'v25_zero_sim_and_readonly_audit.json')
bcn = 'bcn1875_b0'

# Independently transcribed RNG order from v12 ...bifurcation_worker.py:702-726
# and v25_2 ...sensor_worker.py:110-145. The lane draw consumes one uniform.
def shifts(offset, history, new=False):
    rng = random.Random(offset*100+history*37+(1219 if new else 1207))
    for s in range(1,5):
        lf = round(rng.uniform(.85,1.15) if s <= 2 else rng.uniform(1.,1.30),4)
        events = []
        for slot in range(4):
            onset = 600 + slot*900 + rng.randint(-30,30)
            duration = rng.randint(60,480)
            rng.random()
            events.append((onset,duration,round(rng.random(),6)))
        yield offset+history*10+s, lf, events

def q(cell, label, alpha_milli):
    scores = pools[cell]['cal_s%d_sorted' % label]
    k = math.ceil(Fraction((len(scores)+1)*(1000-alpha_milli),1000))
    return 1.0 if k > len(scores) else scores[k-1]

print('\nAlert condition: p > Q0 and p >= 1-Q1. A positive gap makes Q1 redundant.')
print('BCN separate lower bounds on Q0, Q1:', q(bcn,0,160),q(bcn,1,400))
assert abs(q(bcn,0,160)+q(bcn,1,400)-1-.047270) < 1e-9
for cell, offset in [('slc_b0',95100), ('slc_b20',95400), (bcn,95700)]:
    us = [[u for _,_,events in shifts(offset,h) for _,_,u in events][:15] for h in range(1,21)]
    max_draws = max(sum(u < .20 for u in row) for row in us)
    # Charge all 15 previous feedback opportunities, even if some are censored or late.
    # A correct negative only receives w=1. A class-1 update has w<=5 on a draw and w<=1 otherwise.
    # Assign j of the 15 slots to class 0 and use all remaining slots for class 1.
    r = 15 if cell==bcn else max_draws
    margin, j = min((q(cell,0,100+4*j)+q(cell,1,100+4*(15-j)+16*min(r,15-j))-1,j) for j in range(16))
    print(cell, 'max first-15 probe draws',max_draws, 'draw bound used',r,
          'minimum joint gap',round(margin,6),'at j',j)
    assert margin > 0
    if cell.startswith('slc'):
        assert max_draws == 6 and abs(margin-.014329)<1e-9
for arm1,arm2 in [('PriorCal_Prob','Mondrian_Aug_Censored'),('Always_Meter','ExAnte_NetBenefit')]:
    vectors = [live[bcn]['arms'][arm]['traj_n20_all']['unit_diffs'] for arm in (arm1,arm2)]
    print('BCN original archived delay differences vs fixed timing:',arm1,arm2,'equal?',vectors[0]==vectors[1])
    assert vectors[0]==vectors[1]

# The first arterial stream uses a dedicated demand RNG before any other streams.
# v8_r3_faithful_sumo_worker.py:899-937 and v12 ...bifurcation_worker.py:321-334
def diversion():
    n = eligible = diverted = 0
    ratios=[]
    for h in range(21,41):
        for seed,lf,events in shifts(97600,h,True):
            dr = random.Random(seed*7919+17)
            by = random.Random(seed*7919+12345)
            rate = round(1874.9*lf,2)/3600
            dep=dr.expovariate(rate)
            times=[]
            while dep<5340:
                times.append(round(dep,2))
                dep+=dr.expovariate(rate)
            e=sum(any(on+30<=dep<=on+dur+120 for on,dur,_ in events) for dep in times)
            d=sum(by.random()<.20 for _ in range(e))
            n+=len(times)
            eligible+=e
            diverted+=d
            ratios.append(d/len(times))
    print('BCN diversion, diverted/eligible/all',diverted,eligible,n,'percent eligible, pooled and shift-mean',
          [round(100*x,5) for x in [diverted/eligible,diverted/n,mean(ratios)]])
diversion()

deltas = {}
crit = t.ppf(.975,19)
def interval(xs):
    m, s = mean(xs), stdev(xs)/math.sqrt(len(xs))
    a = t.ppf(.975,len(xs)-1)*s
    return m,m-a,m+a
def signed(xs):
    # Exact two-sided Wilcoxon for untied nonzero absolute values. Work in CSV micro-units.
    vals=sorted((abs(x),x>0) for x in xs if x)
    if not vals: return None
    if len(set(v for v,_ in vals))!=len(vals): return 'ties'
    total = len(vals)*(len(vals)+1)//2
    w=sum(i for i,(_,pos) in enumerate(vals,1) if pos)
    dist=[1]+[0]*total
    for rank in range(1,len(vals)+1):
        for v in range(total,rank-1,-1):
            dist[v]+=dist[v-rank]
    return min(1.,2*sum(dist[:min(w,total-w)+1])/2**len(vals))
def ratio(n,d):
    # Invert a paired t test for a ratio of means. Only return a bounded set if the denominator clears zero.
    vn,vd=stdev(n)**2,stdev(d)**2
    cov=(vn+vd-stdev([x-y for x,y in zip(n,d)])**2)/2
    a,b=mean(n),mean(d)
    z=crit**2/len(n)
    aa,bb,cc=b*b-z*vd,-2*(a*b-z*cov),a*a-z*vn
    if aa<=0: return 'unbounded or undefined'
    disc=math.sqrt(max(0,bb*bb-4*aa*cc))
    return tuple(round(float(100*x),3) for x in (a/b,(-bb-disc)/(2*aa),(-bb+disc)/(2*aa)))
names=dict(A='always_meter',F='fixed_timing',C='censored_updating',B='cancel_only_probing',
           G='preact_gated_probing',P='uncond_probing_20',S='preact_sensing_only',N='noisy_sensor_gated')
rows=defaultdict(lambda:defaultdict(dict))
prefix='6a_hist20_all_arms_'
with (root/'paper/source_data_v26/Source_Data_Fig6.csv').open(encoding='utf-8-sig') as inp:
    for row in csv.DictReader(inp):
        if row['panel'].startswith(prefix):
            dst=rows[row['panel'][len(prefix):]][row['series']]
            assert row['x'] not in dst
            dst[row['x']]=round(float(row['y'])*1_000_000)
assert set(rows)==set(orig)|set(oos)
for cell,v in rows.items():
    print('\n',cell,'paired veh-h per shift. Counts are lower/tied/higher, N is noisy gating.')
    assert all(set(arm)=={f'h{i:02}' for i in (range(21,41) if cell.endswith('oos') else range(1,21))} for arm in v.values())
    def dif(ab):
        a,b = [v[names[z]] for z in ab]
        return [a[k]-b[k] for k in sorted(a)]
    for ab in ['PC','BP','GB','GP','GC','GA','GF','SC','NG','NP','NC','NA']:
        if not all(names[x] in v for x in ab): continue
        xs=dif(ab)
        if ab in ['GB','SC']: assert not any(xs)
        if ab=='GA' and cell.startswith('bcn'): assert min(xs)>0
        ds=[x/1e6 for x in xs]
        deltas[cell,ab]=ds
        counts=[sum(x<0 for x in xs),xs.count(0),sum(x>0 for x in xs)]
        print(ab,tuple(round(float(x),4) for x in interval(ds)),counts,'P_W',signed(xs))
    assert all(x+y==z for x,y,z in zip(dif('BP'),dif('GB'),dif('GP')))
    if cell.startswith('bcn'):
        for base in ['C','A']:
            print(f'100*(P-G)/(P-{base}) and Fieller 95% interval',ratio(dif('PG'),dif('P'+base)))
    if cell=='slc_b0':
        print('Nonzero history IDs and amounts',[(i,x/1e6) for i,x in enumerate(dif('GP'),1) if x])
        ds = deltas[cell,'GP']
        print('Mean omitting the most negative history', (sum(ds)-min(ds))/(len(ds)-1))
    arms=(orig.get(cell) or oos.get(cell))
    ss=arms.get('new_arm_diagnostics',arms.get('arm_diagnostics'))
    for key,arm in ss.items():
        cov=arm.get('coverage_4worlds',arm.get('coverage_3worlds'))['world_true_online_pi_cont']
        print(key,'pos,neg coverage',cov['pos_frac'],cov['neg_frac'],'realized/cancelled',
              arm['n_realized_probes'],arm['n_cancelled_preact_probes'])
        if 'sensor_s1_confusion_counts' in arm: print('Sensor',arm['sensor_s1_confusion_counts'])
        if key=='Cond_PreAct_Gated_IPW20':
            count=arm['n_cancelled_preact_probes']
            sat=arm['n_cancelled_lagged_obs_up_rho_ge_065']
            green=arm['n_cancelled_nonzero_exec_green_delta_vs_P']
            print('lag-saturated, green changed, min overlap',sat,green,max(0,green+sat-count))
            if cell in orig: print('Unresolved metered upper bound, later action changes, label changes',
                arm['n_metered_events']-arm['n_preact_hit_among_s1'],arm['n_events_later_action_diff_under_true_online'],
                arm['n_disagree_true_online_vs_fixed_future_pi_cont'])

# Historical moments allow a paired comparison without assuming independence between subsets.
stats=audit['path_c_per_probe_join'][bcn]['shift_avg_20hist_stats']
x,y,z=[stats[k] for k in ['pre70_full','unresolved_full','all_single_probe_full']]
delta=x['mean']-y['mean']
sd=math.sqrt(2*(x['sd']**2+y['sd']**2)-z['sd']**2)
half=crit*sd/math.sqrt(20)
print('\nPre-70 minus unresolved, paired from rounded SDs',delta,delta-half,delta+half,
      'P_t',2*t.sf(abs(delta)*math.sqrt(20)/sd,19))
print('Later minus earlier, archived mean CI',stats['post_cohort_later_minus_earlier']['ci95_t'])

# Independent Welch sensitivities only. Differing scenarios do not isolate causal moderators.
for a,b in [('slc_b0',bcn),('bcn1875_b20_oos','bcn1875_b0_oos')]:
    x,y=deltas[a,'GP'],deltas[b,'GP']
    va,vb=stdev(x)**2/20,stdev(y)**2/20
    df=(va+vb)**2/(va**2+vb**2)*19
    m=mean(x)-mean(y)
    half=t.ppf(.975,df)*math.sqrt(va+vb)
    print('Exploratory independent-history difference of G-P:',a,'minus',b,m,m-half,m+half)

print('\nField sensitivities; no raw trajectory processing or re-estimation.')
ng=read(v8/'v8_r1b_ngsim_session_lane0_loop_summary.json')
for city in ['peachtree','lankershim']:
    cycles=ng[city]['all_cycles_compact']
    for d in [0,25]:
        # Proximity on archived field maxima only. Field time / seed / lane rules still differ.
        at_risk=[r for r in cycles if r['q_pre_max_m']<r['L_official_m']-d]
        n=sum(r['q_post_max_m']>=r['L_official_m']-d for r in at_risk)
        print(city,'offset metres',d,'new contacts / at risk / total',n,len(at_risk),len(cycles))
ud=read(v8/'v8_r1a_udot_relational_cluster_summary.json')
print('Nominal UDOT',ud['signal_7181_cycles_relationally_joined']['by_regime']['subcritical_psi_lt_1'])
ltm=read(v25/'v25_udot_ltm_self_contained_audit.json')
print('UDOT sensitivity',ltm['r_vs_psi_boundary_check']['sens_NB2_SB2'])
for version,r in ltm['may2018_before_vs_after_ltm_fix']['strict_CONF'].items():
    if 'models_matched_ctm_inflow' not in r: continue
    for model,z in r['models_matched_ctm_inflow'].items():
        print(version,model,'day-mean stop, link proxy RMSE',z['rmse_stopzone_daymean'],z['rmse_link_daymean'])
ca=read(v8/'v8_r2_ca_stopping_sharp_summary.json')
for k in ('subcritical','shadow_wedge','supercritical'):
    w=[d['matched_real_only']['wedges'][k] for d in ca['h1_by_month'].values()]
    print('CA broad shadows in',k,sum(row['n_sh_b'] for row in w),'/',sum(row['n'] for row in w))
lead=ca['h2_prospective']['lead_10m']
print('California issue selection',lead['cohort_audit_2024_11'])
rr=lead['conformal_and_delayed_aci']['Info-2_realtime_detector_only']['2024-11']
def tp(row):
    n=row['singleton_pos_count']
    possible=[j for j in range(n+1) if abs(j/n-row['singleton_pos_ppv'])<=.0000500001]
    assert len(possible)==1
    return possible[0]
print('CA observed singleton true positives, static / immediate oracle / delayed',
      tp(rr['static_split_conformal']['mondrian_class_conditional']),
      tp(rr['online_aci_immediate_oracle_mondrian']),tp(rr['online_aci_delayed_mondrian']))
for point in rr['operational_reliability_abstention_frontier']:
    print('alpha',point['alpha'],'static/delayed singleton TP',tp(point['static_mondrian']),tp(point['delayed_aci_mondrian']))
# Enumerate counts in four exchangeable missingness cells, holding the original issued sets fixed.
m=audit['california_29_missing_joint_and_marginal_bounds']
s,d=[m['variants'][q] for q in ('static_mondrian','delayed_mondrian')]
hs,hd=s['h_missing_in_single1'],d['h_missing_in_single1']
for r in range(min(hs,hd)+1):
    dims=[hs-r,hd-r,r,m['n_missing']-hs-hd+r]
    feasible=[Fraction(s['tp_observable']-d['tp_observable']+i-j,m['n_observable_positives']+i+j+k+l)
              for i,j,k,l in product(*(range(x+1) for x in dims))]
    lo,hi=min(feasible),max(feasible)
    assert lo==Fraction(38+r,1272+r) and hi==Fraction(46-r,1253-r)
    print('Fixed-set recall difference (pp) for overlap',r,float(100*lo),float(100*hi))
paris=read(v8/'v8_r1c_paris_mcnemar_summary.json')['strictly_causal_past_only_baseline']
z=paris['paired_1to1_mcnemar_day_clustered']['sh_n_dm']
tab=z['paired_2x2_table']
a,b=tab['n10_real_only'],tab['n01_placebo_only']
print('Paris narrow, discordants, paired P and day-cluster CI',a,b,binomtest(a,a+b).pvalue,z['clustered_paired_diff_ci95'])
aus=read(v8/'v8_r1d_austin_excluded_summary.json')['paired_1to1_by_provenance']
print('Austin',aus)

# One simultaneous rule across the entire approach family within each arm and stratum.
# This differs from the historical max-|t| summaries of C and P in the v25 SI.
print('\nPaired Bonferroni 95% approach intervals vs fixed timing (family = approach classes within arm and cell).')
for cell,z in {**orig,**oos}.items():
    raw=z['per_history_20_vectors']['class_shift_mean_vehh']
    base=raw['Baseline_Fixed']
    c=t.ppf(1-.025/len(base),19)
    for arm in ['Always_Meter','Mondrian_Aug_Censored','Mondrian_Aug_IPW20','Cond_PreAct_Gated_IPW20']:
        out={}
        for k,ref in base.items():
            vals=[a-b for a,b in zip(raw[arm][k],ref)]
            m=mean(vals)
            width=c*stdev(vals)/math.sqrt(20)
            out[k]=(m,m-width,m+width)
            if arm=='Cond_PreAct_Gated_IPW20':
                refci=z['paired_contrasts_20hist']['Cond_Gated_minus_Baseline_Fixed']['classes'][k]['sim_ci95_bonf_full']
                assert max(abs(x-y) for x,y in zip(out[k][1:],refci))<.0001
        print(cell,arm, 'upper below 0',sum(r[2]<0 for r in out.values()),'of',len(base))
        if arm=='Cond_PreAct_Gated_IPW20':
            for k,ss in out.items(): print(' ',k,tuple(round(float(x),4) for x in ss))

# Reconstruct the older max-|t| bootstrap using the original fixed full-sample standard errors
# (v11_b1 simultaneous_class_stats, v13_b existing-c1 seed 20261301) and apply the same rule to G.
for cell,z in {**orig,**oos}.items():
    raw=z['per_history_20_vectors']['class_shift_mean_vehh']
    base=raw['Baseline_Fixed']
    idx=np.random.default_rng(20261301).integers(0,20,(10000,20))
    for arm in ['Always_Meter','Mondrian_Aug_Censored','Mondrian_Aug_IPW20','Cond_PreAct_Gated_IPW20']:
        vals=np.stack([np.array(raw[arm][k])-ref for k,ref in base.items()],axis=1)
        mu=vals.mean(axis=0)
        se=vals.std(axis=0,ddof=1)/math.sqrt(20)
        boot=vals[idx].mean(axis=1)
        zscore=np.abs(boot-mu)/np.where(se>1e-12,se,1)
        critical=np.quantile(zscore.max(axis=1),.95)
        print('max-|t|',cell,arm,'critical',round(float(critical),4),'upper below zero',
              sum(mu+critical*se<0),'of',len(base))
        if 'oos' in cell and arm=='Cond_PreAct_Gated_IPW20':
            print('Above zero:',[k for k,b in zip(base,mu-critical*se) if b>0])
