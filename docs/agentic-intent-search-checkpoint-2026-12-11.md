# Outloud intent-driven acquisition checkpoint

## What the prior corpus shows

The two paid-from-prepaid runs acquired 46 originals for $0.24. The individual audit connects each original to the exact recorded query, source, automated decision and manual classification. The original timed outcomes of one and zero, and the two post-run automated acceptances, remain recorded separately. [46-original individual audit](agentic-intent-acquisition-audit-2026-12-11.md)

Of 43 automated rejections, 39 were justified for Conversations, two missed firsthand acquisition problems, and two could not be judged from the saved excerpt. One of three accepted posts was generic distribution advice. The manual audit found four supported Conversations, one potential Competitors lead and no established For You candidate.

Both global Reddit batches returned six records and no supported Conversations. Returned subjects included phone hardware, personal relationships and finance despite app-marketing queries. The artifacts show this mismatch without establishing why the provider returned those records. Broad founder language on X drew general advice, promotions and networking posts. Scoped Indie Hackers runs found firsthand problems alongside product pitches and repeated Apple Ads updates. This establishes acquisition drift and evaluation errors in the same corpus. It supplies no evidence of market scarcity. [Rejected X launch friction](https://x.com/kythanh/status/2129474167213109265/) · [Rejected Reddit switching friction](https://reddit.com/r/indiehackers/comments/1y5c7um/after_my_apps_made_20k_this_year_my_latest_app/)

## Implementation

- The controller first grounds direct, indirect and unsupported problems in exact text from the full public brief. A supported research intent describes whose discussion would help, what evidence to look for and how the audience might describe it. Each search records that intent and its executed query. An unsupported capability cannot become a search direction.
- Indexed leads retain their source, available evidence, and search provenance. The controller can assess several leads in one call. Only promising or plausibly useful uncertain links are eligible for indexed-to-original retrieval. Native search and community browsing remain available. A single background evaluation reviews the verified original. The lead assessment neither publishes a result nor replaces source verification.
- Potential cross-section leads are recorded as hypotheses, with no separate collection or publication. Final qualification retains original identity, authorship, date, exact supporting evidence, 30-day freshness and deduplication.
- Fifteen is the minimum. Submission can omit IDs, and verified originals remain available even if the controller supplies a subset. The evaluator and final report no longer stop or slice at 15. Milestone timing and actual cumulative delivery are separate.
- The trace records intent, provider, exact query, submitted and returned depth, preliminary classifications, requested and verified originals, acquisition duration, settled costs and result yield. It reports provisional relevance and assessment coverage separately from verified acquisition precision, and potential cross-section relevance separately from verified market relevance.

The full backend suite passed **509 tests**. A synthetic fixture qualified and returned all 100 originals and recorded the time to result 15. That verifies publication beyond the minimum under controlled inputs. It does not measure real acquisition.

## Live Phase A

The keyless-only diagnostic used the same frozen Outloud brief, no benchmark URLs or community seeds, and the three remaining local OpenRouter requests. One response truncated and two plan submissions failed schema validation. The CLI stopped at its request limit after 54.5 seconds and made no Exa calls. There was no accepted live product analysis, research direction, executed search or discovered community. The attempted strategies cannot be assessed from the saved trace because invalid tool arguments were omitted.

| Measurement | Result |
| --- | ---: |
| Promising indexed URLs | 0, search did not start |
| Exa searches / social actor starts | 0 / 0 |
| Originals retrieved or qualified | 0 / 0 |
| Model requests | 3 |
| Prompt / completion tokens | 9,595 / 7,661 |
| Acquisition and model costs | $0.00 |
| Cost per qualified Conversation | Undefined |

The failure is preserved in `artifacts/agentic-intent-discovery.json`. Afterward, the planner was restricted to a dedicated first tool call with reasoning disabled for brief strategy calls. Validation now returns safe field paths and error types without storing invalid arguments. Those changes passed fixtures. The local model ledger reached zero, so the recovery has not been measured live. The prior native-first runs did reach acquisition, while this run did not. No live search-quality or cost comparison is available.

## Resource boundary

Apify metadata reported about $4.61 of unused account credit and zero active jobs. That balance does not authorize retrieval. The local Exa ledger still showed 2 of 80 daily searches. Phase B and C require explicit approval for live Reddit and X retrieval, and the corrected Phase A needs a renewed free request window. A minimal authorized retrieval probe remains necessary before using the direct-URL adapters as a live capability. The production pipeline, other research sections and clients were outside this change.

Reproduction for the keyless diagnostic after free capacity is available:

```sh
.venv/bin/python scripts/research/verify-agentic.py \
  --public-brief docs/agentic-outloud-public-brief.json \
  --discovery-only --requests 3 --seconds 150 \
  --output artifacts/agentic-intent-discovery-retry.json
```
