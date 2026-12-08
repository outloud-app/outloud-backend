# December 8 automatic research verification

Wire Networks returned 38 successful actor runs and $1.452600 in owner-reported usage. Four live refreshes and one planning probe reserved $7.320000 gross. All three projects fell short of the 15 official Competitors and 30 Conversations targets. Watchers and Cal AI reached 15 For You posts.

| Project | November 21 saved workspace, For You / Competitors / Conversations | December 8 live | Reddit / X live | Final gates replayed on the live output |
|---|---|---|---|---|
| [Watchers](review-watchers.md#december-8-live-verification) | 26 / 28 / 24 | 31 / 12 / 5 | 4 / 1 | 31 / 12 / 4 |
| [Cal AI](review-cal-ai.md#december-8-live-verification) | 19 / 17 / 22 | 18 / 5 / 3 | 3 / 0 | 18 / 5 / 3 |
| [KilnQueue](review-kilnqueue.md#december-8-live-verification) | New ceramics studio scheduling project | 13 / 0 / 0 | 0 / 0 | 13 / 0 / 0 |

November saved workspaces include earlier curation. November automatic revalidation yielded 26 / 12 / 5 for Watchers, 14 / 5 / 2 for Cal AI and no KilnQueue results. The December KilnQueue first run completed through the desktop service and returned 6 / 1 / 0. Sample review identified a pottery design product performing a different job. The retry above excluded it. The other three December measurements called the live backend research entry point on the saved project briefs. Counts include eligible archive records. The Mac build and workspace checks were exercised separately.

## Intake and quality review

| Project | Collected | Rejected for absent semantic verdict | What limited delivery |
|---|---:|---:|---|
| Watchers | 348 | 165 | Two scoped Reddit queries each returned 20 rows and one accepted result. The reported X queries yielded zero. No candidate account was verified by the account lookup in this refresh. |
| Cal AI | 403 | 227 | One scoped Reddit query returned six rows, two accepted. X yielded zero. The verified Cronometer account supplied zero collected posts. |
| KilnQueue retry | 355 | 220 | The semantic planner fell back to the project brief. Four X queries returned zero, no subreddit yield was recorded, and no verified competitor account was found. |

The linked reviews contain native collection attempts, per-query and per-community yields when recorded, rejection histograms, and seeded random samples with original text, quote and link. Missing verdicts include a mix of service errors and exhausted refresh reservations. The same source can appear in multiple retrieval attempts, so summed query results do not measure unique posts.

- Watchers had ten official competitor samples. Two showed adjacent capabilities (forecasting and fundamentals charting) with weaker evidence of the same technical-analysis job. Among five Conversations, one developer solicited feature ideas from readers. The new gate rejected that post on replay. The remaining four included a Bitget feature request embedded in a product testimonial.
- Cal AI had five competitor samples. Four demonstrated food logging, while one described calorie and macro targets with limited logging evidence. All three Conversations asked for a tracker or a capability. KilnQueue had zero accepted records in either review lane on retry. These sample sizes cannot establish a ten-item pass rate.
- Offline third-party replay added two Watchers competitors, three Cal AI competitors and zero KilnQueue competitors. Sample links are in the individual reviews. The production flag remains disabled.

The next acquisition change should reserve evaluation capacity before starting additional searches and resume failed verdict batches on the same saved records. For Conversations, recover a grounded subreddit list independently when a new project's planner fails, then measure returned and accepted posts for each scoped query. For Competitors, diagnose empty post retrieval on the verified Cal AI handle before expanding account discovery. Verify these changes with the existing quality gates and a new bounded run.

## Reservation ledger

| Operation | Opening ledger USD | Maximum new reservations USD | Gross reserved USD | Closing ledger USD |
|---|---:|---:|---:|---:|
| KilnQueue first desktop run | 98.449803 | 1.550197 remaining under the hard limit | 1.550000 | 99.999803 |
| Settle first eight Wire receipts | 99.999803 | 0 | 0 | 98.969205 |
| Watchers | 98.969205 | 1.500000 | 1.500000 | 98.257205 |
| Cal AI | 98.257205 | 2.250000 | 2.250000 | 98.580305 |
| KilnQueue planning probe | 98.580305 | 0.020000 | 0.020000 | 98.600305 |
| KilnQueue retry | 98.600305 | 2.000000 | 2.000000 | 98.817705 |

The opening balance reflects a $1.550197 credit against documented November reservations. The Watchers interval includes another $0.922800 November settlement. The ledger retains the original reservations and separate credits. Gross December reservations comprised $6.72 Apify and $0.60 Gemini. The 38 Wire receipts establish actual Apify usage. Gemini actual billing was unavailable. A prior November test invocation also reserved two $0.01 Gemini calls in a test database. Test fixtures now isolate credentials. The unchanged hard limit is $100.

## Verification scope

**Verified live.** Wire account receipts, automatic results and retrieval diagnostics for the three projects, receipt settlement, and the restarted local service reporting live native Apify with cached-only disabled.

**Unit tests only or offline replay.** Failure classification, partial batch recovery, canonical archive merging and expiry, competitor account expiry and lookup, publisher and buyer evidence gates, and the 30-total / five-per-platform rule have deterministic coverage. The final builder-solicitation correction removed one Watchers lead on replay. Missing verdicts show that collecting more sources than the old shortlist does not guarantee completed evaluations.

The backend suite passed all 410 tests. The macOS Debug build succeeded and the workspace script passed project isolation, persistence, research routing and source checks. The build used disabled code signing.

## Automatic source discovery follow-up

The local live service can now look up publisher websites and relevant Reddit communities directly from a project brief. Only original native posts with the required evidence can enter the feed. The release threshold for Conversations is now 15 total across supported sources, with 30 as the stretch goal.

A live KilnQueue discovery probe made three public search requests. It identified seven candidate publisher sites and two communities, r/pottery and r/ceramics. The publisher verifier followed Kiln Fire's site to its brand-matched Instagram handle, kilnfireapp. It excluded credit links to a differently named account on another site. A historical studio operator's discussion about kiln booking identified an audience, but exceeded the 30-day lead window.

The integrated refresh returned 13 For You, zero Competitors and zero Conversations. It verified one account, collected zero posts from it and obtained no current community feed rows. Gross new provider reservations were $0. The lifetime ledger stood at $99.992305, leaving $0.007695 below the hard ceiling. This run verifies automatic discovery only. The effect on published volume with available paid collection and evaluation remains unmeasured.

All 13 December 8 empty searches from the Raven X adapter had the same upstream account-pool exhaustion warning despite successful actor exits. The backend now recognizes that condition and pauses new searches on that adapter for 15 minutes. This evidence applies to that adapter, not to every Apify actor. Earlier Instagram collection returned original rows.

Under a release requirement of 15 qualifying competitor posts and 15 recent conversations for an unfamiliar project, this is a no-go. The evidence supports monitoring a publisher once found. It does not yet establish enough current public buyer conversations across niches.
