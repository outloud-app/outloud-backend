# Outloud Conversations V2 remediation checkpoint

## Decision

The saved-corpus diagnostic finished, and the repaired backend passed offline verification. Live acquisition remains gated on owner approval and sufficient free model capacity. The work is local on `develop`, based on GitHub commit `e7aa18c`. The production Volume V2 entry point, macOS client, website, billing and scheduled jobs remain unchanged.

## Saved evidence and model comparison

All five local artifacts listed in the expert report were present. The two runs contain 46 distinct originals across platform IDs, with 18 previously completed decisions and 28 pending. Each pending record still met the 30-day freshness requirement at recovery. The previous reports and timed outcomes remain intact. [Original experimental checkpoint](agentic-research-checkpoint-2026-12-11.md)

| Measurement | First timed run | Early-review timed run | Saved-corpus recovery |
| --- | ---: | ---: | ---: |
| Automated qualified results | 1 | 0 | 2 additional |
| Eligible originals | 29 | 17 | 28 pending from the combined corpus |
| Completed decisions | 6 | 12 | 28 |
| Pending at stop | 23 | 5 | 0 |
| Model requests | 11 | 26 | 9 |
| Prepaid social acquisition | $0.08 | $0.16 | $0.00 |
| New cash expenditure | $0.00 | $0.00 | $0.00 |

