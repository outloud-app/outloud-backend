# Outloud Volume V2 Phase 3 checkpoint

Qualification now assigns Exact, Adjacent and Category competitor tiers from the evidenced competitive relationship. An automatically found publisher can be Exact when its original post demonstrates the same customer job. A supplied name paired with a partial capability match is Adjacent. Existing compatible verdicts remain reusable. Shared-market candidate posts require product-specific semantic evidence before they can qualify in Conversations or Competitors.

## Qualification review

The retained November 21 and December 8 reports contain original excerpts and recorded decisions from Watchers and Cal AI. The fix uses those failure patterns across products. The underlying historical reports and workspaces remain as recorded. [November 21 rejection samples](volume-baseline-2026-11-21.md#ten-rejected-posts-for-manual-review) · [December 8 quality review](volume-verification-2026-12-08.md#intake-and-quality-review)

| Recorded example | Assessment |
| --- | --- |
| TradingView user requesting alternatives with technical-indicator alerts | The ongoing software need is explicit. Alternative wording and the supported capability matter for qualification. |
| Bitget testimonial with requests for better charting and custom alerts | The feature gap can be evidence when the literal request and product capability agree. A favorable testimonial alone conveys no unmet need. |
| Xendra promotion attributed to an ambassador | The post lacks verified first-party ownership. Keep it out of Competitors. |
| Cross-posted analytics product preview | Maintain duplicate suppression. An announcement with a reader feedback question belongs in publisher evaluation. |
| Developer asking the audience what software it wants | The author supplies no current personal need. Maintain the rejection. |

A new regression confirms that an author can build a personal workaround and still have a literal, unresolved customer problem. Its corresponding launch and waitlist version remains excluded. Exact and Adjacent Conversations without engagement counts continue to pass when their source, date, relevance and quoted needs are verified.

## Evaluation and allocation

- The existing queue prioritizes pending work for sections below their floor. Known transient outages and incomplete responses retry with bounded delay. Gemini retry times take precedence, and budget denials and repeated failures retain longer backoff. Partial success remains in the cache. The regression completes one verdict during a partial batch, waits 20 seconds after the simulated transient result, and claims only the missing original.
- A section already at or above 15 stops competing for new acquisition while other sections have a deficit. Pending decisions can be recovered before expansion, and later acquisition decisions use the latest counts. A scenario with 30 For You, five Competitors and two Conversations prioritized Conversations and Competitors.
- Diagnostics survive backend revalidation and desktop delivery, including the collection stopping condition. The desktop uses that condition to tell the user why a below-floor feed is incomplete. Tier labels remain tied to backend decisions.

## Verification

- 468 backend tests passed. The macOS Debug build and offline workspace checks passed with a Swift warning in an unchanged task capture.
- An offline fixture went through backend qualification and the desktop API. Backend and API counts were 1 For You, 1 Competitors and 1 Conversations. The macOS check decoded and persisted all three with their original tiers and found one item in each corresponding lane. The fixture included a metric-free Conversation and a competitor with the same-job tier.
- Code touched `research/research_policy.py`, `research/research_providers.py`, `research/research_quality.py`, `research/evaluation_worker.py`, `research/live_discovery.py`, `research/app.py` and `research/workspace_refresh.py`, with regressions in the existing backend test suite. Desktop changes are in `outloud/ResearchClient.swift`, `outloud/ResearchStateViews.swift` and `scripts/WorkspaceChecks.swift`.
- Spend was $0.00. The fixture tests verify the behavior of the gates and delivery path. Live recall and the rate of false positives remain unmeasured.

The live verification procedure uses the three frozen development briefs, independent cold provider stores, the application research entry point and the approved $5 combined development budget. [Development briefs](volume-v2-phase-4-briefs.json) · [Live verification status](volume-v2-live-validation-2026-12-09.md)
