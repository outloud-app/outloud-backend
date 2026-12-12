# Competitors root-cause repair and focused validation

The Backend and macOS remote develop heads matched the reviewed starting commits 0965f9299957df48527652f73564d8298db6d0e6 and e351ef0caa167a5e77c53cb0ec34defdcb822427. The existing MacroFactor onboarding and publisher metadata supplied the product context. Only the Competitors worker and shared ranking ran in these two validations.

[Original publications and display order](agentic-competitors-evidence-2026-12-12.md) · [Separate usefulness audit](agentic-competitors-usefulness-2026-12-12.md) · [Empty competitor brief](agentic-macrofactor-desktop-brief-2026-12-12.json) · [Supplied competitor brief](agentic-competitors-supplied-brief-2026-12-12.json) · [Publisher metadata](agentic-macrofactor-publisher-metadata-2026-12-12.json)

## Root causes and repair

Tally found 41 distinct candidate URLs and delivered zero competitor publications. MacroFactor found 96 raw website rows and 57 distinct URLs. It advanced one product, Foodnoms, to a publisher lookup that the shared ledger rejected. The worker never invoked its existing named-product resolver. Directory and roundup handling, a predominantly website-first workflow, and an Instagram/TikTok-only publisher schema constrained progress. The legacy fill path uses production evaluation and older X routing, so it stayed separate.

The experimental path now treats websites, editorial pages, social publication leads and publisher accounts as evidence of different kinds. It prioritizes supplied names and URLs, maintains their outcomes, resolves known names from observed evidence, and supports content-first affiliation when an original claim is corroborated independently. Original delivery requires a linked product and publisher. For personal or affiliate accounts, the publication itself also needs concrete product and marketing evidence. Available ranking scores sort eligible originals without hiding them.

Competitors can acquire X, Reddit, Instagram Reels and TikTok videos. X uses the validated Memo23 Apify Actor. Reddit uses the existing bounded actor and original retrieval, with author-specific keyword search where appropriate. Visual collection uses the existing Instagram and TikTok routes. Matching publisher and product evidence lets a previously acquired original support Competitors without a second lookup. The audit below distinguishes all live coverage from supported paths exercised offline.

## Outcomes

| Scenario | Verified originals | Useful | Ranked | First original (s) | First useful (s) | End to end (s) | Model calls | Settled spend |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A — autonomous recovery | 17 | 11 | 15 | 74.154 | 74.154 | 249.401 | 12 | $0.1313 |
| B — supplied and autonomous | 58 | 33 | 34 | 9.986 | 9.986 | 177.797 | 12 | $0.1407 |

The union contains **63 distinct originals** and **36 independently useful publications**. Duplicate originals across scenarios are counted once. First-result times are measured from research start. End-to-end time includes metadata, setup and reconciliation.

## A — autonomous recovery

Recovered context contained 57 website leads and 43 saved originals. Research ran for 244.782 seconds, the worker completed at 244.779 seconds and stopped with no_strategy_progress. 14 repeats were blocked. 0 distinct originals were reused. Strategy used 93520 input and 2951 output tokens. Ranking used 3 calls, 7476 input tokens, 1334 output tokens and 15.628 seconds of batch latency. Exa submitted 8 hosted calls.

All 17 originals were newly collected. Saved MacroFactor evidence supplied leads but contributed no attributable original to this run. The NutriScan X dataset eventually had 12 items and settled after the caller timed out. Those rows did not enter the publication registry. Foodnoms profile search returned no verified account, Nutrola collection yielded no eligible originals, and Pensum had no collection in this run.

Both strategy and ranking used `nvidia/nemotron-3.5-super-vl:free`. Trace recorded 28 tool operations. Source metadata extraction took 1.465 seconds.

