# Outloud Conversations agent checkpoint

The backend now has a local Conversations experiment. A model chooses its next tool after seeing the results of its previous actions. The initial target is 15 qualified original posts or comments. The experiment runs from a separate command-line entry point. The macOS app, website, Volume V2 production routes, billing, and monitoring are unchanged.

## Implementation

- The model can discover communities and public leads through keyless Exa, sample Reddit globally or by community, retrieve observed Reddit threads and selected comments, request independent review, inspect remaining capacity, and submit checked IDs. Native Reddit and X searches are available when the operator explicitly opts into verified prepaid Apify capacity.
- Retrieval reuses the Exa request and response format, the existing daily public-search counter, native search payloads, source normalization, freshness checks, and the Apify reservation and receipt ledger. The session deduplicates original platform identifiers. Private artifacts preserve eligible source records, trace events and published results separately from the bounded excerpts sent to the model.
- A separate call to the same fixed model evaluates small samples against the product brief. It classifies relevant audience intelligence separately from tool requests, feature requests and workflow problems. The backend verifies the source, author, 30-day freshness and exact supporting quote before returning a result. A comment must carry its own permalink and parent context. Indexed snippets are discovery leads.
- The session allows up to 420 seconds, 30 model requests and 40 tool calls by default. It validates arguments, caps payloads and retries, deduplicates search attempts, limits independent thread fetches to two concurrent requests, and keeps verified partial results on deadline or cancellation. The private OpenRouter ledger counts local attempts against 20 per minute and a conservative 50 per UTC day. Activity outside that ledger can reduce the actual account allowance.
- The default authorizes $0 in incremental cash spend. An optional native run checks the Apify account's $5 hard limit and available balance before dispatch, then reserves against the existing backend ledger and applies a per-actor maximum. An unsettled request retains its reservation. The experiment sends no Gemini requests and supplies neither a paid OpenRouter fallback nor any paid search plugin.

## Model and provider checks

| Check | Result |
| --- | --- |
| Default experiment model | `nvidia/nemotron-3.5-super-vl:free`. The public endpoint lists tools and tool choice, one million context tokens, up to 131,072 output tokens, text/image/video input, and $0 prompt and completion pricing. |
| Alternate catalogue entry | `nvidia/nemotron-3-ultra-550b-a55b:free`. The endpoint lists tools and tool choice, one million context tokens, up to 65,536 output tokens, text input and $0 prompt and completion pricing. |
| OpenRouter live function call | Passed. Jim’s dedicated $0-cap key authenticated. Super VL returned a valid Reddit search tool call for a neutral test prompt. OpenRouter reported 422 prompt tokens, 76 completion tokens and $0.00 for the probe. The key expires January 10, 2027. |
| Dahir Maalim Apify account | Created and authenticated a dedicated personal token. The limits API confirmed a $5 hard cap with nearly all of it available before the run. The new token replaced the previous token in the private local configuration. The local backend restarted and returned a healthy response. The token expires March 12, 2027. |
| Public Exa | One generic keyless transport check returned HTTP 200 and a nonempty response. It sent no benchmark inputs. |
| Public Reddit | The unauthenticated search check returned HTTP 403. The public RSS check returned HTTP 404. The live experiment used native Apify search for Reddit and X. |

