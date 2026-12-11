# Outloud Conversations research diagnostics

December 11, 2026. These checks used the experimental Backend runner and the frozen Outloud brief. The provider controls used fixed diagnostic queries and zero model requests. A separate live agent run generated its own searches with Dahir Maalim’s OpenRouter account.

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

The structured keyless endpoint accepted a real publication-date constraint and domain filter. The runner now uses that endpoint for Reddit and X links. It validates platform, subreddit, and indexed date locally and derives community names from matching indexed posts. [Exa hosted MCP tools](https://docs.exa.ai/reference/exa-mcp)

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

Offline fixtures cover a meaningful first search, adapting after zero hits, selecting supported originals, verifying source evidence, and returning 100 distinct qualified fixture items.

The live comparison gave three configurations the same brief, an empty first search, and two synthetic previews when they tried a different search on Reddit. Each got up to four requests. Both Super configurations pivoted to Reddit and identified a promising preview and irrelevant control. Both initially exceeded the short triage reason field. Lightning repeated similar community searches and received no previews. The fixture measured early strategy behavior and latency. All three reached the request limit before submitting.

| Controller | Reasoning | Wall time | Requests | Valid search operations | Prompt / completion tokens | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Nemotron 3.5 Super | Off | 8.97 s | 4 | 6 | 11,743 / 752 | Pivoted and classified both previews. |
| Nemotron 3.5 Super | Low | 36.49 s | 4 | 10 | 12,551 / 3,226 | Pivoted and classified both previews. |
| Nemotron 3.5 Lightning | Off | 4.49 s | 4 | 3 | 9,038 / 244 | Repeated community phrasing and never tried a Reddit post search. |

Queries generated by Super included `where to find first customers indie app no users marketing Reddit` with reasoning off and `bootstrapped founder spending too much time manual marketing research social media` with low reasoning. The controlled comparison used zero external search requests and zero model credit. Keep concise Super for strategy until a broader live comparison supports a change.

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

The updated judge explicitly recognizes concrete, unresolved acquisition or switching problems as potentially relevant audience intelligence when the product can help the author research options. It requires firsthand supporting evidence and rejects generic advice.

The fresh audit on Dahir’s account completed 11 of 12 decisions. It correctly accepted three and rejected five, with one false negative, zero false positives, and one incomplete promotional example. Both ambiguous excerpts received decisions and remain outside the accuracy comparison. It accepted the switching example and correctly rejected the generic distribution opinion. It again missed the zero-sales-inquiries example. All three accepted quotes matched the originals exactly and supported the reported problem. Three batches took 3.39, 5.26, and 2.25 seconds and used 8,472 prompt and 1,051 completion tokens at $0 model cost. The test runner’s `--evaluate-sample` input gives the labels only to the audit scorer.

## Live agent-led discovery

The runner used the frozen brief with no seeded URLs, communities, queries, or accepted results. The first action was Exa search at 2.50 seconds. Its query was `indie developer marketing research Reddit finding customers where they talk`. It later investigated first-customer acquisition, where target users spend time, manual audience research, and promotional-content research. The agent searched r/indiedev, r/buildinpublic, and r/SoloDevelopment after observing them among 16 discovered communities. The live agent selected Reddit for every search. X search capability therefore remains measured by the independent provider controls only.

| Discovery stage | Observed result |
| --- | ---: |
| Exa requests | 22 |
| Raw search rows | 132 |
| Distinct links / assessed | 86 / 86 |
| Marked promising / irrelevant by the controller | 54 / 32 |
| Marked uncertain / other-section | 0 / 0 |
| Agent-ranked originals selected for separate retrieval | 32 |
| Strategy requests during discovery / shortlist | 22 / 1 |
| Discovery wall time | 207.65 s |

The discovery run reached the 22-request limit. Two attempts were refused as duplicate searches before contacting Exa. Three triage calls needed correction due to long reasons or too many decisions. The controller’s provisional precision was 54 of 86, or 62.8%. Manual inspection found promotional, advice, resolved, and adjacent game-development leads among those 54. The provisional rate therefore measures what the controller marked, with true relevance deferred to original verification and manual review. The run used 252,626 input and 8,908 output tokens at $0 model cost. The follow-up patch makes triage reasons optional, bounds previews in the next request, reports provisional results per community, and counts explicitly scoped Exa searches in the trace.

## Allowance, cost, and remaining benchmarks

- Apify reported about $4.6079 remaining on the existing $5 allowance before the controls, with no active actor runs or outstanding local reservations. The six approved operations reserved at most $0.51 gross. Settled charges were $0.083, with $0 outstanding and $0 in new cash expenditure. Four Reddit search controls used $0.080, Reddit direct used $0, and X direct used $0.003. The $0.427 unused portion of the six-probe reservation is separate from the account balance.
- Exa used ten free hosted calls across the basic and structured controls, compatibility check, and X recheck. This checkpoint made zero strategy and zero evaluation requests and used zero model tokens. Cost per qualified Conversation is undefined because zero new Conversations were qualified.
- The initial preflight checked the existing key and its exhausted local allowance. The follow-up verified Dahir Maalim Hassan’s signed-in account in the named Chrome profile and configured the approved dedicated one-day key with a $0 credit limit in the private local settings. The initial transfer was empty, so its unused key was disabled and replaced with equivalent settings. Dahir’s read-only preflight reported 50 locally available daily requests and the free tool-calling probe succeeded. The provider key response does not expose a daily remaining-request count. The runner pins a free model, sets maximum provider prices to zero and disables fallback. [OpenRouter terms](https://openrouter.ai/terms) · [Free-model limits](https://openrouter.ai/collections/free-models/)
- Dedicated X developer access and direct provider retrieval remain separate from normal X registration. The available Raven route returned zero rows in this direct probe. [X signup](https://help.x.com/en/using-x/create-x-account) · [X API pricing](https://docs.x.com/x-api/getting-started/pricing)
- The public Reddit endpoint returned HTTP 403 for the same original that Apify retrieved successfully. Stage D used a separately authorized $0.80 gross prepaid cap. Its $0.12 in settled charges bring total settled Apify charges across the two diagnostic allowances to $0.203, with $0 outstanding and $0 new cash expenditure. The final read-only account check showed about $4.2627 remaining on Apify's $5 account cap.

## Selective original retrieval and qualification

The controller ranked 32 of its promising indexed Reddit leads for verification in one free request. The selection took 5.28 seconds and used 8,920 input and 492 output tokens. Eight Apify batches attempted four originals each. Thirty-two selected URLs yielded 28 raw rows and 27 exact, fresh, eligible originals. One batch timed out, leaving four originals unresolved. The remaining missing original had an explicit deleted or removed marker in the dataset. No stale originals or wrong IDs were counted as eligible.

| Qualification measure | Result |
| --- | ---: |
| Exact, eligible originals / selected | 27 / 32 (84.4%) |
| Completed evaluations / submitted | 22 / 27 (81.5%) |
| Model accepted / rejected / incomplete | 8 / 14 / 5 |
| Manual confirmation among delivered accepts | 5 / 8 (62.5%) |
| Supported originals with incomplete verdicts | 5 |
| Retrieval and review wall time | 165.85 s |
| Time to first / fifth model acceptance in this phase | 7.73 s / 91.87 s |
| Settled acquisition cost per model acceptance | $0.015 |
| Settled acquisition cost per manually confirmed delivery | $0.024 |

The five confirmations cover discovering problems worth solving, finding the first hundred users, reaching users without relying on on-camera promotion, balancing development with distribution work, and searching manually for suitable creators. The last two came from indie game developers and described marketing workflows directly supported by the brief. The five are audience intelligence. [Problem research](https://reddit.com/r/buildinpublic/comments/1yhaakj/how_do_you_guys_find_problems_searching_for_a/) · [First hundred users](https://reddit.com/r/buildinpublic/comments/1ydhx5p/why_does_building_the_actual_product_feel_10x/) · [Mobile app distribution](https://reddit.com/r/EntrepreneurRideAlong/comments/1xyw3sj/i_love_building_apps_but_im_terrible_at_marketing/) · [Development and marketing workload](https://reddit.com/r/SoloDevelopment/comments/1ydsv0m/anyone_else_finding_marketing_harder_than/) · [Finding creators](https://reddit.com/r/SoloDevelopment/comments/1y3bgqn/is_my_6k_plan_for_getting_my_solo_game_in_front/)

Three acceptances failed the manual audit. One was a branding professional’s survey, one used a fragment of general commentary as evidence, and one cited genre competition as the reason for low sales. The evaluator also failed to finish five supported originals. Three had invalid supporting quotes and two lacked valid verdicts even after retries. These five were reviewed in the audit and were excluded from delivered coverage. [Finance app acquisition](https://reddit.com/r/SoloDevelopment/comments/1ygg32t/launched_a_finance_app_4_weeks_ago_marketing_is/) · [Desktop app reach and sales](https://reddit.com/r/IndieDev/comments/1y4an5e/my_project_got_23_million_reddit_views_my_steam/) · [Early iOS downloads](https://reddit.com/r/buildinpublic/comments/1yfaxhl/hit_12_organic_downloads_on_my_solo_ios_focus_app/) · [Launch without paying customers](https://reddit.com/r/startups/comments/1ygtc7o/we_launched_no_one_came_no_one_cared_i_will_not/) · [Channels without traction](https://reddit.com/r/SoloDevelopment/comments/1yhp7do/three_things_nobody_warned_me_about_as_a_solo_dev/)

The worker preserved one possible competitor. Manual review found a second product for later verification. No additional Competitors or For You acquisition ran. [Octosift original](https://reddit.com/r/buildinpublic/comments/1y0fpxz/i_made_an_opensource_reddit_monitoring_tool_that/) · [TractionBooster original](https://reddit.com/r/buildinpublic/comments/1yi6zes/i_checked_378_small_startups_against_reddit_9_in/)

## Capability and latency conclusion

Discovery, selection, and selective qualification took 378.78 seconds of active phase time across separate runs. The phases demonstrated independent search and verified delivery, with five manually confirmed Conversations and a ten-Conversation deficit. The 420-second product benchmark requires an uninterrupted cold-start run with at least 15 verified qualified Conversations. That benchmark is still unproven.

Qualification used 11 free requests, including four retry batches, with 28,047 input and 2,979 output tokens. Across the account probe, three controlled comparisons, balanced evaluator audit, discovery, shortlist, and qualification, Dahir's run consumed 50 free requests and used 331,946 input and 17,746 output tokens. Model cost was $0. The local daily allowance is now exhausted. The latest patch also clarifies firsthand evidence and complete supporting quotes, and distinguishes missing, removed, mismatched, and ineligible originals in future traces. Those last changes have offline regression coverage and still need live validation.