The recovery model accepted an indie developer’s account of still struggling to acquire paying users despite shipping five products. Manual review confirmed firsthand, unresolved acquisition friction. The model also accepted an X post offering a general opinion on distribution and encouraging developers to spend time reaching users. Manual review flagged that post as a false positive because it did not establish a concrete experience or observation from the author. The automated count remains two. I clarified the reviewer’s firsthand-evidence instruction after this check. [Confirmed Reddit original](https://reddit.com/r/indiehackers/comments/1xulog4/i_shipped_5_products_in_about_9_months_getting/) · [X false positive](https://x.com/hpx1107/status/2131014999782940768/)

Two candidates were sent in the first comparison batch and four in the second. Each model received the same public brief, saved evidence, output schema, disabled-reasoning configuration and 2,200-token ceiling. Super VL’s six rejections were consistent with a manual check of that small comparison sample. The sample contains no manually confirmed positive, so it measures completion and rejection agreement. Lightning’s malformed or missing decisions leave its semantic accuracy unmeasured.

| Free evaluation model | Completed verdicts | Qualified | Total response time | Input / output tokens |
| --- | ---: | ---: | ---: | ---: |
| `nvidia/nemotron-3.5-super-vl:free` | 6/6 | 0 | 3.88 s | 4,091 / 463 |
| `nvidia/nemotron-3.5-lightning:free` | 0/6 | 0 | 8.16 s | 4,093 / 1,045 |

Super VL remained the evaluation model for the remaining batches. The nine recovery responses used 21,908 input and 3,024 output tokens and took 33.00 seconds in aggregate. One five-candidate batch completed four decisions, which were preserved. The outstanding ID was included in the final three-candidate request. Both models passed catalogue checks for exact free IDs and function-call parameters. Nemotron Ultra was checked in the catalogue without spending a completion request. The recovery artifact records the original results and individual decisions in `artifacts/agentic-v2-saved-corpus.json`.

## Confirmed causes and corrections

| Finding and evidence | Correction |
| --- | --- |
| Exa produced indexed links, while direct Reddit requests returned HTTP 403 and the experiment had no direct X tool. | Exa now returns individually attributable unverified leads with available title, date, publisher, text and rank. The agent can submit observed Reddit and X permalinks to bounded Apify actors and match the returned platform IDs. |
| Native acquisition stopped at six rows. The rerun exhausted its $1 gross reservation budget despite only $0.16 in receipts. | Searches can request a preview or expand a productive query up to the supported depth. The ledger now permits unused capacity to be reused after confirmed settlement and retains ambiguous reservations. Gross reservations, live exposure and settled charges are reported separately. |
| The first run left 23 decisions pending after a strategy failure. The early-review rerun blocked acquisition on each verdict batch and left five pending at the deadline. | One bounded in-process evaluator runs alongside the controller and independent acquisition. Backpressure, actual review latency and the pending workload reserve qualification capacity. The worker can drain pending evaluations inside the original deadline after a controller failure. |
| The 22-second tool timeout could cancel a 35-second evaluation. Actor startup, polling and dataset reads shared nearly the same limit as the external actor execution. | Review requests use the model timeout without the shorter search wrapper. Native calls use bounded phases and a 32-second actor execution cap. Run IDs remain in the ledger and a bounded, read-only receipt check runs after benchmark output is determined. |
| Two six-candidate reviews truncated and another timed out. A missing verdict invalidated an otherwise useful response, and rejected IDs offered little feedback. | Parsed verdicts are accepted independently. Unsupported quotes and missing IDs remain pending, smaller retry batches can use more original evidence, and semantic rejection reasons are returned by category. The parser never reconstructs a truncated response. |
| Strategy requests replayed growing raw excerpts and tool history. The first run used 96,213 input tokens across 11 mixed model requests. | The controller now rebuilds requests from bounded source references, search outcomes, review feedback and resource state. A fixture confirms that old excerpts and raw records stay out of strategy requests. Actual per-strategy usage, context size and latency will be measured during the approved live run. Saved-corpus token usage measures evaluation only. |

## Provider capability and limits

| Route | Established | Still to verify |
| --- | --- | --- |
| Keyless Exa | The hosted `tools/list` endpoint returned HTTP 200 and advertised query, objective and result count. Structured discovery and per-candidate provenance passed fixtures. | Live semantic discovery followed by an authorized original fetch. |
| Harshmaur Reddit | Published schema supports direct URL lists, scoped search, recent community samples and limited per-post comments. Actor metadata was readable with the configured account. Fixtures matched roots, retained individual failures and verified comment author, permalink, date and parent context. | First live direct-root retrieval, and whether the actor returns sufficient contextual comments for this workload. Keyword comment search is documented but deferred because parent evidence still needs verification. |
| Raven X | Published `postDetail` supports original post URLs with optional replies. Actor metadata was readable with the configured account. Fixtures matched the requested ID and retained bounded replies with parent evidence. Existing health storage informs keyword search fallback. | Live original and reply retrieval. Historical upstream pool failures remain relevant. |
| API Dojo X | Published Free-plan documentation describes a ten-item cap and five actor runs per month. The adapter exposes the ten-item cap and observes provider failures. | Actual remaining actor runs for this billing cycle. Existing runs do not establish current availability. |

The approved actor adapters expose no verified resumable cursor for these operations. Expansion therefore reuses a productive query with a larger supported depth and deduplicates the results. The agent can also browse recent threads in already observed communities. The public Reddit HTTP 403 stays an unavailable path after detection. An indexed excerpt is never sufficient for qualification. [Harshmaur Reddit schema](https://apify.com/harshmaur/reddit-scraper/input-schema) · [Raven X schema](https://apify.com/pro100chok/x-twitter-all-in-one-scraper/input-schema) · [API Dojo Free-plan limits](https://apify.com/apidojo/twitter-scraper-lite) · [Hosted Exa](https://exa.ai/docs/get-started/exa-mcp)

## Code and tests

- `research/agentic_providers.py` reuses native search payloads and normalization, existing X health storage, Exa’s public-search counter, and the Apify reservation and receipt ledger.
- `research/agentic_research.py` adds bounded concurrent review, partial verdicts, compact controller state, structured stopping reasons, milestone timing, phase-specific timeouts, provenance and per-operation funnel data. It reuses the existing 30-day freshness and spam rules.
- `research/agentic_recovery.py` and `scripts/research/verify-agentic.py` provide saved-corpus recovery, separate optional free evaluator configuration and reconciliation after the measured session.
- `research/test_agentic_research.py` covers the discovery-to-original-to-verdict path, scope and identity checking, 6-to-20 expansion, concurrent review, backpressure and capacity reservation, partial decisions, smaller retries, context bounds, concurrent spend and cancellation settlement. The offline integration fixture acquired 16 distinct originals and delivered 15. It measures the execution contract under synthetic inputs.

The complete backend suite passed 505 tests, with one Starlette TestClient deprecation warning. No social actor started during the remediation or recovery.

## Live verification gate

The account showed approximately $4.61 of unused Apify Free-plan capacity, zero active actor jobs and zero unresolved experimental reservations. The local Exa ledger showed 2 of 80 keyless searches used for the UTC day. Exa’s external remaining quota was not reported. The OpenRouter ledger had 3 of its conservative 50 daily free attempts remaining after the recovery. OpenRouter did not report an exact remaining account request count. Available balance is separate from authorization to start this next run.

After approval and verification of a sufficient free request window, first probe one Reddit original and one X original through the approved actors, with separately reported reservation ceilings and actual receipts. Then run one fresh seven-minute benchmark against the frozen public brief. Use independently discovered inputs, the same 30-day requirement and an explicitly approved prepaid cap. Record milestone times at 1, 5, 10 and 15 qualified results, snapshots at 3, 5 and 7 minutes, and the full evidence and spending funnel. Preserve the negative outcomes of both previous timed runs.

A resource-matched Volume V2 comparison remains unavailable until its Gemini evaluation allowance and equivalent collection conditions can be confirmed. The empty-cache result provides no acquisition comparison. An extended diagnostic and independent holdouts require separate approval after this checkpoint.
