# Specialized research workers and Buttondown recovery

The Backend work started at `9bc03ea159974a50d28e87906f2ae42f1afda385` on `develop`. The macOS `develop` head was `e351ef0caa167a5e77c53cb0ec34defdcb822427`. The [Buttondown run report](agentic-unified-research-2026-12-11.md), [unfiltered originals](agentic-buttondown-unified-evidence-2026-12-11.md), and [independent usefulness audit](agentic-buttondown-unified-audit-2026-12-11.md) supply the baseline.

## Implementation

Conversations, Competitors and For You now have independent strategy contexts, tool lists, stop states and progress. They share one ordinary desktop project brief and publisher enrichment, one evidence workspace, one deadline and one financial budget. Each context includes its own recent outcomes and narrowly routed evidence. Conversation search still uses the customer-perspective prompt, structured Exa, corrected Reddit relevance sorting, automatic original lookup and objective identity and date checks.

The coordinator runs the workers concurrently and allows at most two strategy or ranking calls to be in flight. It protects up to three initial strategy turns per active section and reserves ranking capacity when the request budget supports it. The provider budget protects up to two initial actor ceilings per usable route, reduced by actual gross reservations in that lane. On completion or a known provider failure, unused holds become available to other lanes. Account limits, cumulative reservations and provider start ceilings still govern each request. Pending obligations stay reserved until settlement. The model chooses queries and competitive relationships.

Candidate websites get bounded automatic metadata reads. If a comparison page has no account link, the controller can check the same product's homepage or ask the existing profile-search adapter for a candidate whose profile links back to the official product domain. After the worker establishes a direct or substitute relationship, a verified publisher account can advance automatically to original collection. The For You worker can look up up to four indexed permalinks per batch, with three automatic batches under the shared budget. Known originals are reused and every eligible indexed record remains visible.

Ranking is a separate batched pass over acquired originals with a rubric for each section. Progress delivers originals immediately. Later rank events carry a versioned display order. Scores use a 0–1 estimate, with publication date as a tie-breaker. Unranked records remain present in acquisition order after ranked records. Ranking can suggest a lead for another worker. The receiving worker sees the source provenance and must establish its own evidence requirements. Shared account attribution and original permalink deduplication remain in the unified workspace.

The Mac client already uses background research and polls versioned snapshots. The experimental runner emits section progress and ranking revisions separately. Production remains on its existing research and publication path.

## Recovery from saved evidence

The saved Buttondown project used ordinary launched-product onboarding. This continuation loaded its existing competitor sites and Instagram index results, without repeating discovery. Free public-site checks read all 12 candidates. Eleven returned product or article metadata. One did not expose sufficient metadata. The Leaky Paywall comparison page linked to its Instagram account. A third-party article about Kit linked to the article publisher's account, which did not establish Kit attribution. Same-site homepages for the checked alternatives yielded no second attributable Instagram publisher. I selected Leaky Paywall as a substitute for publishers that prioritize subscriptions and access control. [Leaky Paywall publisher evidence](https://leakypaywall.com/substack-alternative/) · [Full recovery evidence](agentic-buttondown-specialized-recovery-evidence-2026-12-11.md)

| Section | Prior Buttondown delivery | Saved recovery result | First verified recovery original | Final recovery cost |
| --- | --- | --- | ---: | ---: |
| Conversations | 108 discoveries, 100 verified, 21 audit-confirmed useful | Original corpus reused for ranking | The prior run's first original arrived at 45.945 s | $0 |
| Competitors | 12 candidate websites, zero originals | 12 verified original posts from Leaky Paywall | 19.080 s | $0.0322 |
| For You | 12 indexed Instagram publications, zero originals | 11 verified originals and one indexed-only lead | 8.018 s | $0.0297 |

Recovery took **63.199 seconds** through initial reconciliation, with first-result timing relative to session construction. It started three original-lookup batches and one publisher collection. Three actors succeeded and one timed out with three of its four requested originals available. The unmatched permalink remains in the evidence as indexed-only. Recovery made zero strategy requests, zero Exa searches and zero X calls. No direct lookup was avoided through cross-section reuse in this particular continuation.

The approved recovery ceiling was $0.55 prepaid. Gross actor reservations were $0.40 with $0.05 financial headroom. Initial receipts totaled $0.0592. A later read-only check found all four receipts terminal and **$0.0619 settled**, with zero outstanding reservations. The $0.0027 revision was absorbed by existing gross reservations. Media remained caption, preview and engagement metadata. No video analysis or new cash charge was recorded.

## Ranking verification

The ranker received the saved public brief and original evidence. The previous Codex usefulness labels were held out and applied only to the finished order. Identical cross-posts count once in the comparison totals. For example, entries 10 and 95 describe the same issue.

| Positions inspected | Audit-confirmed useful in acquisition order | Audit-confirmed useful in ranked order |
| ---: | ---: | ---: |
| 5 | 1 | 2 |
| 10 | 2 | 4 |
| 15 | 5 | 9 |
| 20 | 8 | 12 |
| 30 | 9 | 16 |

The ranking moved more audit-confirmed conversations into the first 20 positions. Its first result was a maker's market-research post and the top five also included adjacent material and an industry article. The ranking is therefore still noisy at the top. It suggested three Competitors leads from Conversations. The suggestions stayed advisory. They did not enter recovery as verified publishers. [Complete display order and reasoning](agentic-buttondown-specialized-ranking-2026-12-11.md) · [Independent usefulness audit](agentic-buttondown-unified-audit-2026-12-11.md)

| Ranking scope | Requests | Input tokens | Output tokens | Time | Inference cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 100 saved Conversations originals | 8 | 34,780 | 8,565 | 65.744 s | $0 |
| 12 recovered competitor originals | 1 | 7,275 | 1,116 | 10.473 s | $0 |
| 11 recovered For You originals | 1 | 4,096 | 888 | 5.737 s | $0 |

One of the original Conversations batches returned no valid scores. I retried only its 16 unscored originals and retained all 108 rows, including eight indexed-only entries. The two media ranking batches ran concurrently after acquisition. Total ranking overhead was ten free requests and 46,151 input plus 10,569 output tokens. There was no live strategy inference during recovery. A separate fresh benchmark is required to measure each worker's strategy tokens and useful coverage together.

## Provider availability and limitations

The PayWithWire Chrome profile already held a provisioned Exa account. I verified authenticated access to its API Keys page. Onboarding showed $10 of included credit. The existing experimental integration uses keyless Exa through its local daily limit, which remained exhausted. The account provisioning did not change that limit. [Exa dashboard](https://dashboard.exa.ai/api-keys)

The newly observed balances were 14 local free OpenRouter requests, 0 local Exa searches, and approximately $1.1234 of Apify prepaid capacity. No account rotation, X registration or new purchase was used. A fresh three-section benchmark remains pending because the configured Exa allowance was exhausted.

The original Buttondown run took 420.016 seconds, used 26 strategy requests and 272,162 total model tokens, blocked 81 repeated or unproductive actions and spent $0.688. This continuation used saved leads to test downstream acquisition. It took 63.199 seconds for recovery and procured 23 originals in the two previously unserved sections. The scopes are different, so those figures do not measure an end-to-end efficiency gain for the specialized workers. Both recovered sections stayed below 15 originals before any usefulness judgment.

The Backend suite passed 532 tests. Regression coverage includes concurrent specialized execution, follow-up budget holds after a first actor completes, original retrieval and publisher attribution, section-local failure, partial ranking output, cross-section routing and retention of every acquired result.
