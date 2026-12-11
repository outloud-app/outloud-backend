# Outloud Conversations research diagnostics

December 11, 2026. These checks used the experimental Backend runner and the frozen Outloud brief. Live provider controls used fixed diagnostic queries and zero model requests. The separate evaluator audit used saved decisions and originals. The live agent-led discovery, qualification, and timing benchmarks remain pending.

## Native Reddit query and sort

Four historical Apify runs received the intended queries and returned the off-topic rows in their raw datasets. Their logs all reported that the date-range filter forced searches to sort by `new`. This also happened in the two historical scoped runs whose payloads requested `relevance`. The actor documents that `postedAfter` forces `new` and overrides `searchTime`. The provider had already returned the mismatch before Backend normalization. [Actor input schema](https://apify.com/harshmaur/reddit-scraper/input-schema)

| Control | Scope and actor options | Run | Wall time | Raw rows | Manual assessment |
| --- | --- | --- | ---: | ---: | --- |
| `first customers indie app` | Global, `new`, `postedAfter: 30 days` | `9klsyjZ1tRh94akcQ` | 33.03 s | 0 | Actor timed out. |
| `first customers indie app` | Global, `relevance`, `month` | `MCeutbFbpL7Yw7ji5` | 24.20 s | 4 | All four matched the topic. Three described a plausible current acquisition problem. The fourth described a resolved milestone. |
| `repair leaking kitchen tap` | Global, `relevance`, `month` | `oPQOjoGgcYvw2avWU` | 33.01 s | 4 | All four matched plumbing. Zero post IDs overlapped the acquisition query. |
| `first paying customers` | r/indiehackers, `relevance`, `month` | `4guryMbSwB0qxT0Fx` | 28.54 s | 4 | All four honored scope. One had clear unresolved acquisition friction. The others covered milestones or paid ad management. |

All 12 returned rows were distinct and manually reviewed. The two relevance-ranked software queries produced four promising rows across eight returned originals (50% provisionally useful). The global relevance query demonstrated query discrimination against the unrelated control. The timed-out newest-first control gives no same-query precision estimate, and the scoped query changed both wording and scope. The experimental adapter now requests `relevance` and `month` without the conflicting date fields. Backend independently checks original dates against the 30-day window. Volume V2 keeps its existing request format.

## Independent semantic search

The basic keyless Exa control produced 24 indexed result blocks. Thirteen distinct platform- and scope-matching Reddit URLs remained. Every retained result with an indexed date hint was older than the 30-day window. The basic X query relaxed its site filter and the returned off-platform links were discarded.

The structured keyless endpoint accepted a real publication-date constraint and domain filter. The runner now uses that endpoint for Reddit and X links. It also validates platform, subreddit, and indexed date locally. Community-directory search continues to use the basic route. [Exa hosted MCP tools](https://docs.exa.ai/reference/exa-mcp)

| Executed structured query | Scope | Returned / distinct | Wall time |
| --- | --- | ---: | ---: |
| I launched my own indie software app but still have no paying customers. What did you try to get your first users? | Reddit | 6 / 6 | 12.25 s |
| Independent software developer describes their own unsuccessful efforts to market a side project and asks where to reach likely users | Reddit | 6 / 6 | 11.52 s |
| `site:reddit.com/r/indiehackers` Solo software founder cannot work out where people who need the app spend time or where to post about it | r/indiehackers | 1 / 1 | 7.20 s |
| Indie app builder describing an unresolved problem deciding what promotional content to create about their own app | X | 0 / 0 | 1.10 s on initial probe |

Manual review of all 13 dated Reddit excerpts found three strong leads, two uncertain, and eight unsuitable for Conversations. The strong leads described an app with no users, a firsthand distribution obstacle, and a founder who tried multiple acquisition routes without traction. All three require fresh original retrieval and assessment. The structured scoped result was promotional. The X query produced a valid empty response on an independent recheck. Its shape initially triggered a parsing error. The parser now treats that specific empty response shape as zero hits and still reports unknown shapes as provider errors. [No users](https://reddit.com/r/SideProject/comments/1yhk5y4/i_spent_months_building_an_app_its_been_live_for/) · [Distribution obstacle](https://reddit.com/r/AppBusiness/comments/1ygaama/i_shared_my_indie_app_on_reddit_and_someone_gave/) · [No traction after multiple attempts](https://reddit.com/r/SaaS/comments/1xyij11/im_done/)

## Direct original retrieval

| Route | Requested post | Result | Wall time |
| --- | --- | --- | ---: |
| Apify Reddit | `1xulog4` | Exact ID, author, publication timestamp and original text returned. This confirmed one unique original inside the freshness window. | 4.77 s |
| Apify Raven X | `2130376363475423685` | Actor succeeded, but the raw dataset contained zero rows. The log recorded one detail request and zero results. The X post's current accessibility and the underlying reason remain undetermined. | 19.17 s |

Retrieval success was one of two, or one of one for Reddit and zero of one for X. This was a diagnostic on previously observed URLs. No new native X search was run. No original was sent to a new semantic evaluator during the provider controls. These checks delivered zero new qualified Conversations. [Requested Reddit original](https://reddit.com/r/indiehackers/comments/1xulog4/i_shipped_5_products_in_about_9_months_getting/) · [Requested X original](https://x.com/marcdly_/status/2130376363475423685/)

## Controller changes and verification

The controller can search immediately with the full brief and annotate a search with an optional purpose. It can run independent searches concurrently in pairs. It can choose an observed indexed original in the retrieval call, including uncertain leads when the available evidence justifies looking, or triage a batch separately. The automatic worker evaluates verified originals once under normal operation. Objective identity, date, author, deduplication, and exact supporting quote checks remain in the Backend. The concurrent worker can still retry an incomplete verdict.

Offline fixtures cover a meaningful first search, adapting after zero hits, selecting supported originals, verifying source evidence, and returning 100 distinct qualified fixture items. The runner supports concise and low-reasoning strategy settings with concise verdict calls. Those settings still need a live comparison.

## Balanced evaluator audit

Twelve saved originals were deliberately selected from earlier live runs and recovery logs. The sample includes direct and indirect acquisition problems, advice, promotion, unrelated posts, and ambiguous excerpts. Row IDs refer to the [previous acquisition audit](agentic-intent-acquisition-audit-2026-12-11.md).

| ID | Saved evidence | Manual label | Earlier model decision |
| --- | --- | --- | --- |
| A07 | New launch with zero sales inquiries | Indirect Conversation | Rejected, false negative |
| A16 | 23 TikTok slideshows and no downloads, with a first-user question | Conversation | Accepted |
| B13 | Founder is struggling to persuade customers to switch and asks for advice | Indirect Conversation | Rejected, false negative |
| B17 | Five product launches, failed channels, and continuing difficulty finding first buyers | Conversation | Accepted in recovery |
| A17 | Generic growth-strategy tier list | Advice | Rejected in recovery |
| A19 | General opinion about Mac app distribution | Advice | Accepted in recovery, false positive |
| A04 | Folklore roleplay simulation pitch | Unrelated promotion | Rejected in recovery |
| B03 | Promotion for a growth-idea tool | Promotion with possible Competitors overlap | Rejected for Conversations |
| B07 | Equity demerger mechanics | Unrelated | Rejected |
| B11 | Android children's bedtime app giveaway | Unrelated promotion | Rejected |
| A09 | Incomplete introduction of a marketing service | Ambiguous | Rejected in recovery |
| A25 | Incomplete description of someone else's falling downloads | Ambiguous | Rejected in recovery |

Against the ten determinate manual labels, the historical evaluator had two correct accepts, five correct rejects, two false negatives, and one false positive. All twelve reached a recorded decision by the end of recovery. The two ambiguous items were excluded from accuracy counts. All three acceptances quoted the saved text exactly, including the false positive. The two true positives had supporting quotes for firsthand acquisition friction. Prior recovery batches that advanced the sample took 1.90–11.71 seconds each and consumed one model request each. Some batches included other originals. The earlier live traces lack per-call timing, so no comparable end-to-end sample latency or isolated request total can be computed. This deliberately selected sample includes known errors and provides no independent generalization measurement.

The updated judge explicitly recognizes concrete, unresolved acquisition or switching problems as potentially relevant audience intelligence when the product can help the author research options. It requires firsthand supporting evidence and rejects generic advice. The revised judge still needs a fresh live run on the sample.

## Allowance, cost, and remaining benchmarks

- Apify reported about $4.6079 remaining on the existing $5 allowance before the controls, with no active actor runs or outstanding local reservations. The six approved operations reserved at most $0.51 gross. Settled charges were $0.083, with $0 outstanding and $0 in new cash expenditure. Four Reddit search controls used $0.080, Reddit direct used $0, and X direct used $0.003. The $0.427 unused portion of the six-probe reservation is separate from the account balance.
- Exa used ten free hosted calls across the basic and structured controls, compatibility check, and X recheck. This checkpoint made zero strategy and zero evaluation requests and used zero model tokens. Cost per qualified Conversation is undefined because zero new Conversations were qualified.
- OpenRouter read-only preflight authenticated the existing account and confirmed that the pinned free Nemotron model exposes zero-price tool calling. The local daily ledger had zero requests remaining. The provider key response did not expose a daily remaining-request count. The proposed second personal account was not used to extend the allowance. [OpenRouter terms](https://openrouter.ai/terms) · [Free-model limits](https://openrouter.ai/collections/free-models/)
- Dedicated X developer access and direct provider retrieval remain separate from normal X registration. The available Raven route returned zero rows in this direct probe. [X signup](https://help.x.com/en/using-x/create-x-account) · [X API pricing](https://docs.x.com/x-api/getting-started/pricing)
- The next live measurements require a permitted free inference allowance. Stage C needs independent discovery toward 30 promising leads. Stage D requires approval for any further metered retrieval and measures qualification toward 15 genuine Conversations. Stage E measures a bounded capability run and separately tests the 420-second product target. This checkpoint establishes provider and controller behavior only at the measured stages.
