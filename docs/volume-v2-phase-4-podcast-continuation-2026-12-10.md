# Research volume verification · 2026-12-10

Completed · 1/1 project outcomes recorded.

The verifier used the application research entry point. The run used an isolated copy of the local corpus. New collection and evaluation were enabled.

Total incremental spend · $0.3372 Apify receipts, $0.1218 Gemini token usage at standard rates, $0.0000 official X usage at published rates, $0.0387 outstanding reservations. Maximum authorized for this run was $1.1000.

An earlier partial audit used up to $2.7106, including outstanding reservations. The combined conservative authorization is $3.8106.

Each live project had a $1.1000 allowance and one initial review batch reserved before search. Competitors and Conversations have first access to the acquisition budget. The audit starts up to three scoped Conversations searches and one initial Competitors search per media platform. The audit measured one refresh per brief under these acquisition limits.

Missing verdicts cover originals submitted for review, grouped by acquisition lane or initial routing. When an X canary fails in a live audit, published Conversations use Reddit only. Canary outcomes are reported by project. Lane spend shows Apify receipts / Gemini metered usage / official X metered usage / outstanding reservations. Shared planning and evaluation appear below each table. [Apify run receipts](https://docs.apify.com/api/v2/actor-run-get) · [Official X pricing](https://docs.x.com/x-api/getting-started/pricing) · [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · [Gemini billing and failed requests](https://ai.google.dev/gemini-api/docs/billing#am-i-charged-for-failed-requests).

## Podcast transcript clip finder

| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |
|---|---:|---:|---:|---:|---|---|---|
| For You | 10 | 6 | 0 | 16 | — | — | $0.0000 / $0.0000 / $0.0000 / $0.0000 |
| Competitors | 3 | 0 | 0 | 3 | 6/131 (4.6%) | — | $0.1972 / $0.0726 / $0.0000 / $0.0235 |
| Conversations | 2 | 0 | 0 | 2 | 0/25 (0.0%) | X unavailable | $0.1400 / $0.0166 / $0.0000 / $0.0100 |

Shared spend · $0.0000 / $0.0314 / $0.0000 / $0.0052. All reviewed originals missing a verdict · 6/176 (3.4%).
X canary · apidojo failed (NoUsableOriginals).
Gemini client limits per model · 12 requests/min, 200,000 estimated input tokens/min.

- gemini-3.1-flash-lite · 10 responses, 10 HTTP 200, provider limits undisclosed, maximum retry delay 0s.
- gemini-3.5-flash-lite · 56 responses, 44 HTTP 200, 12 HTTP 503, provider limits undisclosed, maximum retry delay 0s.
- gemini-embedding-001 · 2 responses, 2 HTTP 200, provider limits undisclosed, maximum retry delay 0s.
Research duration · 1367.62s. First useful result · 0.06s.
Published Conversations · Reddit 2, X 0.

Customer problem (explicit) · Podcast editors spend too long scrubbing long interviews to find usable clips and exact timestamps.
Customer job · Find usable podcast clips and exact timestamps from existing transcripts
Supported capabilities · Searches existing, timestamped transcripts, Marks candidate excerpts, Saves clip notes, Exports start and end timestamps for a video editor
Problem groups · Scrubbing long interviews to find usable clips, Scrubbing long interviews takes too long
Provider configuration · enabled=true, media=true, evaluation=true, official_x_configured=false, media_start=true, conversation_start=true, global_reddit=false, cache_only=false.
Stopping condition · bounded_attempts_finished.
Corpus · previous snapshot rows 0, corpus candidates 72, reused checked results 15, retrieved originals 139, editorial snapshot rows 0.

| Lane | Raw rows | Normalized rows | Unique originals | Initial shortlist | Completed reviews | Missing | Queued | Qualified | Published |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| For You | — | 0 | 0 | 0 | 0 | 0 | 0 | 16 | 16 |
| Competitors | 137 | 130 | 129 | 74 | 125 | 6 | 0 | 3 | 3 |
| Conversations | 10 | 10 | 10 | 24 | 25 | 0 | 0 | 2 | 2 |
- Competitors semantic rejections · Semantic evaluation rejected the problem match (21).
- Competitors deterministic rejections · Competitors requires evidenced first-party publication and a competing product; reviews are excluded (17), Discover videos require at least 1,000 measured views or plays (9), Media requires a verified publication date within 365 days (3), A shared broad theme is insufficient; creative references need a concrete niche connection (2), Semantic evaluation rejected the problem match (1).
- Conversations semantic rejections · Semantic evaluation rejected the problem match (18).
- Conversations deterministic rejections · For You contains native short-form media; text posts belong in Conversations only when an actual need is evidenced (4), Semantic evaluation rejected the problem match (1).

Suggested communities · podcasting, audioproduction, editors, videoediting, podcasts, NewTubers, ContentCreators, AudioPost, SmallPodcasting, User_Curation.
Attempted communities · documentaryfilmmaking, editors, davinciresolve, qualitativeresearch, academia, uxresearch, journalism, gradschool.
Competitors considered · getcastcut.com, prismclip.com, ReHear, Scenara: AI Editing Tools, RoughCutsStudio, CastCut, Primcut, tapemoonapp, Descript, Otter.ai, Hindenburg.
Verified accounts · getcastcut.com / X / @builtbydjp, resound.fm / TikTok / @resoundfm, resound.fm / Instagram / @resoundfm, resound.fm / X / @resoundfm.
- Source discovery · site:reddit.com/r/ Scrubbing long interviews independent podcast producers and editors
- Source discovery · site:reddit.com/r/ spending too long scrubbing interviews
- Source discovery · Scrubbing long interviews independent podcast producers and editors software official product website
- Source discovery · Scrubbing long interviews podcast clips software alternatives features
- Source discovery · Scrubbing long interviews software site:apps.apple.com OR site:play.google.com
- Competitors / TikTok · podcast clipping tool timestamp exporter · completed, 20 accepted by normalization.
- Competitors / Instagram · podcast clipping tool timestamp exporter · completed, 18 accepted by normalization.
- Conversations / Reddit · subreddit:documentaryfilmmaking self:true finding exact timestamps · completed, 4 accepted by normalization.
- Conversations / Reddit · subreddit:editors self:true spending too long scrubbing interviews · completed, 1 accepted by normalization.
- Conversations / Reddit · subreddit:davinciresolve self:true searching timestamped transcripts · completed, 4 accepted by normalization.
- Conversations / Reddit · community-feed:editors · inaccessible, 0 accepted by normalization.
- Conversations / Reddit · community-feed:davinciresolve · unavailable, 0 accepted by normalization.
- Competitors / X · builtbydjp · completed, 14 accepted by normalization.
- Competitors / Instagram · prismclip.com · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · ReHear · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · Scenara: AI Editing Tools · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · RoughCutsStudio · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · resoundfm · completed, 0 accepted by normalization.
- Competitors / Instagram · resoundfm · completed, 0 accepted by normalization.
- Competitors / X · resoundfm · completed, 20 accepted by normalization.
- Conversations / Reddit · community-feed:documentaryfilmmaking · inaccessible, 0 accepted by normalization.
- Conversations / Reddit · community-feed:qualitativeresearch · unavailable, 0 accepted by normalization.
- Conversations / Reddit · community-feed:academia · unavailable, 0 accepted by normalization.
- Conversations / Reddit · subreddit:davinciresolve self:true spending too long scrubbing interviews · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:academia self:true searching timestamped transcripts · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:uxresearch self:true finding exact timestamps · completed, 0 accepted by normalization.
- Conversations / Reddit · subreddit:journalism self:true tool to find usable clips · completed, 1 accepted by normalization.
- Conversations / Reddit · subreddit:gradschool self:true marking candidate excerpts · completed, 0 accepted by normalization.
- Competitors / TikTok · CastCut · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · CastCut · publisher_unverified, 0 accepted by normalization.
- Competitors / X · CastCut · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · Primcut · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · Primcut · publisher_unverified, 0 accepted by normalization.
- Competitors / X · Primcut · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · tapemoonapp · publisher_unverified, 0 accepted by normalization.
- Competitors / Instagram · tapemoonapp · publisher_unverified, 0 accepted by normalization.
- Competitors / X · tapemoonapp · publisher_unverified, 0 accepted by normalization.
- Competitors / TikTok · CastCut product · completed, 20 accepted by normalization.
- Competitors / TikTok · ViralCut Scout product · completed, 20 accepted by normalization.
- Competitors / Instagram · CastCut product · completed, 18 accepted by normalization.
- Competitors / Instagram · ViralCut Scout product · completed, 0 accepted by normalization.
- Competitors evaluation · IncompleteVerdicts (2 candidate reviews).
- Competitors evaluation · ReadTimeout (8 candidate reviews).
- Conversations evaluation · IncompleteVerdicts (1 candidate reviews).
- shared evaluation · QuoteRecovery (0 candidate reviews).
- unrouted evaluation · IncompleteVerdicts (1 candidate reviews).
- For You / adjacent · Same 20 seconds of a podcast. One version scrolls past, one holds you to the end. [Original Instagram post](https://instagram.com/p/DaVigyjMgfd/)
- For You / exact · Here's how to turn one long video into 20 short clips without scrubbing a timeline. [Original Instagram post](https://instagram.com/p/DeP9OnaDR8p/)
- For You / exact · Bro how is this even possible for people making clips for there podcasts #aitools #youtube #clipping #ai #podcast [Original Instagram post](https://instagram.com/p/DfvcWaDMzxi/)
- For You / exact · ClipsAI finds the viral moments in a long video, cuts them and reframes them to vertical. [Original Instagram post](https://instagram.com/p/DgAz_lZxCcu/)
- Conversations / exact · My biggest hurdle as an amateur documentarian is not having an efficient way to separate what I might want to use vs what I don't for the editing process. I always watch absolutely everything and choose after, which is time consuming [Original Reddit post](https://reddit.com/r/documentaryfilmmaking/comments/1ydfqim/whats_your_workflow_for_sorting_and_categorizing/)
- Conversations / exact · Then Descript broke my desktop setup with its own update, and I got a policy quote where an answer should have been. [Original Reddit post](https://reddit.com/r/podcasting/comments/1xz23ih/dumped_by_descript_after_two_years/)
- Competitors / exact · CastCut made 426 cuts on this 80-min episode from one camera. it punches in on whoever’s talking, then opens in final cut [Original X post](https://x.com/BuiltByDJP/status/2101400984773865477/)
- Competitors / exact · first 2 exports are free :) [Original X post](https://x.com/BuiltByDJP/status/2101401265779704160/)
- Competitors / exact · I built a bot that finds viral podcast clips for you. [Original X post](https://x.com/biscuitweb/status/2120395317652730339/)

- Competitors below 15 · 130 reported source rows from completed lane acquisitions, 6 pending reviews, unsuccessful acquisition publisher_unverified (13), lookup_summary (1). The published selection is limited to posts that passed the current checks.
- Conversations below 15 · 10 reported source rows from completed lane acquisitions, unsuccessful acquisition inaccessible (2), unavailable (3). The published selection is limited to posts that passed the current checks.

Most frequent rejections across the run · Semantic evaluation rejected the problem match (107), Competitors requires evidenced first-party publication and a competing product; reviews are excluded (20), Discover videos require at least 1,000 measured views or plays (10).

Reported issues · X unavailable. Conversations acquisition used Reddit only. The evaluation service timed out. Try again shortly. The evaluation service returned incomplete decisions. Some sources could not be evaluated; only independently checked results are shown.

## Coverage across projects

- **For You** · 1/1 with lane counts hit 15. Hit · Podcast transcript clip finder. Missed · none.
- **Competitors** · 0/1 with lane counts hit 15. Hit · none. Missed · Podcast transcript clip finder.
- **Conversations** · 0/1 with lane counts hit 15. Hit · none. Missed · Podcast transcript clip finder.

The 15-item floor failed on at least one project in this sample.