[Super VL catalogue](https://openrouter.ai/nvidia/nemotron-3.5-super-vl%3Afree/) · [Ultra catalogue](https://openrouter.ai/nvidia/nemotron-3-ultra-550b-a55b%3Afree) · [OpenRouter free-tier limits](https://openrouter.ai/collections/free-models/) · [Apify account limits](https://docs.apify.com/api/v2/users-me-limits-get) · [Keyless Exa MCP](https://exa.ai/mcp)

## Verification

The backend suite passed 494 tests, including eleven tests for the experiment. The suite emitted one existing Starlette TestClient deprecation warning.

The scripted adaptation fixture made eight tool calls and ten model calls, including two independent reviews. It changed strategy after an unavailable Exa response and an empty community search. It followed an observed thread, received a rejection from review, changed the query and scope, and returned one fixture result with the original URL and exact quoted evidence. Additional fixtures cover malformed arguments, duplicate searches, unsupported URLs, stale posts, fabricated quotes, partial results at the model limit, cancellation on deadline, cross-session requests, Reddit comment context and prepaid reservation settlement. Those fixtures establish the execution contract.

| Run | Conversations | Research duration | Model/tool calls | Incremental cash |
| --- | ---: | ---: | --- | ---: |
| Scripted adaptation fixture | 1 fixture result | Local fixture execution | 10 scripted / 8 | $0 |
| Volume V2 on the frozen Outloud brief, empty cache, collection paused | 0 | 0.014 seconds | 0 / 0 | $0 |
| Live Outloud Conversations experiment | 1 of 15 | 256.349 seconds | 11 / 15 | $0 |

### Live findings

- The agent collected 29 unique, recent originals, with 6 from Reddit and 23 from X. It reviewed 6 and left 23 pending. The first result passed independent model review after 105.352 seconds. Manual review confirmed the post describes an indie developer’s own unsuccessful distribution effort. It qualifies as audience intelligence. [Original X post](https://x.com/marcdly_/status/2130376363475423685/)
- The Exa search observed links for seven subreddit names, including `SoloDevelopment`. The first native Reddit query sampled global results. After two initial X candidates failed review, the agent tried a scoped `SoloDevelopment` search, which returned zero, then shifted to X using launch, sales and first-user language. The next review produced the single qualified result. Across all tools, it observed 13 subreddit names and attempted one scoped subreddit search.
- The run attempted one Exa search, four Reddit searches and five X searches. One Reddit request timed out. An incomplete OpenRouter response stopped the run after 4 minutes 16 seconds, with 19 project model calls and 164 seconds still available. The run did not establish a market-supply ceiling. Afterward, a fixture verified one bounded recovery for a response explicitly marked truncated. The original live outcome stands.
- OpenRouter reported 96,213 prompt tokens and 18,247 completion tokens across 11 responses, with $0.00 inference cost. Apify had settled $0.06 and held one $0.10 reservation at shutdown. The follow-up read of the existing receipt settled total usage at $0.08 of prepaid allowance for Reddit and $0.00 for X. Outstanding reservations reached $0.00. Exa was keyless. The run had no media processing, paid inference or incremental cash charge. Sustainable production cost remains unmeasured.

### Volume V2 comparison

Volume V2 returned zero on the same frozen brief with an empty cache and live collection paused. That measures its cache-only entry point. A resource-matched live comparison remains open because its original semantic pipeline requires Gemini allowance verification under the zero-cash constraint. The December 10 Volume V2 projects returned 0, 1 and 0 Conversations on different briefs and budgets. [December 10 verification](volume-v2-sequential-verification-2026-12-10.md)

The original run and evidence are in `artifacts/agentic-outloud-conversations.json` and `artifacts/agentic-outloud-conversations-originals.json`. The probe is in `artifacts/agentic-openrouter-probe.json`.

## Rerun with early review

The rerun used the same frozen Outloud brief, free OpenRouter model, $1 Apify prepaid reservation cap, 30-request limit and seven-minute deadline. The new `--review-on-acquisition` switch sends every new batch of original candidates to independent review before the next search. The existing strategy-response recovery was enabled. Only review responses truncated during this run, so the strategy recovery was not triggered.

| Metric | Original run | Early-review rerun |
| --- | ---: | ---: |
| Qualified during the run | 1 of 15 | 0 of 15 |
| Unique eligible originals | 29 | 17 |
| Completed independent reviews | 6 | 12 |
| Left pending | 23 | 5 |
| Runtime | 4 minutes 16 seconds | 7 minutes |
| Model requests / tool calls | 11 / 15 | 26 / 22 |
| Prepaid Apify usage | $0.08 | $0.16 |
| OpenRouter charge / incremental cash | $0.00 / $0.00 | $0.00 / $0.00 |

The agent started its first review as soon as the first six originals arrived, at 1 minute 54 seconds. Two review responses truncated and one timed out. The agent eventually reviewed all six after retrying in smaller groups. It reviewed a second batch immediately and rejected all six as unrelated to Outloud’s customer problem. The deadline interrupted review of the last five. Nine native Reddit searches supplied all 17 originals, while one native X search returned zero. Direct Reddit retrieval returned HTTP 403. No Apify reservation was outstanding when the run stopped.

Manual review of the five pending originals found two clear audience-intelligence leads. One founder still struggled to acquire paying users after launching five products. Another was still trying to persuade customers to switch to a new tool and asked for advice. The other three were updates from the same developer about Apple Ads bids and campaign attribution. These observations are separate from the timed automated score. [First paying users](https://reddit.com/r/indiehackers/comments/1xulog4/i_shipped_5_products_in_about_9_months_getting/) · [Persuading users to switch](https://reddit.com/r/indiehackers/comments/1y5c7um/after_my_apps_made_20k_this_year_my_latest_app/)

The rerun and originals are in `artifacts/agentic-outloud-conversations-early-review.json` and `artifacts/agentic-outloud-conversations-early-review-originals.json`.

## Local entry points

From the backend repository, enter the new credentials privately. The prompt hides input and writes only to the local Outloud configuration.

```sh
.venv/bin/python scripts/research/verify-agentic.py --configure-credentials
```

Run one authenticated tool-call probe, then run the experiment on the frozen public brief.

```sh
.venv/bin/python scripts/research/verify-agentic.py --probe \
  --output artifacts/agentic-openrouter-probe.json
.venv/bin/python scripts/research/verify-agentic.py \
  --public-brief docs/agentic-outloud-public-brief.json \
  --output artifacts/agentic-outloud-conversations.json
```

Keep the experiment at Conversations. Earlier review doubled completed verdicts in the rerun, but the search produced fewer and less varied originals. Truncation of full review batches and late acquisition left relevant evidence without an automated verdict.
