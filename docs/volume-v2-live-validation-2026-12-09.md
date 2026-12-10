# Outloud Volume V2 live verification status

## Phase 4 development verification

**Decision — Engineering-limited.** Each section requires at least 15 qualified results. All nine project sections fell short in the initial live audit and in the subsequent review of the same corpus. Provider failures and weak precision leave market supply and cost per useful result unmeasured.

The three [frozen development briefs](volume-v2-phase-4-briefs.json) used the application's research entry point and separate empty caches. The earlier Dishutch account hit its monthly Apify allowance before collection. With Jimmy Odiambo's Apify account active, the live audit collected 129 originals. Both configured Gemini text models then reported daily free-tier quotas and none of the 129 originals received a verdict during that run. X's Raven actor reported an unavailable SearchTimeline account pool, and the official X fallback had no configured credential. [Dishutch results](volume-v2-phase-4-live-results.md) · [Jimmy live results](volume-v2-phase-4-jimmy-results-2026-12-09.md) · [Jimmy live evidence](volume-v2-phase-4-jimmy-evidence-2026-12-09.json)

The live report preserves searches, communities, publisher evidence, acquisition counts, per-lane provider spend and timings. The live runs took 691 seconds, 389 seconds and 432 seconds respectively, with no first useful result. Earlier architecture results used different briefs and provider conditions, so they provide historical context only. [December 9 historical verification](volume-verification-2026-12-09.md)

## Evaluation replay

Stored Apify datasets matched all 129 audited originals by URL and title/body revision hash. A separate, isolated replay used the same briefs, recorded metrics and publisher evidence with `gemini-3.1-flash-lite` for evaluation. The replay made no new actor starts. One podcast verdict remained incomplete after a bounded retry. The table shows the application's selection after applying the Conversations quality fix to cached verdicts.

| Frozen brief | Completed reviews | For You | Competitors | Conversations |
| --- | ---: | --- | ---: | ---: |
| Subcontractor compliance documents | 41/41 | 0 | 0 | 0 |
| Podcast transcript clip finder | 38/39 | 3 (1 Exact, 2 Adjacent) | 0 | 0 |
| Food pantry stock rotation | 49/49 | 1 (1 Exact) | 0 | 0 |

All four selections came from Instagram. Each brief returned zero Reddit and zero X Conversations, and no Category matches. Semantic mismatch was the most frequent rejection for all briefs (33, 25 and 33 respectively). Text-only format, broad topical overlap, insufficient verified video engagement and missing first-party competitor evidence also caused exclusions.

- The construction post initially passed as Exact. The author disclosed building a tool, disclaimed being a construction PM and asked other people to supply their workflows. The quality fix removed it. [Construction post](https://reddit.com/r/ConstructionManagers/comments/1yg2l7b/how_do_you_track_subcontractor_insurance/)
- The podcast clip-editing post fits the target audience. The storyboard workflow is a plausible Adjacent reference. The general podcast-starting post is a weak match for finding and exporting excerpts from transcripts. [Clip edit](https://instagram.com/p/DaVigyjMgfd/) · [Storyboard workflow](https://instagram.com/p/DfhoSoBMate/) · [Starting a podcast](https://instagram.com/p/Dd_itkqDbrC/)
- Manual review found the pantry selection weak for volunteer stock rotation. The video demonstrates household grocery inventory and meal planning. The table preserves the engine's Exact verdict. [PantryPal video](https://instagram.com/p/DcZC_wsxdLo/)

## Corrections and verification

- The scoped token initially lacked request-queue creation, which caused all six original TikTok starts to fail. Adding Apify's Storages Create scope while keeping restricted execution restored access. A single isolated TikTok probe returned five normalized original rows from five raw rows and Apify settled it at $0.00. The probe's $0.50 ceiling was released on settlement. Its rows are excluded from the development counts. [Apify limited permissions](https://docs.apify.com/account/api-tokens/limited-permissions)
- [Provider quota handling](../research/research_providers.py) and [live collection](../research/live_discovery.py) now pause fresh paid collection only when every configured text model confirms daily quota exhaustion. They keep collected and checked work and report the retry time. The [verifier](../scripts/research/verify-volume.py) can preserve its ledger, corpus and pending jobs in a new private directory with `--state-dir`. The macOS research status now reports the daily evaluation limit.
- The [Conversations filter](../research/research_quality.py) rejects the tool-building solicitation pattern seen in the construction post. A [regression test](../research/test_match_tiers.py) covers that evidence pattern. [Provider](../research/test_research_providers.py), [workspace](../research/test_native_workspace_contract.py) and [verifier](../research/test_volume_changes.py) tests cover quota and audit behavior.
- The research and API suites passed 474 tests. The full backend suite reported 512 passes and 51 licensing failures, including regional checkout currency assertions. The same 51 failures reproduced in the licensing-only suite. The macOS Debug build and workspace checks passed. The local backend was restarted and its health check passed with Jimmy's credential.

## Expenditure

| Development work | USD |
| --- | ---: |
| Original live audit, settled Apify receipts | $0.670903 |
| Original live audit, outstanding reservations at report time | $0.511458 |
| Evaluation replay, including retry, metered at standard rates | $0.065122 |
| TikTok scope probe, settled Apify receipt | $0.000000 |
| **Conservative combined bound** | **$1.247483** |
| **Remaining under the $5 development authorization** | **$3.752517** |

A subsequent read-only receipt check observed $0.9812 across 47 terminal Apify runs in the audit window. The conservative bound retains the original report's outstanding reservations to avoid treating window totals as complete, exclusive settlement. Replay usage is valued at published rates and may differ from the provider's invoice. [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing?hl=en)

## Phase 5 independent holdouts

The separate $5 holdout allocation is unused. Phase 5 starts after completed development verification and an implementation freeze, with three new briefs independently selected by the owner. A bounded follow-up would first verify reliable evaluation and X or Reddit acquisition, then measure remaining lane gaps and review job-specific precision on the frozen development briefs under the remaining development budget. Production readiness remains unverified.
