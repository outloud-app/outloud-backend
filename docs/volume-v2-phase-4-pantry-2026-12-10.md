# Research volume verification · 2026-12-10

Completed · 1/1 project outcomes recorded.

The verifier used the application research entry point. Each project used its own empty provider store. New collection and evaluation were enabled.

Total incremental spend · $0.4889 Apify receipts, $0.1145 Gemini token usage at standard rates, $0.0000 official X usage at published rates, $0.0141 outstanding reservations. Maximum authorized for this run was $1.6000.

An earlier partial audit used up to $2.0930, including outstanding reservations. The combined conservative authorization is $3.6930.

Each live project had a $1.6000 allowance and one initial review batch reserved before search. Competitors and Conversations have first access to the acquisition budget. The audit starts up to three scoped Conversations searches and one initial Competitors search per media platform. The audit measured one refresh per brief under these acquisition limits.

Missing verdicts cover originals submitted for review, grouped by acquisition lane or initial routing. When an X canary fails in a live audit, published Conversations use Reddit only. Canary outcomes are reported by project. Lane spend shows Apify receipts / Gemini metered usage / official X metered usage / outstanding reservations. Shared planning and evaluation appear below each table. [Apify run receipts](https://docs.apify.com/api/v2/actor-run-get) · [Official X pricing](https://docs.x.com/x-api/getting-started/pricing) · [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Gemini billing and failed requests](https://ai.google.dev/gemini-api/docs/billing#am-i-charged-for-failed-requests).

Shared X capacity check · raven failed (XUpstreamWarning).
Shared X capacity check · apidojo healthy.

## Food pantry stock rotation

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | 12 | 10 | 0 | 22 | 7/41 (17.1%) | — | $0.0558 / $0.0213 / $0.0000 / $0.0000 |
| Competitors | 1 | 0 | 0 | 1 | 2/81 (2.5%) | — | $0.2511 / $0.0506 / $0.0000 / $0.0000 |
| Conversations | 0 | 0 | 0 | 0 | 0/42 (0.0%) | X available (apidojo) | $0.1820 / $0.0398 / $0.0000 / $0.0000 |

Shared spend · $0.0000 / $0.0029 / $0.0000 / $0.0141. All reviewed originals missing a verdict · 9/164 (5.5%).
X canary · apidojo healthy.
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.

- gemini-3.5-flash-lite · 57 responses, 45 HTTP 200, 12 HTTP 503, provider limits undisclosed, maximum retry delay 0s.
- gemini-3.8-flash · 1 responses, 1 HTTP 429, provider limits GenerateRequestsPerDayPerProjectPerModel-FreeTier=20, maximum retry delay 47753s.
- gemini-embedding-001 · 3 responses, 3 HTTP 200, provider limits undisclosed, maximum retry delay 0s.
Research duration · 1456.74s. First useful result · 84.59s.
Published Conversations · Reddit 0, X 0.

Customer problem (explicit) · Volunteer food pantry teams struggle to rotate donated groceries before their dates expire and communicate what should be distributed first.
Customer job · A shared web inventory for small food pantries. Volunteers log incoming donations by lot and best-before date, see a first-expiring-first-out pick list and mark lots distributed for the next shift.
Supported capabilities · none evidenced
Problem groups · none evidenced
Provider configuration · enabled=true, media=true, evaluation=true, official_x_configured=false, media_start=true, conversation_start=true, global_reddit=true, cache_only=false.
Stopping condition · bounded_attempts_finished.
Corpus · previous snapshot rows 0, corpus candidates 0, reused checked results 0, retrieved originals 164, editorial snapshot rows 0.

| Lane | Raw rows | Normalized rows | Unique originals | Initial shortlist | Completed reviews | Missing | Queued | Qualified | Published |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| For You | 47 | 47 | 46 | 0 | 34 | 7 | 0 | 22 | 22 |
| Competitors | 85 | 81 | 81 | 43 | 79 | 2 | 0 | 1 | 1 |
| Conversations | 74 | 44 | 42 | 20 | 42 | 0 | 0 | 0 | 0 |
- For You deterministic rejections · A shared broad theme is insufficient; creative references need a concrete niche connection (6), Media requires a verified publication date within 365 days (6), Semantic evaluation rejected the problem match (5), Discover videos require at least 1,000 measured views or plays (2).
- Competitors semantic rejections · Semantic evaluation rejected the problem match (6).
- Competitors deterministic rejections · Discover videos require at least 1,000 measured views or plays (11), A shared broad theme is insufficient; creative references need a concrete niche connection (6), Media requires a verified publication date within 365 days (4), Semantic evaluation rejected the problem match (1), Competitors requires evidenced first-party publication and a competing product; reviews are excluded (1).
- Conversations semantic rejections · Semantic evaluation rejected the problem match (33).
- Conversations deterministic rejections · Competitors requires evidenced first-party publication and a competing product; reviews are excluded (1).

Suggested communities · none.
Attempted communities · inventorymanagement, codinghelp, volunteer, nonprofit, girldinnerdiaries, atlanta, grocy.
Competitors considered · pantrypos.0xpi.com, foodpantryhelper.com, thepantryos.com, foodbankmanager.com, pantevo.com, PantryOS, Spiso, nexora_app_.
Verified accounts · thepantryos.com / TikTok / @thepantryos, thepantryos.com / Instagram / @thepantryos, pantevo.com / Instagram / @pantevo.app, pantevo.com / X / @pantevo_app.
- Source discovery · site:reddit.com/r/ volunteer food pantry A shared web inventory for small food pantries. Volunteers log incoming donations by lot
- Source discovery · volunteer food pantry A shared web inventory for small food pantries. Volunteers log incoming donations by lot software official product website
- Source discovery · volunteer food pantry food pantry teams struggle software alternatives features
- Conversations / X · volunteer food pantry · completed, 0 accepted by normalization.
- Conversations / X · food pantry teams struggle · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:inventorymanagement self:true volunteer food pantry · completed, 0 accepted by normalization.
- Conversations / X · dates expire · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:codinghelp self:true food pantry teams struggle · completed, 0 accepted by normalization.
- Competitors / TikTok · food pantry inventory management system for volunteers · completed, 20 accepted by normalization.
- Conversations / Reddit · volunteer food pantry · completed, 20 accepted by normalization.
- Competitors / Instagram · food pantry inventory management system for volunteers · completed, 16 accepted by normalization.
- Conversations / Reddit · community-feed:inventorymanagement · inaccessible, 0 accepted by normalization.
- Conversations / Reddit · community-feed:codinghelp · unavailable, 0 accepted by normalization.
- Competitors / Instagram · pantrypos.0xpi.com · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · foodpantryhelper.com · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · thepantryos · ReadTimeout, 0 accepted by normalization.
- Competitors / Instagram · thepantryos · completed, 6 accepted by normalization.
- Competitors / Instagram · foodbankmanager.com · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · pantevo.app · completed, 0 accepted by normalization.
- Competitors / X · pantevo_app · completed, 1 accepted by normalization.
- Conversations / Reddit · community-feed:volunteer · inaccessible, 0 accepted by normalization.
- Conversations / Reddit · community-feed:nonprofit · unavailable, 0 accepted by normalization.
- Conversations / Reddit · subreddit:girldinnerdiaries self:true volunteer food pantry · completed, 18 accepted by normalization.
- Conversations / Reddit · subreddit:atlanta self:true food pantry teams struggle · completed, 5 accepted by normalization.
- Conversations / Reddit · subreddit:codinghelp self:true dates expire · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:nonprofit self:true volunteer food pantry · completed, 1 accepted by normalization.
- Conversations / Reddit · subreddit:grocy self:true food pantry teams struggle · completed, 0 accepted by normalization.
- Competitors / TikTok · PantryOS · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · PantryOS · publisher_unverified, 0 accepted by normalization.
- Competitors / X · PantryOS · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · Spiso · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · Spiso · publisher_unverified, 0 accepted by normalization.
- Competitors / X · Spiso · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · nexora_app_ · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · nexora_app_ · publisher_unverified, 0 accepted by normalization.
- Competitors / X · nexora_app_ · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · pantevo com product · completed, 18 accepted by normalization.
- Competitors / Instagram · pantevo com product · completed, 20 accepted by normalization.
- For You / TikTok · pantry volunteer tracking food donations by date · completed, 20 accepted by normalization.
- For You / Instagram · pantry volunteer tracking food donations by date · completed, 7 accepted by normalization.
- For You / Instagram · volunteer food pantry · completed, 20 accepted by normalization.
- Competitors evaluation · HTTPStatusError (8 candidate reviews).
- Conversations evaluation · HTTPStatusError (10 candidate reviews).
- For You evaluation · HTTPStatusError (14 candidate reviews).
- shared evaluation · HTTPStatusError (0 candidate reviews).
- shared evaluation · QuoteRecovery (0 candidate reviews).
- For You / adjacent · We sat down with @sarah_pillard from @chips4thave - a food pantry and shelter for new mothers in Brooklyn, New York. [Original Instagram post](https://instagram.com/p/DSnNk4gEfB7/)
- For You / exact · We love supporting the local food pantry!! [Original Instagram post](https://instagram.com/p/DbV-_tjqE5R/)
- For You / adjacent · We’re so excited to announce that our Food Pantry is officially open! [Original Instagram post](https://instagram.com/p/Db_5zy-Rlv3/)
- For You / exact · stocking up our local school food pantry for back to school [Original Instagram post](https://instagram.com/p/DbotJpVhbga/)
- Competitors / exact · Meet PANTEVO — manage donations, inventory &amp;amp; scheduled food pickups in one place. [Original X post](https://x.com/Pantevo_app/status/2123657162291560538/)

- Competitors below 15 · 81 reported source rows from completed lane acquisitions, 2 pending reviews, unsuccessful acquisition publisher_unverified (12), ReadTimeout (1), lookup_summary (1). The published selection is limited to posts that passed the current checks.
- Conversations below 15 · 44 reported source rows from completed lane acquisitions, unsuccessful acquisition inaccessible (2), unavailable (2). The published selection is limited to posts that passed the current checks.

Most frequent rejections across the run · Semantic evaluation rejected the problem match (90), Discover videos require at least 1,000 measured views or plays (14), A shared broad theme is insufficient; creative references need a concrete niche connection (14).

Reported issues · Product query planning: The evaluation service is unavailable. Try again shortly. The evaluation service is unavailable. Try again shortly. Some sources could not be evaluated; only independently checked results are shown.

## Coverage across projects

- **For You** · 1/1 with lane counts hit 15. Hit · Food pantry stock rotation. Missed · none.
- **Competitors** · 0/1 with lane counts hit 15. Hit · none. Missed · Food pantry stock rotation.
- **Conversations** · 0/1 with lane counts hit 15. Hit · none. Missed · Food pantry stock rotation.

The 15-item floor failed on at least one project in this sample.
