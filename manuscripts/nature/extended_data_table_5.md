# Extended Data Table 5 | Probability forecasts under road-supply trajectory catalogue misspecification

## a, Primary evaluation against fine-grid traffic states

| Issue time (s) | Observation design | State CRPS | Severity CRPS | Recovery CRPS | Equal-weight overall CRPS | Available observations | Effective atoms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,270 | Uniform prior | 0.010306416 | 0.062500000 | 0.147135417 | 0.073313944 | 0 | 8.0000 |
| 1,270 | Boundary counts | 0.010275860 | 0.062758896 | 0.146973204 | 0.073335987 | 15 | 7.9670 |
| 1,270 | Boundary counts + two spatial-mean density zones | 0.010275860 | 0.062758896 | 0.146973204 | 0.073335987 | 24 | 7.9670 |
| 1,470 | Uniform prior | 0.062500007 | 0.062500000 | 0.147135417 | 0.090711808 | 0 | 8.0000 |
| 1,470 | Boundary counts | 0.119416576 | 0.119258399 | 0.145836214 | 0.128170396 | 23 | 4.1926 |
| 1,470 | Boundary counts + two spatial-mean density zones | 0.125165985 | 0.125000000 | 0.145833333 | 0.131999773 | 37 | 4.0000 |
| 2,170 | Uniform prior | 0.048849004 | 0.097656250 | 0.147135417 | 0.097880224 | 0 | 8.0000 |
| 2,170 | Boundary counts | 0.081373889 | 0.069443366 | 0.148146171 | 0.099654475 | 51 | 3.0001 |
| 2,170 | Boundary counts + two spatial-mean density zones | 0.063924177 | 0.062612870 | 0.144377006 | 0.090304684 | 84 | 2.0768 |

CRPS is the continuous ranked probability score; lower values indicate better marginal predictions. State scores average the inventories of the three physical roads divided by their respective jam storage of 37.5 vehicles. Severity is one minus the internal passage-capacity fraction at the issue time. Recovery scores average the supply-loss fractions at 2,250, 2,450 and 2,650 s. The overall score weights the three components equally; all scores are dimensionless. Effective atoms are $1/\sum_j w_j^2$ for normalized predictive weights $w_j$.

The prescribed internal passage retains full capacity before 1,200 s, one-eighth capacity from 1,200 to 2,100 s, three-eighths capacity from 2,100 to 2,550 s and full capacity thereafter. This supply trajectory is absent from the unchanged eight-trajectory predictive catalogue. Observations and primary road-state truth come from a cell transmission model with 6.25-m cells and 0.25-s steps. Boundary observations are temporally retained 15-s passage counts at signals J1 and J2 and the downstream exit. Density observations are spatial means over the same fixed zones as in Extended Data Table 4. Only measurements available by each issue time are included. No sensor noise is added; working likelihood standard deviations remain 1 vehicle for counts and 0.01 vehicles m⁻¹ for spatial-mean density.

## b, Continuous-state evaluation and marginal interval containment

| Issue time (s) | Observation design | Continuous-state CRPS | Continuous-state overall CRPS | Primary state contained / 3 | Continuous state contained / 3 | Severity contained / 1 | Recovery contained / 3 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,270 | Uniform prior | 0.009081197 | 0.072905538 | 1 / 3 | 3 / 3 | 1 / 1 | 3 / 3 |
| 1,270 | Boundary counts | 0.009118814 | 0.072950304 | 1 / 3 | 3 / 3 | 1 / 1 | 3 / 3 |
| 1,270 | Boundary counts + two spatial-mean density zones | 0.009118814 | 0.072950304 | 1 / 3 | 3 / 3 | 1 / 1 | 3 / 3 |
| 1,470 | Uniform prior | 0.062500000 | 0.090711806 | 2 / 3 | 3 / 3 | 1 / 1 | 3 / 3 |
| 1,470 | Boundary counts | 0.119258399 | 0.128117671 | 0 / 3 | 1 / 3 | 0 / 1 | 3 / 3 |
| 1,470 | Boundary counts + two spatial-mean density zones | 0.125000000 | 0.131944444 | 0 / 3 | 1 / 3 | 0 / 1 | 3 / 3 |
| 2,170 | Uniform prior | 0.048293937 | 0.097695201 | 3 / 3 | 3 / 3 | 1 / 1 | 3 / 3 |
| 2,170 | Boundary counts | 0.079712635 | 0.099100724 | 1 / 3 | 1 / 3 | 1 / 1 | 3 / 3 |
| 2,170 | Boundary counts + two spatial-mean density zones | 0.065608440 | 0.090866106 | 1 / 3 | 1 / 3 | 1 / 1 | 2 / 3 |

The secondary evaluation replaces only road-state truth with the continuous cumulative-count reference for the new supply trajectory. Predictive distributions, severity truth and recovery truth remain identical to the primary evaluation; severity and recovery containment therefore applies to both evaluations. Intervals use central weighted-CDF 95% quantiles and may be degenerate. Truth containment uses the unrounded interval endpoints without numerical tolerance. State misses under both references persist regardless of which state is selected as the evaluation target; the observed inputs still come from the CTM.

At 1,270 and 1,470 s, the four restoration profiles conditional on either initial-capacity fraction retain identical available observation prefixes and equal conditional weights of one-quarter. The results describe one prescribed supply-loss history. Times, roads and observation panels are not independent incidents, and marginal containment counts do not estimate population calibration.

Source data: [Extended Data Table 5 Source Data](figures/source_data_extended_data_table_5.json).
