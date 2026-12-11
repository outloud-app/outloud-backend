# Fresh autonomous Conversations verification

December 11, 2026. The run used Backend `develop` at `369c4654f657530eaaddac141abb4de5d74786ff`, the frozen public Outloud brief, and Mapped Vision’s existing OpenRouter account with `nvidia/nemotron-3.5-super-vl:free`. The controller began with an empty evidence set and chose every query and community. The unfiltered runner delivered every distinct result that passed identity and freshness checks. It made zero semantic evaluation requests.

## Acquisition funnel

| Measure | Result |
| --- | ---: |
| Wall time | 282.924 seconds |
| Model requests | 7 strategy, 0 evaluation |
| Model tokens | 35,132 input, 2,940 output |
| Raw search rows | 74 |
| Distinct eligible results | 21 |
| Verified original results | 21 Reddit posts |
| Indexed discoveries | 0 |
| Separate original lookups | 0 |
| Duplicate raw rows excluded | 16 |
| Stale rows excluded | 7 |
| Malformed raw rows excluded | 30 X demo records |

The 21 verified originals came directly from native Reddit search. All appear in the private evidence report with their permalinks, publication times, returned original text, and search history. The readable copy is `artifacts/agentic-unfiltered-mapped-live.md`, and the machine-readable copy with the complete controller trace is `artifacts/agentic-unfiltered-mapped-live.json`.

## Executed searches

Apify’s saved inputs confirm the queries below. Reddit used relevance sorting and a month-wide search window. The agent investigated r/indiehackers, r/macapps, and global X. All eligible results were from r/indiehackers.

| # | Platform and scope | Exact provider input | Raw rows | New eligible results | Outcome |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | Reddit · r/indiehackers | `indie developer marketing research tool reddit x competitor monitoring` | 10 | 10 | Completed |
| 2 | Reddit · r/macapps | `macOS marketing workspace indie software developer drafting content` | 0 | 0 | Timed out |
| 3 | X · global, Raven | `indie hacker marketing research reddit x monitoring tool` | 0 | 0 | Empty dataset |
| 4 | X · global, API Dojo | `indie hacker marketing research reddit x monitoring tool since:2026-11-11` | 10 | 0 | Demo rows |
| 5 | Reddit · r/indiehackers | `how do you find where your customers talk about problems reddit x manual searching` | 0 | 0 | Timed out |
| 6 | Reddit · r/indiehackers | `competitor social media monitoring tool indie hacker alternative` | 7 | 5 | Timed out with partial results |
| 7 | Reddit · r/indiehackers | `marketing content drafting workflow mac indie developer` | 10 | 1 | Completed |
| 8 | X · global, API Dojo | `indie hacker marketing research reddit monitoring tool since:2026-11-11` | 10 | 0 | Demo rows |
| 9 | X · global, API Dojo | `indie developer finding customers reddit conversations manual search since:2026-11-11` | 10 | 0 | Demo rows |
| 10 | Reddit · r/indiehackers | `where do you post your app to get first customers indie hacker` | 7 | 3 | Timed out with partial results |
| 11 | Reddit · r/indiehackers | `tracking competitors social media posts indie hacker tool` | 10 | 2 | Completed |
| 12 | Reddit · r/macapps | `macOS app marketing workspace drafting content tool` | 0 | 0 | Timed out |

## Limits and failures

The controller attempted 39 search calls and one state check. The runner refused 28 repeat searches before contacting a provider. Eleven search calls reached Apify, resulting in 12 actor runs because the first X search fell back to API Dojo after Raven returned an empty dataset. The controller reached the 40-tool-call limit after repeatedly proposing the same queries. It used seven of the 30 allowed model requests and never selected Exa.

Five Reddit actor runs timed out. Two returned partial results, which the runner retained. The three API Dojo datasets each contained ten rows with a single `demo` field. A read-only inspection confirmed that all 30 lacked source URLs, timestamps, and original text. The runner counted the demo rows as malformed.

## Costs and remaining allowances

| Provider | Measured usage | Remaining after the run |
| --- | --- | --- |
| OpenRouter | $0.00 for seven free-model requests | 43 requests on the local daily ledger |
| Exa | 0 requests | 41 requests on the local daily ledger |
| Apify | $0.263 in final actor receipts, drawn from the existing allowance | Approximately $2.837 of the $5 account allowance |

Apify’s read-only receipt check totaled $0.263. The runner’s immediate settlement snapshot recorded $0.211001, with $0 outstanding. The account’s usage meter rose by about $0.26309 across the preflight and post-run checks. This report uses the later per-actor receipts for the run cost. The approved $1 run cap governed settled charges plus outstanding reservations. The $1.11 gross reservation total includes previously released amounts reused for later calls. No credits were purchased for this experiment.
