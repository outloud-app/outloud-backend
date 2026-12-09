# Research volume verification · 2026-12-09

Blocked · ten briefs were invoked. One brief collected fresh native posts, one was reviewed from the corpus after Apify stopped accepting runs, and eight stopped before evaluation.

The verifier used the same ten briefs and an isolated copy of the corpus. The Bible app was the only brief to receive fresh native posts. The notes app produced a partial corpus-based result after the provider denied fresh starts. The other eight briefs have no observed tier counts. [Previous December 9 verification](https://github.com/outloud-app/outloud-backend/blob/1215055e95dd13dc2aaae2826e4e1bc63073565f/docs/volume-verification-2026-12-09.md)

Total incremental spend · $0.2568 Apify receipts, $0.3891 Gemini token usage at standard rates, $0.0000 official X usage at published rates, $0.7578 outstanding reservations. Conservative total · about $1.4037, including outstanding reservations. The authorized maximum was $15.00.



Each live project had a $1.5000 allowance and one initial review batch reserved before search. Competitors and Conversations have first access to the acquisition budget. The audit starts up to three scoped Conversations searches and one initial Competitors search per media platform. This was a one-time verification. The first note-brief actor denial reflected the provider account allowance and bypassed the remaining project budgets.

Missing verdicts cover originals submitted for review, grouped by acquisition lane or initial routing. When no X canary succeeds, the Conversations lane uses Reddit only. Two retained Raven runs completed at the actor level while their logs recorded an unavailable SearchTimeline account pool. Canary outcomes are reported by project. Lane spend shows Apify receipts / Gemini metered usage / official X metered usage / outstanding reservations. Shared planning and evaluation appear below each table. [Apify run receipts](https://docs.apify.com/api/v2/actor-run-get) · [Official X pricing](https://docs.x.com/x-api/getting-started/pricing) · [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Gemini billing and failed requests](https://ai.google.dev/gemini-api/docs/billing#am-i-charged-for-failed-requests).

## Bible app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | 23 | 0 | 0 | 23 | 0/184 (0.0%) | — | $0.0052 / $0.0157 / $0.0000 / $0.0000 |
| Competitors | 0 | 3 | 0 | 3 | 2/30 (6.7%) | — | $0.0306 / $0.0075 / $0.0000 / $0.5000 |
| Conversations | 5 | 1 | 0 | 6 | 0/64 (0.0%) | X unavailable | $0.2210 / $0.0047 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.2008 / $0.0000 / $0.0472. All reviewed originals missing a verdict · 2/314 (0.6%).
X canary · raven failed (XUpstreamWarning).
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.

- gemini-3.5-flash-lite · 91 responses, 0 HTTP 429s, provider limits undisclosed, maximum retry delay 0s.
- gemini-3.8-flash · 1 responses, 0 HTTP 429s, provider limits undisclosed, maximum retry delay 0s.
- gemini-embedding-001 · 2 responses, 1 HTTP 429s, provider limits EmbedContentTokensPerMinutePerProjectPerModel-FreeTier=30000, maximum retry delay 60s.

Budget denials by lane · For You (2).

- Competitors below 15 · 33 reported source rows from completed lane acquisitions, 2 pending reviews, unsuccessful acquisition HTTPStatusError (3). The published selection is limited to posts that passed the current checks.
- Conversations below 15 · 78 reported source rows from completed lane acquisitions, unsuccessful acquisition inaccessible (1), unavailable (1). The published selection is limited to posts that passed the current checks.

Most frequent rejections across the run · Semantic evaluation rejected the problem match (444), For You contains native short-form media; text posts belong in Conversations only when an actual need is evidenced (150), No current unresolved audience need is evidenced (8).

Reported issues · X unavailable. Conversations acquisition used Reddit only. Competitors collection on TikTok did not complete. Discover collection on TikTok did not complete. The evaluation service timed out. Try again shortly. The evaluation service is unavailable. Try again shortly. Some sources could not be evaluated; only independently checked results are shown.

## Notes app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | 4 | 2 | 0 | 6 | 0/160 (0.0%) | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | 0 | 1 | 0 | 1 | 0/11 (0.0%) | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | 1 | 0 | 0 | 1 | 1/33 (3.0%) | X unavailable | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.1604 / $0.0000 / $0.2106. All reviewed originals missing a verdict · 1/220 (0.5%).
X canary · raven failed (NativeCapacityUnavailable).
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.

- gemini-3.5-flash-lite · 73 responses, 0 HTTP 429s, provider limits undisclosed, maximum retry delay 0s.
- gemini-3.8-flash · 3 responses, 0 HTTP 429s, provider limits undisclosed, maximum retry delay 0s.
- gemini-embedding-001 · 1 responses, 0 HTTP 429s, provider limits undisclosed, maximum retry delay 0s.

- For You below 15 · 0 reported source rows from completed lane acquisitions, unsuccessful acquisition NativeCapacityUnavailable (4). The published selection is limited to posts that passed the current checks.
- Competitors below 15 · 0 reported source rows from completed lane acquisitions, unsuccessful acquisition NativeCapacityUnavailable (3). The published selection is limited to posts that passed the current checks.
- Conversations below 15 · 0 reported source rows from completed lane acquisitions, 1 pending review, unsuccessful acquisition NativeCapacityUnavailable (4), inaccessible (1), unavailable (1). The published selection is limited to posts that passed the current checks.

Most frequent rejections across the run · Semantic evaluation rejected the problem match (355), A shared broad theme is insufficient; creative references need a concrete niche connection (13), For You contains native short-form media; text posts belong in Conversations only when an actual need is evidenced (12).

Reported issues · Instagram: media measurements could not be retrieved. TikTok: media measurements could not be retrieved. X unavailable. Conversations acquisition used Reddit only. Competitors collection on TikTok did not complete. Competitors collection on Instagram did not complete. Conversations collection on Reddit did not complete.

## Calorie tracker

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Dating app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Trading analysis app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Productivity app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Ceramics studio scheduler

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Pet-sitting marketplace

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Language-learning app

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Freelance invoicing tool

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | — | — | — | — | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Conversations | — | — | — | — | — | X unavailable · untested | $0.0000 / $0.0000 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0000 / $0.0000 / $0.0000. All reviewed originals missing a verdict · —.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.
Gemini returned no responses.
Run outcome · Apify has reached its monthly account allowance. Saved results are still available.

- For You unmeasured · Apify blocked fresh collection before evaluation.
- Competitors unmeasured · Apify blocked fresh collection before evaluation.
- Conversations unmeasured · Apify blocked fresh collection before evaluation.

## Calorie tracker Conversations diagnosis

The earlier run reported 4 accepted Conversations and complete verdict coverage for 30 Conversation-routed originals. It also reported 26 semantic problem-match rejections across the entire run. The per-post verdicts were stored in a temporary database that was deleted. I found no matching decisions in the retained provider stores. The new calorie-tracker brief stopped at Apify preflight and submitted zero posts, so there are no new post-level decisions to list or group.

The prior calorie-tracker shortfall has a verified acquisition cause. Its two denied lane starts and unavailable Reddit feeds yielded zero fresh rows, and X was unavailable. Its evaluated corpus produced four results. The surviving evidence cannot distinguish whether the 26 mismatches came from broad queries, sparse supply, or candidates correctly excluded by the gates. The new run establishes an account-wide supply block before query quality or publication gates can be measured.

Proposed query and measurement changes, with the publication gates intact:

- Test separately for tedious manual meal entry, unreliable calorie estimates from meal photos, and people explicitly seeking a food-logging replacement.
- Compare each scoped query’s unique returned posts, judged originals, and accepted Conversations. Carry the original link and recorded decision forward with the report.
- When acquisition is available, compare similarly worded requests across relevant Reddit communities. If X becomes available, keep its receipts and yield separate to distinguish platform supply from query fit.

## Coverage and blockers

| Lane | Bible app | Notes app | Other eight briefs |
|---|---:|---:|---|
| For You | 23 / 15 | 6 / 15 | Blocked before evaluation |
| Competitors | 3 / 15 | 1 / 15 | Blocked before evaluation |
| Conversations | 6 / 15 | 1 / 15 | Blocked before evaluation |

- **Budget improved.** Every brief was assigned $1.50. The verifier reserved the $0.50 TikTok start plus evaluation headroom. The two internal denials both hit the Bible app’s For You lane. Neither target lane recorded an internal budget denial in a brief with lane counts. The Apify account allowance remained an independent blocker.
- **Gemini throttling improved where measured.** The first two briefs had no generation HTTP 429s and overall missing-verdict rates of 0.6% and 0.5%. The Bible app saw one embedding 429 that disclosed a 30,000 input-token/minute limit. Generation timeouts and 503s still occurred. The other eight briefs never reached Gemini, so rate-limit improvement across all ten is unverified.
- **X remained unavailable.** Raven’s Bible canary failed with the upstream account-pool warning. The notes canary was denied by the Apify allowance. No official X bearer token was present. The two Conversation selections used Reddit only.
- **Apify blocked the full rerun.** The provider returned its monthly allowance error regardless of local budget headroom. Eight briefs stopped before review. The credential’s read-only limits endpoint returned HTTP 403, so the reset date and exact provider balance are unverified. [Apify account limits](https://docs.apify.com/api/v2/users-me-limits-get)

Both target lanes fell short on each brief with output. The blocked briefs provide no measurement of a 15-post floor.

## Rerun command

```sh
.venv/bin/python scripts/research/verify-volume.py --live --budget 15 --confirm-spend --pause-between-projects 10 --retry-window 120
```
