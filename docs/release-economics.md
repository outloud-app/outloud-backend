# Release economics · scenario estimates in GBP

Rebuild from the backend root with `python3 scripts/research/release-economics.py > docs/release-economics.md`.
No approvals, live quotes or new expenditure. The [historical benchmark](agentic-macrofactor-benchmark-2026-12-12.md) missed two floors. A commercially successful run at that cost remains hypothetical.

## Inputs

Each row covers one customer's paid term. Light, expected and full mean 20%, 60% and 100% use in 400-credit equivalents. Expected is a scenario, without observed customer demand. Also stress full utilisation at 250 settled (two qualifying sections), either 150 section alone or 100 alone. Every job bears the full stack cost because section-specific savings are unverified. Fractional jobs are portfolio averages. A 3,000 grant funds seven whole bundles plus 200 credits. Without mixing sections or buying more, founders can run 84 whole bundles over 12 months. Ten founders get 360,000 credits or 900 bundle equivalents against £999.90, at most £1.111 gross per equivalent. Top-ups yield £4 per equivalent.

Illustrative deductions are 20% tax included in price and 3% plus £0.30 per payment. Assume £0.80 per USD including conversion. Replace these with verified market taxes, actual settlement FX, Stripe balance transaction fees and payout timing before approval. Use $0.2044 Actor receipts per attempt with a hypothetical $0.05 minimum, $0.0583 paid inference equivalent and 11 discovery calls at an assumed $0.005 each. Include £0.04 worker cost per attempt and £0.25 monthly storage per account plus £0.05 per modelled project. Assume maximum projects for capped plans and ten for Scale. One active worker serialises jobs. No volume savings or promotional capacity. One unconverted preview per new plan sale, 10 extra empty jobs and 10 retries per 100 delivered jobs. Model preview and retry attempts at the same cost. Fixed business overhead, support, disputes and refunds still need funding.

Gross margin uses revenue after tax less providers, worker and storage. Contribution also subtracts payment fees. Break-even is the **total provider** allowance per attempt after all other modelled costs. Cash assumes pre-funding the entire term's service before a payout, with fees withheld. Unit cost uses minimum qualifying counts, including overhead of attempts yielding zero. Stress replaces Actor cost with $1 per attempt, the historical experiment ceiling. This is neither an approved cap nor a worst-case bound. Empty attempts do not exhaust credits. Without frequency, shared capacity and cost controls, maximum liability is unknown.