| Target | Origin | Official website | Discovery evidence | Relationship | Publishers | Status | Investigated live | Raw Actor rows | Verified originals | Useful | Settled Apify | Failed routes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Foodnoms \| Simple Food & Nutrition Tracker App | Autonomous | [Product](https://foodnoms.com/) | [Lead](https://foodnoms.com/) | direct | — | resolved | Instagram | 5 | 0 | 0 | $0.0135 | — |
| Carbon Diet Coach \| Macro Coaching App That Adjusts Weekly | Autonomous | [Product](https://www.joincarbon.com/) | [Lead](https://www.joincarbon.com/) | direct | Instagram @carbondietcoach (brand), Instagram @biolayne (affiliate), X @biolayne (affiliate), X @carbondietcoach (brand), TikTok @carbondietcoach (brand) | collected | X | 12 | 12 | 8 | $0.0148 | — |
| MacroFactor Alternatives 2026: 6 Apps Compared \| Trainera | Autonomous | [Product](https://trainera.fit/) | [Lead](https://trainera.fit/blogs/macrofactor-alternatives) | substitute | Instagram @trainera.fit (affiliate), TikTok @trainera.fit (affiliate), X @trainerafit (affiliate) | collected | X, Instagram | 17 | 4 | 2 | $0.0238 | — |
| NutriScan App - Calories & Diet Plan | Autonomous | [Product](https://nutriscan.app/) | [Lead](https://nutriscan.app/blog/posts/best-macrofactor-alternatives-2026-8496c272f2) | substitute | X @nutriscanapp (affiliate), Instagram @nutriscan.app (affiliate) | collected | X, Instagram | 24 | 1 | 1 | $0.0420 | — |
| Nutrola - AI-Powered Calorie Counter & Nutrition Tracker | Autonomous | [Product](https://nutrola.app/en) | [Lead](https://nutrola.app/en/blog/best-macrofactor-alternatives-2026) | substitute | Instagram @nutrola.app (affiliate), TikTok @nutrola.app (affiliate), X @nutrola (brand) | publisher-discovered | X, Instagram | 12 | 0 | 0 | $0.0372 | — |
| Pensum: A serious macro tracker, no ads | Autonomous | [Product](https://pensumapp.com/) | [Lead](https://pensumapp.com/) | direct | — | resolved | — | 0 | 0 | 0 | $0.0000 | — |

Raw Actor rows include publisher-profile lookups. The following tables identify which operations retrieved posts.

| Trace | Operation | Query or target | Purpose | Raw | Added or returned | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | search_products | MacroFactor alternatives macro tracking apps 2026 | Find comparable macro tracking products and substitutes | 12 | 0 | — |
| 2 | search_products | Carbon Diet Coach RP Diet Coach Cronometer MyNetDiary macro tracker | Identify official product sites for named competitors | 12 | 10 | — |
| 3 | verify_competitor | https://foodnoms.com/ | Verify Foodnoms as a MacroFactor alternative macro tracking app | — | 1 | — |
| 4 | find_publisher | Foodnoms | — | 5 | 0 | — |
| 5 | verify_competitor | https://www.joincarbon.com/ | Verify Carbon Diet Coach as a MacroFactor alternative macro tracking app | — | 1 | — |
| 6 | publisher_posts | biolayne | Verify Carbon Diet Coach as a MacroFactor alternative macro tracking app | 0 | 0 | — |
| 7 | publisher_posts | carbondietcoach | Verify Carbon Diet Coach as a MacroFactor alternative macro tracking app | 12 | 12 | — |
| 8 | verify_competitor | https://www.arrowfitnessapp.com/journal/best-macrofactor-alternatives | Verify Arrow Fitness app as a MacroFactor alternative from roundup article | — | — | product_name_not_supported_by_site |
| 9 | verify_competitor | https://trainera.fit/blogs/macrofactor-alternatives | Verify Trainera as a MacroFactor alternative from roundup article | — | 1 | — |
| 10 | publisher_posts | trainerafit | Verify Trainera as a MacroFactor alternative from roundup article | 12 | 3 | — |
| 11 | publisher_posts | trainera.fit | Verify Trainera as a MacroFactor alternative from roundup article | 5 | 1 | — |
| 12 | verify_competitor | https://nutriscan.app/blog/posts/best-macrofactor-alternatives-2026-8496c272f2 | Verify NutriScan as a MacroFactor alternative from roundup article | — | 1 | — |
| 13 | verify_competitor | https://nutriscan.app/ | Verify NutriScan as a MacroFactor alternative from roundup article | — | 1 | — |
| 14 | publisher_posts | nutriscanapp | Verify NutriScan as a MacroFactor alternative from roundup article | — | — | ReadTimeout |
| 15 | publisher_posts | nutriscan.app | Verify NutriScan as a MacroFactor alternative from roundup article | 12 | 1 | — |
| 16 | verify_competitor | https://www.hootfitness.com/blog/9-best-macrofactor-alternatives-for-smarter-simpler-nutrition-tracking | Verify Hoot Fitness as a MacroFactor alternative from roundup article | — | — | discovery_source_resolve_the_named_product |
| 17 | verify_competitor | https://nutrola.app/en/blog/best-macrofactor-alternatives-2026 | Verify Nutrola as a MacroFactor alternative from roundup article | — | 1 | — |
| 18 | verify_competitor | https://nutrola.app/en | Verify Nutrola as a MacroFactor alternative from roundup article | — | 1 | — |
| 19 | publisher_posts | nutrola | Verify Nutrola as a MacroFactor alternative from roundup article | 0 | 0 | — |
| 20 | publisher_posts | nutrola.app | Verify Nutrola as a MacroFactor alternative from roundup article | 12 | 0 | — |
| 21 | verify_competitor | https://fitia.app/learn/article/best-macrofactor-alternatives-2026/ | Verify Fitia as a MacroFactor alternative from roundup article | — | — | publisher_site: product_evidence_unavailable |
| 22 | search_products | MacroFactor alternatives macro tracking apps 2026 | Find comparable macro tracking products and roundups | — | — | duplicate_operation |
| 23 | search_competitor_posts | MacroFactor alternative macro tracking app launch | Find original marketing posts from competing macro tracking apps | 0 | 0 | — |
| 24 | search_competitor_posts | MacroFactor alternative macro tracking app launch | Find original marketing posts from competing macro tracking apps | 12 | 12 | — |
| 25 | search_competitor_posts | MacroFactor alternative macro tracking app launch | Find original marketing posts from competing macro tracking apps | 12 | 5 | — |
| 26 | search_competitor_posts | MacroFactor alternative macro tracking app launch | Find original marketing posts from competing macro tracking apps | 12 | 12 | — |
| 27 | verify_competitor | https://www.joincarbon.com/ | Verify Carbon Diet Coach as a MacroFactor alternative macro tracking app | — | — | duplicate_operation |
| 28 | verify_competitor | https://foodnoms.com/ | Verify Foodnoms as a MacroFactor alternative macro tracking app | — | — | duplicate_operation |
| 29 | verify_competitor | https://trainera.fit/blogs/macrofactor-alternatives | Verify Trainera as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 30 | verify_competitor | https://nutrola.app/en/blog/best-macrofactor-alternatives-2026 | Verify Nutrola as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 31 | verify_competitor | https://nutriscan.app/blog/posts/best-macrofactor-alternatives-2026-8496c272f2 | Verify NutriScan as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 32 | search_products | MacroFactor alternative macro tracking app direct competitor | Find direct competitor websites for MacroFactor macro tracking app | 12 | 2 | — |
| 33 | search_products | best macro tracking apps 2026 MacroFactor Carbon Diet Coach Cronometer MyFitnessPal | Find roundup articles listing MacroFactor competitors | 12 | 7 | — |
| 34 | verify_competitor | https://pensumapp.com/ | Verify Pensum as a MacroFactor alternative macro tracking app | — | 1 | — |
| 35 | verify_competitor | https://www.joincarbon.com/ | Verify Carbon Diet Coach as a MacroFactor alternative macro tracking app | — | — | duplicate_operation |
| 36 | verify_competitor | https://trainera.fit/blogs/macrofactor-alternatives | Verify Trainera as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 37 | verify_competitor | https://nutriscan.app/ | Verify NutriScan as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 38 | verify_competitor | https://nutrola.app/en | Verify Nutrola as a MacroFactor alternative from roundup article | — | — | duplicate_operation |
| 40 | search_products | MacroFactor alternative macro tracking app direct competitor | Find direct competitor websites for MacroFactor macro tracking app | — | — | duplicate_operation |
| 41 | search_products | best macro tracking apps 2026 MacroFactor Carbon Diet Coach Cronometer MyFitnessPal | Find roundup articles listing MacroFactor competitors | — | — | duplicate_operation |

| Native Actor | Purpose | Submitted input | Raw dataset items | Terminal status | Receipt |
| --- | --- | --- | --- | --- | --- |
| apify~instagram-scraper | unified-profile | {"search": "Foodnoms", "searchType": "profile", "searchLimit": 5, "resultsType": "details"} | 5 | SUCCEEDED | $0.0135 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:biolayne Carbon Diet Coach"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 0 | SUCCEEDED | $0.0050 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:carbondietcoach"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 12 | SUCCEEDED | $0.0098 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:trainerafit Trainera"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 12 | SUCCEEDED | $0.0098 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["trainera.fit"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 5 | SUCCEEDED | $0.0140 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:nutriscanapp NutriScan"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 12 | SUCCEEDED | $0.0098 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["nutriscan.app"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 12 | SUCCEEDED | $0.0322 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:nutrola"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 0 | SUCCEEDED | $0.0050 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["nutrola.app"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 12 | SUCCEEDED | $0.0322 |

Live original coverage was 15 X, 0 Reddit, 2 Instagram and 0 TikTok. Audit milestones were 5 useful at 74.159 s · 10 useful at 117.506 s.

Gross acquisition reservation totals were $0.5500 plus $0.0500 held as separate headroom.

Provider settlement left $0.0000 in this scenario’s outstanding reservations at initial reconciliation.

## B — supplied and autonomous

Recovered context contained 76 website leads and 60 saved originals. Research ran for 173.552 seconds, the worker completed at 161.854 seconds and stopped with no_strategy_progress. 6 repeats were blocked. 12 distinct originals were reused. Strategy used 58484 input and 1193 output tokens. Ranking used 5 calls, 23017 input tokens, 4752 output tokens and 32.416 seconds of batch latency. Exa submitted 5 hosted calls.

Cronometer and MyNetDiary were handled before general discovery. The run added 46 new originals, including posts from independently investigated Carbon, and reused 12 Carbon X originals from Scenario A. MyNetDiary’s X collection returned zero. Foodnoms yielded no verified profile, and the Pensum lookup timed out without verifying a profile.

Both strategy and ranking used `nvidia/nemotron-3.5-super-vl:free`. Trace recorded 18 tool operations. Source metadata extraction took 1.465 seconds.

| Target | Origin | Official website | Discovery evidence | Relationship | Publishers | Status | Investigated live | Raw Actor rows | Verified originals | Useful | Settled Apify | Failed routes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cronometer | Supplied | [Product](https://cronometer.com/) | [Lead](https://cronometer.com/) | direct | X @cronometer (brand), Instagram @cronometer_official (brand) | collected | X, Instagram | 24 | 24 | 14 | $0.0420 | — |
| https://www.mynetdiary.com/ | Supplied | [Product](https://www.mynetdiary.com/) | [Lead](https://www.mynetdiary.com/) | direct | Instagram @mynetdiary (brand), X @mynetdiary (brand) | collected | X, Instagram | 12 | 12 | 6 | $0.0372 | — |
| Carbon Diet Coach \| Macro Coaching App That Adjusts Weekly | Autonomous | [Product](https://www.joincarbon.com/) | [Lead](https://www.joincarbon.com/) | direct | Instagram @carbondietcoach (brand), Instagram @biolayne (affiliate), X @biolayne (affiliate), X @carbondietcoach (brand), TikTok @carbondietcoach (brand) | collected | X, Instagram | 12 | 22 | 13 | $0.0372 | — |
| Foodnoms \| Simple Food & Nutrition Tracker App | Autonomous | [Product](https://foodnoms.com/) | [Lead](https://foodnoms.com/) | direct | — | resolved | Instagram | 5 | 0 | 0 | $0.0135 | — |
| Pensum: A serious macro tracker, no ads | Autonomous | [Product](https://pensumapp.com/) | [Lead](https://pensumapp.com/) | direct | — | resolved | Instagram | 4 | 0 | 0 | $0.0108 | — |

Raw Actor rows include publisher-profile lookups. The following tables identify which operations retrieved posts.

| Trace | Operation | Query or target | Purpose | Raw | Added or returned | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | resolve_competitor | "Cronometer" official product website | Investigate the customer-supplied competitor and its attributable publications. | 6 | 1 | — |
| 2 | verify_competitor | https://cronometer.com/ | Investigate the customer-supplied competitor and its attributable publications. | — | 1 | — |
| 3 | publisher_posts | cronometer | Investigate the customer-supplied competitor and its attributable publications. | 12 | 12 | — |
| 4 | publisher_posts | cronometer_official | Investigate the customer-supplied competitor and its attributable publications. | 12 | 12 | — |
| 5 | verify_competitor | https://www.mynetdiary.com/ | Investigate the customer-supplied competitor and its attributable publications. | — | 1 | — |
| 6 | publisher_posts | mynetdiary | Investigate the customer-supplied competitor and its attributable publications. | 0 | 0 | — |
| 7 | publisher_posts | mynetdiary | Investigate the customer-supplied competitor and its attributable publications. | 12 | 12 | — |
| 8 | search_products | MacroFactor alternatives calorie tracking nutrition apps | Find comparable macro tracking and diet coach products | 12 | 2 | — |
| 9 | search_products | best macro tracking apps 2026 Carbon Diet Coach RP Diet Coach | Identify direct competitors to MacroFactor | 12 | 5 | — |
| 10 | search_products | MacroFactor alternatives calorie tracking nutrition apps | Find comparable macro tracking and diet coach products | — | — | duplicate_operation |
| 11 | search_products | best macro tracking apps 2026 Carbon Diet Coach RP Diet Coach | Identify direct competitors to MacroFactor | — | — | duplicate_operation |
| 12 | verify_competitor | https://www.joincarbon.com/ | Verify Carbon Diet Coach as a direct MacroFactor competitor and collect publisher links | — | 1 | — |
| 13 | publisher_posts | biolayne | Verify Carbon Diet Coach as a direct MacroFactor competitor and collect publisher links | 0 | 0 | — |
| 14 | publisher_posts | carbondietcoach | Verify Carbon Diet Coach as a direct MacroFactor competitor and collect publisher links | 12 | 10 | — |
| 15 | verify_competitor | https://foodnoms.com/ | Verify Foodnoms as a direct MacroFactor competitor and collect publisher links | — | 1 | — |
| 16 | find_publisher | Foodnoms | — | 5 | 0 | — |
| 17 | verify_competitor | https://pensumapp.com/ | Verify Pensum as a direct MacroFactor competitor and collect publisher links | — | 1 | — |
| 18 | find_publisher | Pensum | — | 4 | 0 | — |
| 19 | search_products | MacroFactor alternatives calorie tracking nutrition apps 2026 | Identify comparable macro tracking products and competitors | 12 | 1 | — |
| 20 | search_products | best macro tracking apps Cronometer MyNetDiary Carbon Diet Coach alternatives | Find direct and substitute competitors to MacroFactor | 12 | 4 | — |
| 22 | search_products | MacroFactor alternatives calorie tracking nutrition apps 2026 | Identify comparable macro tracking products and competitors | — | — | duplicate_operation |
| 23 | search_products | best macro tracking apps Cronometer MyNetDiary Carbon Diet Coach alternatives | Find direct and substitute competitors to MacroFactor | — | — | duplicate_operation |

| Native Actor | Purpose | Submitted input | Raw dataset items | Terminal status | Receipt |
| --- | --- | --- | --- | --- | --- |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:cronometer"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 12 | SUCCEEDED | $0.0098 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["cronometer_official"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 12 | SUCCEEDED | $0.0322 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:mynetdiary"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 0 | SUCCEEDED | $0.0050 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["mynetdiary"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 12 | SUCCEEDED | $0.0322 |
| memo23~x-twitter-search-scraper | native-x-search | {"searchQueries": ["from:biolayne Carbon Diet Coach"], "searchType": "Latest", "start": "2025-12-12", "tweetLanguage": "en", "maxTweetsPerQuery": 12, "excludeRetweets": true} | 0 | SUCCEEDED | $0.0050 |
| apify~instagram-reel-scraper | unified-publisher | {"username": ["carbondietcoach"], "resultsLimit": 12, "onlyPostsNewerThan": "2025-12-12", "skipPinnedPosts": true} | 12 | SUCCEEDED | $0.0322 |
| apify~instagram-scraper | unified-profile | {"search": "Foodnoms", "searchType": "profile", "searchLimit": 5, "resultsType": "details"} | 5 | SUCCEEDED | $0.0135 |
| apify~instagram-scraper | unified-profile | {"search": "Pensum", "searchType": "profile", "searchLimit": 5, "resultsType": "details"} | 4 | TIMED-OUT | $0.0108 |

Live original coverage was 24 X, 0 Reddit, 34 Instagram and 0 TikTok. Audit milestones were 5 useful at 9.991 s · 10 useful at 30.394 s · 15 useful at 55.645 s.

Gross acquisition reservation totals were $0.5900 plus $0.0500 held as separate headroom.

Provider settlement left $0.0000 in this scenario’s outstanding reservations at initial reconciliation.

## Financial reconciliation

Before validation the existing Jimmy Wire Apify account had about $4.5925 in included credits and the shared ledger showed $4.981190 used or reserved under the normal $5 ceiling. I used the authorized $6.60 ceiling only in these validation processes, with at most $0.75 per scenario and $1.50 aggregate Apify exposure. The shared ledger retained all historic entries. OpenRouter used the existing capped free model and Exa used hosted MCP. Neither incurred a metered charge.

The read-only closing check found $4.3203 of included Apify capacity, 0 linked unresolved receipts, 2 local free model requests and 54 local hosted Exa calls remaining. The regular internal monthly ceiling is $5.0000, with $5.2532 used or reserved. Total settled acquisition was $0.2720. New cash charged was $0.

## macOS delivery contract

The existing onboarding payload already sends `competitors: [String]`. The focused runner uses the same desktop brief and automatically extracted MacroFactor metadata. Every supplied entry is represented in the session registry. An entry without enough evidence surfaces its state and reason.

The experimental response now includes version 1 of `delivery`. `publications` is keyed by canonical publication ID and includes platform, original URL and the original text or media with available metrics. `sections` carries each section’s state, completion time and ordered publication IDs. `competitors` resolves product identity and publisher proof. `competitor_targets` carries supplied and discovered research coverage. A publication’s own `sections` map carries retrieval status, optional relevance ranking and the competitor and publisher attribution evidence. Multi-section membership refers to the same underlying publication. Competitor text from X or Reddit has a Competitors membership.

The existing macOS client currently reads `discover` and `conversations`. It drops competitor-marked records in the latter, and the dashboard excludes the Conversation category from Competitors. The subsequent integration should map explicit section memberships into lane views, decode the attribution and ranking fields, and keep saved references keyed by canonical ID. The For You lane should use Instagram Reel and TikTok video memberships. The current dashboard also admits some X media there. This phase leaves macOS and live backend response wiring alone. [ResearchClient source](https://github.com/outloud-app/outloud-macos/blob/develop/outloud/ResearchClient.swift#L44) · [Dashboard source](https://github.com/outloud-app/outloud-macos/blob/develop/outloud/ResearchDashboard.swift#L384)

## Integration decision

**Proceed with macOS integration of the experimental Competitors contract.** The focused validation exceeded the 15-useful-publication target, with 36 useful originals from multiple comparable businesses. Both runs finished inside five minutes. The supplied-target scenario reached its first useful original in about 10 seconds and also delivered independent Carbon results. Twelve Carbon originals were reused across runs without paying for a second collection.

Memo23 delivered original X text, and the native Instagram actor delivered Reels with captions and available engagement. No Reddit or TikTok competitor originals were delivered in either run. Those routes passed offline acquisition and normalization tests. One Instagram profile lookup timed out and Carbon's known founder's personal X search returned no posts in either run. Carbon published a founder-presented training Reel on its brand account. Carbon identifies Dr. Layne Norton as its co-founder on its website. The separate personal-account path was exercised offline with independently corroborated Reddit and X fixtures. [Carbon founder-presented Reel](https://instagram.com/p/DgaXFE3RCrl/) · [Carbon official site](https://www.joincarbon.com/)

The Trainera lead entered the live run through a comparison article on its own domain. Its official site independently confirms that the product offers food logging and macro tracking, qualifying it as a substitute. After the runs, an offline regression was added for the article path that slipped through. The code also now remembers settled empty collections across recovery and rejects identifiable third-party reposts and routine support handoffs. The appendices preserve the captured live evidence and its separate usefulness labels. [Trainera official product page](https://trainera.fit/en/for-clients)

The regular internal monthly cap needs available headroom before another paid experimental run. The macOS response consumer still needs the explicit membership mapping described above. Two focused runs in one category establish a basis for that integration.
