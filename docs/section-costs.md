# Section costs and break-even scenarios

[Historical evidence](agentic-macrofactor-benchmark-2026-12-12.md) recorded $0.1370 and $0.0674 of Actor receipts on Conversations and For You. Competitors failed and its zero receipt is unsuitable as a forecast. Allow $0.15 for competitor retrieval. These estimates allocate the historical paid-equivalent inference assumption of $0.0583 by approximate token share, including ranking. Divide eleven assumed $0.005 discovery calls across the lanes. Allow £0.80 per dollar and £0.04 per invocation for processing overhead. Shared prompts and re-fetches may raise standalone costs. No new receipts were obtained.

| Operation | Actor USD | Discovery USD | Model USD | Cost GBP |
|---|---:|---:|---:|---:|
| Conversations | 0.1370 | 0.0150 | 0.0090 | 0.16880 |
| Competitors | 0.1500 | 0.0250 | 0.0410 | 0.21280 |
| For You | 0.0674 | 0.0150 | 0.0083 | 0.11256 |
| Full | 0.3544 | 0.0550 | 0.0583 | 0.41416 |

Scheduled and manual operations use the same lane costs. A preview, failed or partial full run, or a full retry can each cost £0.41416. Failure earns no credits from customers. A partial run earns only the completed lanes. A second full attempt doubles the cost. An attachment to existing results uses no new provider calls.

## Full utilisation

One cohort of ten paying customers per row. Founding covers twelve months, others one month. Assumptions match [the stress model](release-economics.md) with 20% inclusive tax, 3% + £0.30 processing, storage by plan, one full preview per sale and 20% extra attempts. Also allocate £12 per month per cohort for one shared server and backup reserve. Fixed costs would be shared across simultaneous cohorts. Count every credit as usable, including fractional equivalents. For partial runs assume only For You qualifies on every full attempt. This is an adverse scenario, not a measured probability. Contribution excludes support and disputes.

| Plan | Pattern | Gross £ | Operating costs incl. fees excl. tax £ | Contribution £ | Min. gross per customer £ |
|---|---|---:|---:|---:|---:|
| Founding License | Conversations | 999.90 | 715.28 | 117.97 | 85.31 |
| Founding License | Competitors | 999.90 | 842.00 | -8.75 | 101.08 |
| Founding License | For You | 999.90 | 715.40 | 117.85 | 85.32 |
| Founding License | Full | 999.90 | 676.43 | 156.82 | 80.47 |
| Founding License | Partial | 999.90 | 2018.31 | -1185.06 | 247.51 |
| Launch | Conversations | 499.90 | 77.65 | 338.93 | 7.80 |
| Launch | Competitors | 499.90 | 88.21 | 328.37 | 9.12 |
| Launch | For You | 499.90 | 77.66 | 338.92 | 7.81 |
| Launch | Full | 499.90 | 74.41 | 342.17 | 7.40 |
| Launch | Partial | 499.90 | 186.24 | 230.35 | 21.32 |
| Growth | Conversations | 999.90 | 174.67 | 658.58 | 18.01 |
| Growth | Competitors | 999.90 | 206.35 | 626.90 | 21.96 |
| Growth | For You | 999.90 | 174.70 | 658.55 | 18.02 |
| Growth | Full | 999.90 | 164.96 | 668.29 | 16.81 |
| Growth | Partial | 999.90 | 500.43 | 332.82 | 58.57 |
| Scale | Conversations | 1999.90 | 248.69 | 1417.90 | 23.49 |
| Scale | Competitors | 1999.90 | 290.93 | 1375.66 | 28.75 |
| Scale | For You | 1999.90 | 248.73 | 1417.86 | 23.50 |
| Scale | Full | 1999.90 | 235.74 | 1430.85 | 21.88 |
| Scale | Partial | 1999.90 | 683.03 | 983.55 | 77.56 |

Break-even prices round up to a penny and hold usage constant. No entitlement or price changes are applied. No finite price covers unlimited failed operations. Before activation require bounded retries, a global spend limit, and a measured ceiling on provider cost per settled credit including failures. Treat the estimates as screening scenarios only.

## Proposed validation requiring separate approval

Use three representative products (nutrition tracker, newsletter service and video editor). For each, run one complete job and each lane separately, with fresh evidence, a 300-second deadline and zero automatic retries. Maximum proposed incremental cost $15 across twelve attempts, $1 Actors, $0.15 inference and $0.10 discovery per attempt. Require enforceable provider caps and a reserved global budget before enabling any run. Reconcile uncertain receipts before another transport or run. Record elapsed time, raw candidates, distinct original sources, author evidence, qualified counts and every receipt. Require at least 15 in every requested lane without truncating larger results. Check scheduling and failure paths by replay. No budget is authorised by this proposal.
