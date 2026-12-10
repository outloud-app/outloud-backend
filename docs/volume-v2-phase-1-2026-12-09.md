# Outloud Volume V2 Phase 1 checkpoint

Phase 1 repaired the product brief, Conversations eligibility and scoped Reddit planning on the current `volume-v2` branches. Offline regressions and a macOS Debug build passed. The release floor is 15 qualified results each for For You and Competitors and 15 combined across Reddit and X for Conversations, where the market has enough eligible public content.

## Branch state

| Repository | Local starting head | Remote head verified at start |
| --- | --- | --- |
| Backend | `435c425` | `1215055` |
| macOS | `e0f3316` | `e0f3316` |

Both checkouts were on `volume-v2`. The backend was already five commits ahead and had local edits in `research/live_discovery.py`, `research/provider_budget.py`, `research/test_provider_budget.py`, `research/test_volume_changes.py` and `scripts/research/verify-volume.py`, plus an untracked `research/test.py`. Phase 1 is a working-tree diff. Existing edits were carried forward.

## Baseline checked

| Evidence | For You | Competitors | Conversations |
| --- | ---: | ---: | ---: |
| Original December 9 audit, projects reaching 15 | 6/10 | 1/10 | 0/10 |
| Later December 9 audit, Bible app | 23 | 3 | 6 |
| Later December 9 audit, Notes app | 6 | 1 | 1 |
| Later December 9 audit, other eight briefs | Unmeasured | Unmeasured | Unmeasured |

- In the original December 9 audit all ten Raven X canaries failed, and regular X queries were skipped. The freelance invoicing brief lacked 234 of 238 verdicts. The $0.2627 per-brief allowance could not fund a $0.50 TikTok start. The current verifier checks that a brief can afford the start plus an evaluation batch before collection. The later audit used $1.50 per brief and still encountered Apify's account-level allowance.
- In that later audit the two measured briefs returned Conversations from Reddit. Raven produced an upstream account-pool warning for the Bible brief. The Apify account denied the Notes canary and prevented fresh collection for the rest. Gemini generation recorded zero HTTP 429s for the two measured briefs, with 0.6% and 0.5% missing overall verdicts. There was an embedding 429, plus generation timeouts and 503s. The eight stopped briefs have no corresponding evaluation measurements.
- The December 8 verification reported failures across acquisition and evaluation. Watchers and Cal AI reached 15 For You results. The original scoped searches returned some accepted Reddit posts, while X returned zero and one verified competitor handle yielded no posts. The November 21 baseline measured existing evidence and saved snapshots. Cold-start performance still needs independent measurement.

