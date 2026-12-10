# Outloud Volume V2 Phase 2 checkpoint

The current `volume-v2` backend now blends explicit, independently located, observed and suggested Reddit communities. It rotates communities with measured yield and can make a second bounded pass when Conversations falls short. Grounded activity, friction, workaround, alternative and feature queries span distinct use cases. Neutral activity searches leave intent determination to evaluation. Each collection attempt carries its strategy.

Independent competitor discovery performs a second grounded lookup even when the first search is empty. It can inspect capability pages and official app-store records before native searches. Publisher identities can come from structured first-party product or founder metadata, in addition to established profile checks. Publisher verification, native post collection, normalization and post evaluation have separate report fields. The Instagram Reels actor uses an explicit UTC cutoff from its documented input formats. [Instagram Reels input schema](https://apify.com/apify/instagram-reel-scraper/input-schema)

The offline end-to-end case searched five communities and published a qualified result from the fourth while Apify collection was disabled by account capacity. A separate fixture located a competing studio-scheduling product on the second lookup and resolved its differently named founder account while excluding an unrelated footer account. These are acquisition-path measurements using fixtures.

## Provider check

- The Apify console was opened in Chrome's `Dishutch` profile. Chrome's Apple Events permission prevented reading the signed-in billing content through scripting. The configured credential could read public actor metadata (HTTP 200) and was denied at the account-limits endpoint (HTTP 403). The account's allowance and reset date remain unverified. [Apify account limits endpoint](https://docs.apify.com/api/v2/users-me-limits-get)
- One Raven canary was capped at $0.01. Apify denied the actor start with its monthly allowance error. It returned zero records and the $0.01 reservation was released. No usable official X credential was configured. The failure occurred before upstream retrieval and provides no evidence of X market supply.
- Phase 2 charged $0.00. The full $5 development allocation and separate $5 holdout allocation remain unspent.

## Changes and verification

- Community and query planning · `research/community_feeds.py`, `research/conversation_fill.py`, `research/live_discovery.py`, `research/research_providers.py`.
- Publisher and provider acquisition · `research/app.py`, `research/source_discovery.py`, `research/competitor_accounts.py`, `research/native_conversations.py`.
- Regressions · `research/test_community_feeds.py`, `research/test_conversation_fill.py`, `research/test_source_discovery.py`.
- Checkpoint suite · 462 backend tests passed.

The next phase addresses tiering, qualification, partial evaluation recovery and allocation to deficient sections. Apify's allowance denial blocks representative live media and competitor coverage.