| Offer | Usage | Jobs | Attempts | Cash £ | £/qualified | Gross % | Contribution £ | Contribution % | Break-even £/attempt | Stress contribution £ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Founding License | Light | 18 | 22.6 | 11.45 | 0.0141 | 86.3% | 68.58 | 82.3% | 3.2886 | 54.19 |
| Founding License | Expected | 54 | 65.8 | 24.16 | 0.0099 | 71.0% | 55.87 | 67.1% | 1.1032 | 13.99 |
| Founding License | Full | 90 | 109 | 36.86 | 0.0091 | 55.8% | 43.16 | 51.8% | 0.6501 | -26.21 |
| Founding License | Partial | 144 | 173.8 | 55.93 | 0.0129 | 32.9% | 24.10 | 28.9% | 0.3928 | -86.52 |
| Founding License | 150 only | 240 | 289 | 89.81 | 0.0249 | -7.8% | -9.79 | -11.7% | 0.2203 | -193.73 |
| Founding License | 100 only | 360 | 433 | 132.17 | 0.0245 | -58.6% | -52.15 | -62.6% | 0.1337 | -327.74 |
| Launch | Light | 1.5 | 2.8 | 1.12 | 0.0166 | 97.3% | 38.73 | 93.0% | 14.0881 | 36.95 |
| Launch | Expected | 4.5 | 6.4 | 2.18 | 0.0108 | 94.8% | 37.68 | 90.4% | 6.1410 | 33.60 |
| Launch | Full | 7.5 | 10 | 3.24 | 0.0096 | 92.2% | 36.62 | 87.9% | 3.9159 | 30.25 |
| Launch | Partial | 12 | 15.4 | 4.83 | 0.0134 | 88.4% | 35.03 | 84.1% | 2.5287 | 25.23 |
| Launch | 150 only | 20 | 25 | 7.65 | 0.0255 | 81.6% | 32.20 | 77.3% | 1.5423 | 16.29 |
| Launch | 100 only | 30 | 37 | 11.18 | 0.0249 | 73.2% | 28.67 | 68.8% | 1.0292 | 5.12 |
| Growth | Light | 4.5 | 6.4 | 2.28 | 0.0113 | 97.3% | 77.74 | 93.3% | 12.4015 | 73.67 |
| Growth | Expected | 13.5 | 17.2 | 5.46 | 0.0090 | 93.4% | 74.57 | 89.5% | 4.5894 | 63.62 |
| Growth | Full | 22.5 | 28 | 8.64 | 0.0085 | 89.6% | 71.39 | 85.7% | 2.8038 | 53.57 |
| Growth | Partial | 36 | 44.2 | 13.40 | 0.0124 | 83.9% | 66.62 | 80.0% | 1.7615 | 38.49 |
| Growth | 150 only | 60 | 73 | 21.87 | 0.0243 | 73.7% | 58.15 | 69.8% | 1.0508 | 11.69 |
| Growth | 100 only | 90 | 109 | 32.46 | 0.0240 | 61.0% | 47.56 | 57.1% | 0.6905 | -21.81 |
| Scale | Light | 6 | 8.2 | 3.16 | 0.0117 | 98.1% | 157.20 | 94.3% | 19.4245 | 151.98 |
| Scale | Expected | 18 | 22.6 | 7.40 | 0.0091 | 95.6% | 152.96 | 91.8% | 7.0223 | 138.58 |
| Scale | Full | 30 | 37 | 11.63 | 0.0086 | 93.0% | 148.72 | 89.2% | 4.2737 | 125.17 |
| Scale | Partial | 48 | 58.6 | 17.99 | 0.0125 | 89.2% | 142.37 | 85.4% | 2.6837 | 105.07 |
| Scale | 150 only | 80 | 97 | 29.28 | 0.0244 | 82.4% | 131.08 | 78.6% | 1.6054 | 69.34 |
| Scale | 100 only | 120 | 145 | 43.40 | 0.0241 | 74.0% | 116.96 | 70.2% | 1.0607 | 24.67 |
| £10 pack | Light | 0.5 | 0.6 | 0.18 | 0.0078 | 97.9% | 7.56 | 90.7% | 12.8489 | 7.17 |
| £10 pack | Expected | 1.5 | 1.8 | 0.53 | 0.0078 | 93.6% | 7.20 | 86.4% | 4.2563 | 6.06 |
| £10 pack | Full | 2.5 | 3 | 0.88 | 0.0078 | 89.4% | 6.85 | 82.2% | 2.5378 | 4.94 |
| £10 pack | Partial | 4 | 4.8 | 1.41 | 0.0118 | 83.1% | 6.32 | 75.9% | 1.5711 | 3.27 |
| £10 pack | 150 only | 6.66667 | 8 | 2.35 | 0.0235 | 71.8% | 5.38 | 64.6% | 0.9267 | 0.29 |
| £10 pack | 100 only | 10 | 12 | 3.53 | 0.0235 | 57.6% | 4.20 | 50.4% | 0.6044 | -3.43 |
| £20 pack | Light | 1 | 1.2 | 0.35 | 0.0078 | 97.9% | 15.41 | 92.5% | 13.0989 | 14.65 |
| £20 pack | Expected | 3 | 3.6 | 1.06 | 0.0078 | 93.6% | 14.71 | 88.2% | 4.3396 | 12.42 |
| £20 pack | Full | 5 | 6 | 1.76 | 0.0078 | 89.4% | 14.00 | 84.0% | 2.5878 | 10.18 |
| £20 pack | Partial | 8 | 9.6 | 2.82 | 0.0118 | 83.1% | 12.94 | 77.7% | 1.6024 | 6.83 |
| £20 pack | 150 only | 13.3333 | 16 | 4.71 | 0.0235 | 71.8% | 11.06 | 66.4% | 0.9454 | 0.88 |
| £20 pack | 100 only | 20 | 24 | 7.06 | 0.0235 | 57.6% | 8.71 | 52.2% | 0.6169 | -6.57 |
| £50 pack | Light | 2.5 | 3 | 0.88 | 0.0078 | 97.9% | 38.98 | 93.6% | 13.2489 | 37.07 |
| £50 pack | Expected | 7.5 | 9 | 2.65 | 0.0078 | 93.6% | 37.22 | 89.3% | 4.3896 | 31.49 |
| £50 pack | Full | 12.5 | 15 | 4.41 | 0.0078 | 89.4% | 35.45 | 85.1% | 2.6178 | 25.91 |
| £50 pack | Partial | 20 | 24 | 7.06 | 0.0118 | 83.1% | 32.81 | 78.7% | 1.6211 | 17.53 |
| £50 pack | 150 only | 33.3333 | 40 | 11.77 | 0.0235 | 71.8% | 28.10 | 67.4% | 0.9567 | 2.64 |
| £50 pack | 100 only | 50 | 60 | 17.65 | 0.0235 | 57.6% | 22.22 | 53.3% | 0.6244 | -15.97 |
| £100 pack | Light | 5 | 6 | 1.76 | 0.0078 | 97.9% | 78.27 | 93.9% | 13.2989 | 74.45 |
| £100 pack | Expected | 15 | 18 | 5.29 | 0.0078 | 93.6% | 74.74 | 89.7% | 4.4063 | 63.28 |
| £100 pack | Full | 25 | 30 | 8.82 | 0.0078 | 89.4% | 71.21 | 85.5% | 2.6278 | 52.11 |
| £100 pack | Partial | 40 | 48 | 14.12 | 0.0118 | 83.1% | 65.91 | 79.1% | 1.6274 | 35.36 |
| £100 pack | 150 only | 66.6667 | 80 | 23.53 | 0.0235 | 71.8% | 56.50 | 67.8% | 0.9604 | 5.58 |
| £100 pack | 100 only | 100 | 120 | 35.30 | 0.0235 | 57.6% | 44.73 | 53.7% | 0.6269 | -31.64 |

Full across ten needs £368.63 in service cash and yields £431.62 contribution, or £-262.14 under stress.

100 only across ten needs £1321.71 in service cash and yields £-521.46 contribution, or £-3277.42 under stress.

At the assumed stack cost each extra empty attempt costs £0.29416 with zero debit. An all-empty workload gives no finite cost per useful result. Packs are incremental, with existing storage and no new preview. Purchased balances can be used later, so retain reserves against unused packs. Scale storage can grow beyond this scenario. Hold sales until measured section costs fit the threshold, or fund the deficit explicitly. Options include cheaper verified collection, bounded retries and a founder-approved future price revision. Preserve existing allowances.
