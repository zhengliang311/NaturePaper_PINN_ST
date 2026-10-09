# Extended Data Table 9 | Finite candidate ranges for learned supply prediction

| Synthetic tuning event | Observations | Within original 95% interval | Within $W$, outside interval | Within $L$, outside $W$ | Within $A$, outside $L$ | Outside $A$ |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Event 1 | Counts | 5 | 2 | 0 | 0 | 0 |
| Event 1 | Counts and density | 0 | 0 | 2 | 5 | 0 |
| Event 2 | Counts | 6 | 1 | 0 | 0 | 0 |
| Event 2 | Counts and density | 1 | 5 | 0 | 1 | 0 |
| Event 3 | Counts | 0 | 0 | 0 | 0 | 7 |
| Event 3 | Counts and density | 7 | 0 | 0 | 0 | 0 |
| Event 4 | Counts | 5 | 2 | 0 | 0 | 0 |
| Event 4 | Counts and density | 3 | 4 | 0 | 0 | 0 |
| All eight predictions | Both schemes | 27 | 14 | 2 | 6 | 7 |

All predictions are at 2,170 s. Each row partitions seven scalar targets: three normalized road inventories, current local capacity loss and capacity loss at 2,250, 2,450 and 2,650 s. Each prediction uses its original 32 proposed supply histories. $A$ denotes all candidates with completed traffic solutions; $L$ denotes candidates with finite log prior density, proposal density and observation likelihood; $W$ denotes candidates with strictly positive normalized numerical weights. Membership in a candidate range means membership in its closed minimum-to-maximum interval, not membership in the candidate set itself. All endpoints are inclusive. The original central 95% marginal interval is unchanged.

The five categories are mutually exclusive. For Event 1 with density observations, 24 proposals had zero likelihood and seven additional finite-log proposals had zero numerical weight after normalization; one proposal retained positive weight. Its two targets within the range of $L$ but outside that of $W$ are future losses at 2,450 and 2,650 s. Proposal counts and scalar-target counts describe different quantities. The total comprises 56 dependent marginal comparisons within four synthetic tuning events.

Source data: [Original marginal truths, intervals and finite candidate ranges](figures/source_data_extended_data_table_9.json).
