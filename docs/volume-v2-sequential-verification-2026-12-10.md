# Outloud Volume V2 sequential development verification

The three development briefs use Jimmy Odiambo's Apify account and the application research entry point. Each starts with its own empty provider store and retains its state for diagnosis. The minimum is 15 qualified results in each of For You, Competitors, and Conversations for each brief. [Frozen development briefs](volume-v2-phase-4-briefs.json) · [Previous live audit and replay](volume-v2-live-validation-2026-12-09.md)

## Gemini before collection

The configured primary, `gemini-3.5-flash-lite`, returned a valid structured response before the first paid collection. The configured fallback, `gemini-3.8-flash`, and the model that handled the December 9 replay, `gemini-3.1-flash-lite`, returned HTTP 503 during that preflight. The preflight metered $0.000014 at standard rates. Gemini reported zero HTTP 429s on the first project. Requests that timed out or returned HTTP 503 still left some reviews incomplete. [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)

## Sequential live results

The table uses the counts that reproduce against the saved current verdicts. The food pantry brief cleared the 15-result minimum in For You. All three briefs remained below 15 Competitors and 15 Conversations. Weak same-job acquisition and limited first-party and firsthand evidence remain engineering constraints.

| Development brief | Completed reviews | For You | Competitors | Conversations |
| --- | ---: | ---: | ---: | ---: |
| Subcontractor compliance documents | 147/151 | 8 (2 Exact, 6 Adjacent) | 0 | 0 |
| Podcast transcript clip finder, continuation with current verdicts | 170/177 saved originals | 13 (8 Exact, 5 Adjacent) | 3 (3 Exact) | 1 (1 Exact) |
| Food pantry stock rotation | 155/164 | 22 (12 Exact, 10 Adjacent) | 1 (1 Exact) | 0 |

The construction run submitted 76 For You, 34 Competitors and 41 Conversations originals for review. Semantic mismatch was recorded for 113 distinct originals. Broad construction-management searches delivered general management demos and discussions, with little evidence tied to the stated task of tracking subcontractor insurance documents. The Raven X canary returned an upstream warning. A representative manual review found that the post about passing risk down the subcontracting chain could inspire relevant content. The engine's Exact selection about profit margins had a weak connection to the target job. [Construction live results](volume-v2-phase-4-construction-2026-12-10.md) · [Risk-chain post](https://instagram.com/p/DgtzAIVSN8y/) · [Profit-margin post](https://instagram.com/p/DZBRqjahD5o/)

The initial podcast run stopped on an import error after code was edited while it was active. Its saved review trace and corpus retain 97 originals and 72 completed verdicts. Running the production selector against those saved verdicts cost $0.00 and recovered 14 For You results and two Conversations. Manual review identified the X result as a poll about what other editors would pay to avoid. The new evidence check removed that result in a second cache-only selection. [Interrupted podcast run](volume-v2-phase-4-podcast-2026-12-10.md) · [X poll](https://x.com/pleofon/status/2130769456058007598/)

The podcast continuation restored 15 checked results when it first opened the saved corpus. It generated a detailed plan and finished with 16 For You, three Competitors and two Reddit Conversations in the live report. A cache-only revalidation found four published entries whose newer reviews had superseded older positive decisions. Two posts were marked irrelevant, one fell below the media relevance gate and the newer review classified one Reddit post as a competitor mention. Final selection now applies the verdict for the refined product context when it exists. The table records the independently reproduced counts after applying the new judgments. The X fallback canary returned no usable original during the continuation, so its published Conversations came from Reddit. [Podcast continuation](volume-v2-phase-4-podcast-continuation-2026-12-10.md) · [Verified CastCut post](https://x.com/BuiltByDJP/status/2101400984773865477/) · [Current Reddit Conversation](https://reddit.com/r/documentaryfilmmaking/comments/1ydfqim/whats_your_workflow_for_sorting_and_categorizing/)

The pantry brief cleared the For You minimum. Its latest search collected examples of volunteer-run food pantries and food donation programs, and one first-party Pantevo post demonstrated donation and inventory management. All 42 Conversation reviews completed. None met the lead criteria even with an X fallback and both scoped and global native Reddit searches. The X fallback through API Dojo returned usable canaries for the podcast and pantry after Raven reported its upstream warning. [Pantry live results](volume-v2-phase-4-pantry-2026-12-10.md) · [School pantry post](https://instagram.com/p/DbotJpVhbga/) · [Pantevo publication](https://x.com/Pantevo_app/status/2123657162291560538/) · [API Dojo acquisition adapter](https://apify.com/apidojo/twitter-scraper-lite)

The configured alternate Gemini model reached its daily free-tier quota in the second run. Before continuing the podcast case, `gemini-3.1-flash-lite` passed the structured-response check. It returned 10 HTTP 200 responses during the continuation while the primary returned 12 HTTP 503 responses. The continuation used a separate copy of the saved podcast corpus.

## Corrections made during the run

- The verifier can select one named case from the frozen file while preserving each brief's inputs and saving a separate ledger. Reports distinguish the initial shortlist from later reviews and count repeated rejection reasons once per original. [Verifier](../scripts/research/verify-volume.py)
- Product planning now tries a fallback on a timeout and retries once after an explicit upstream error. The media planner asks for a specific object, task or capability from the brief. The fallback ranks distinct phrases supported by the brief's wording so generic sentence fragments do less work. The verifier records actual HTTP response counts in new runs. [Gemini integration](../research/research_providers.py) · [Native query planning](../research/native_collection.py)
- A read-only check of a construction publisher run found five profile candidates after Outloud's 35-second wait. The actor's stored input confirmed that the run was a profile lookup. Those rows can help verify a publisher and do not count as competitor posts. Publisher lookups and post collection now wait up to the actor's 90-second timeout and keep the original run ID. [Publisher collection](../research/competitor_accounts.py)
- The podcast corpus exposed a redundant publisher lookup. Outloud had verified `resound.fm`, while the next lookup proposed `Resound` again. Follow-up discovery skips known publisher aliases, requires an observed name in the post or author field, and prioritizes quotes about the same job. Publisher verification, capability evidence, and date checks still apply to any selected post. [Competitor expansion](../research/competitor_fill.py)
- A quoted question about what others would hypothetically pay to avoid is excluded from Conversations when that quote contains no firsthand claim. The change has a regression test and revalidated the initial podcast corpus without new provider calls. [Research quality](../research/research_quality.py) · [Regression](../research/test_match_tiers.py)
- The final publication pass replaces carried reviews when the same original has a newer verdict for the refined product plan. Checked work is retained while the refined verdict remains unavailable. [Live selection](../research/live_discovery.py) · [Regression](../research/test_native_workspace_contract.py)

## Budget and verification

| Development work | Conservative USD amount |
| --- | ---: |
| Earlier development verification and replay | $1.247483 |
| December 10 Gemini checks, both preflights | $0.000023 |
| Subcontractor live audit | $0.474753 |
| Initial podcast live audit | $0.370798 |
| Pantry live audit | $0.617505 |
| Podcast continuation | $0.497704 |
| **Combined conservative development bound** | **$3.208266** |
| **Remaining under the $5 development authorization** | **$1.791734** |

The amounts include settled Apify receipts, Gemini token usage valued at standard rates, and outstanding reservations. The separate holdout allocation has not been used. The research and API suites passed 483 tests. The local service restarted and passed its health check with Jimmy's Apify credential, API Dojo as the X fallback, and Gemini 3.1 Flash-Lite as the evaluation fallback. [Earlier cost reconciliation](volume-v2-live-validation-2026-12-09.md)