[Original December 9 audit](https://github.com/outloud-app/outloud-backend/blob/1215055e95dd13dc2aaae2826e4e1bc63073565f/docs/volume-verification-2026-12-09.md) · [Later December 9 audit](volume-verification-2026-12-09.md) · [December 8 verification](volume-verification-2026-12-08.md) · [Live baseline](volume-baseline-live.md) · [November 21 baseline](volume-baseline-2026-11-21.md) · [Pipeline audit](research-pipeline-audit.md)

## Changes and regression evidence

| Confirmed cause | Repair | Offline evidence |
| --- | --- | --- |
| The desktop serialized the first 400 characters as the problem. Backend context preferred that field over Gemini's grounded problem. | Send the full description, and recognize the legacy description excerpt. Preserve explicit problems. Extend the existing Gemini planner to extract evidence-backed capabilities, audiences, problems, jobs, workflows, alternatives, customer vocabulary and problem groups. Keep uncertain claims out of capability matching. Bind fresh evaluation cache keys to the checked understanding. | Two invoicing products with the same opening and different capabilities after character 400 produced different query plans. A CSV export request qualified for the exporter and was rejected for the payment reminder product. A claimed Zapier export without evidence stayed out of the product capabilities. |
| Lower tiers applied a competitor engagement gate to Conversations. | Require original, recent, semantically checked Conversations and apply spam screening across tiers. Shared market candidates require a product-specific verdict before they can qualify. Keep the existing media engagement checks. | Metric-free Exact, Adjacent and market-derived Conversations passed with eligible evidence. Stale, spam, indexed excerpt and missing-verdict fixtures were excluded. A seeded selection published qualified Exact and Adjacent results past 15. Category remains a fallback for a short section. |
| Scoped search accepted plain text and dropped compiled Boolean queries. An empty plan could pass through silently when global Reddit search was disabled. | Use the retained activity groups or recover the activity branches from compiled text. Recover scoped searches from grounded tasks and available communities after planner failure. Report empty plans explicitly and reuse the initial plan during fill. | Plain and Boolean plans both produced valid harshmaur payloads. Empty and failed plans recovered from an observed community when present. With unavailable suggestions and no observed community, the empty-plan reason was recorded. |
| Acquisition counts mixed provider responses and processed sources, and failed evaluation could appear to be failed retrieval. | Extend the existing verifier and quality report with product context, source and query attempts, publisher verification, raw and normalized rows, unique originals, shortlist and verdict coverage, rejection stage, published counts and stopping condition. Use the existing project and lane ledger for spend. | The native pipeline fixture reported 4 raw rows, 2 normalized rows, 1 unique original and 1 published result. A separate cached-only verifier run exercised the report at $0.00 and recorded its cached-only stop. |

### Files changed

- Desktop brief and backend product context · `outloud/ResearchClient.swift`, `research/app.py`, `research/product_profile.py`, `research/research_providers.py`, `research/research_retrieval.py`, `research/evaluation_worker.py`.
- Native planning, qualification and acquisition reporting · `research/conversation_fill.py`, `research/native_conversations.py`, `research/native_collection.py`, `research/source_discovery.py`, `research/research_quality.py`, `research/live_discovery.py`, `research/community_feeds.py`, `research/competitor_accounts.py`, `research/competitor_fill.py`, `scripts/research/verify-volume.py`.
- Regression coverage · `research/test_product_context.py`, `research/test_conversation_fill.py`, `research/test_match_tiers.py`, `research/test_multiniche_research.py`, `research/test_native_conversations.py`, `research/test_native_workspace_contract.py`, `research/test_research_providers.py`.

## Runtime configuration and expenditure

- The running local service reported native acquisition with cached-only disabled. The process had Gemini and Apify credentials configured. It was set to Raven for X and harshmaur for Reddit. An official X credential was absent. Global Reddit search was off, while scoped conversation and native media starts and source discovery were enabled.
- Gemini's configured client defaults are 12 requests and 200,000 estimated input tokens per minute for each model. Evaluation jobs can be queued after a failed batch. The running local process had neither worker execution nor a foreground retry window enabled. The live verifier enables both for its bounded batch.
- The current source defaults are $5 monthly and $2 per market. The read-only inspection found a legacy local ledger with a $99.992305 cumulative net total and no settlement classification column. Its historical December adjustments give it a negative net under the present monthly calculation. The provider's available balance and reset date remain unverified. The ledger is separate from the proposed Phase 1–4 allocation.
- Phase 1 incurred $0.00 of provider spend. The proposed $5 for Phases 1–4 is unused and requires separate spend authorization under the brief. The independent holdout allocation is also unused.

## Verification and checkpoint

- Backend suite · 459 tests passed. The test runner emitted a dependency deprecation warning for Starlette's HTTPX integration.
- macOS · Debug build passed with signing disabled.
- Cached verifier · The freelance-invoicing brief recorded 0 For You, 0 Competitors and 0 Conversations from the available checked corpus, with $0.00 incremental spend. This measures the cache replay and report path.
- Remaining blockers · Apify's last observed account-capacity failure, Raven's upstream warnings, no configured official X credential, and incomplete evidence for provider availability, competitor post coverage and the 15-item floor on unfamiliar projects. Existing evidence does not establish a market-supply limit.

Phase 2 is the next approval checkpoint. It covers community acquisition yield, customer-language diversity, X reliability, independent competitor discovery and publisher-post retrieval. Comprehensive live verification follows the Phase 3 checkpoint.
