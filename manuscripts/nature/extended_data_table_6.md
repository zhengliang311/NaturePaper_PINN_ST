# Extended Data Table 6 | Observational equivalence with different current road-supply and signal receiving states

## a, Available measurements at 1,470 s

| Traffic model | Observation scheme | Available records | Values equal between continued closure and restoration |
| --- | --- | ---: | --- |
| Continuous cumulative-flow model | Boundary counts | 23 | Exact rational equality |
| Continuous cumulative-flow model | Boundary counts + two density zones | 37 | Exact rational equality |
| Cell transmission model, 6.25 m/0.25 s | Boundary counts | 23 | Equal recorded values |
| Cell transmission model, 6.25 m/0.25 s | Boundary counts + two density zones | 37 | Equal recorded values |

Both histories have a closed internal passage from 1,200 to 1,424 s. One restores full capacity at 1,424 s; the other remains closed through the prediction time. Geometry, initial traffic, demand, signal plans, initial incident report, observation locations and availability delays are identical. Equality is evaluated separately within each traffic model; it is not an equality between continuous and numerical observations.

## b, Traffic states and J2 passage during the current green window

| Traffic model and supply history | Capacity-loss fraction at 1,470 s | J2 passage, 1,458–1,470 s (veh) | Unserved sending opportunities (veh) | Road A inventory (veh) | Road B inventory (veh) | Road C inventory (veh) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Continuous, continued closure | 1 | 0 | 75/13 | 825/208 | 3675/104 | 75/4 |
| Continuous, restored capacity | 0 | 75/13 | 0 | 825/208 | 3075/104 | 175/26 |
| CTM, continued closure | 1 | $2.23\times10^{-13}$ | 5.769231 | 3.966347 | 35.474377 | 18.750000 |
| CTM, restored capacity | 0 | 5.769231 | 0 | 3.966347 | 29.705146 | 6.774045 |

Inventories are evaluated at 1,470 s; each physical road has jam storage of 37.5 vehicles. Supply loss is one minus the internal passage-capacity fraction. The continuous release wave has a density jump of $3/26\,\mathrm{veh\,m^{-1}}$, upstream speed $25/6\,\mathrm{m\,s^{-1}}$ and J2 contact at 1,454 s. Continued closure leaves J2 fully receiving-blocked throughout the indicated green window, whereas restoration permits capacity discharge. Sending opportunities integrate the difference between permitted upstream sending and actual passage; they are not counts of distinct vehicles. The numerical quantities preserve roundoff-scale closure passage and do not assign a sharp release-front contact time. The two histories describe a deterministic equivalent pair, not independent sampled incidents.

## c, Target separation and unavoidable absolute error

| Dimensionless target | Continuous pair separation | Continuous error lower bound | CTM pair separation | CTM error lower bound |
| --- | ---: | ---: | ---: | ---: |
| Current capacity loss | 1 | 1/2 | 1 | 0.5 |
| Road A inventory fraction | 0 | 0 | 0 | 0 |
| Road B inventory fraction | 2/13 | 1/13 | 0.1538462 | 0.0769231 |
| Road C inventory fraction | 25/78 | 25/156 | 0.3193588 | 0.1596794 |

Inventory fractions use 37.5 vehicles of jam storage per physical road. The lower bound is half the target separation: an estimate using the common observations incurs at least this absolute error in one of the two histories. For current capacity loss, zero and one attain its physical bounds, so the minimum and maximum over the full observation-equivalence class are determined and its minimax absolute error is exactly 0.5. Inventory extrema over the full class are not determined by the pair, and zero separation for road A does not establish identifiability. Numerical values refer to the recorded fine-grid inventories, separately from the continuous model. The bounds apply to both observation schemes in panel a.

Source data: [Measurements and traffic states](figures/source_data_extended_data_table_6.json); [Target separations and error bounds](figures/source_data_extended_data_table_6_target_bounds.json).
