# Kilnqueue research review

21 November 2026. Live-mode invocation with zero reservation headroom, followed by offline revalidation of the exact returned records after sample review. Seeded random sample from each accepted lane, up to ten per lane. Public post links and quotes are the stored originals.

## Conversations

0 sampled from 0 accepted.

## Competitors

0 sampled from 0 accepted.

## Run diagnostics

```json
{
  "error": "The approved research budget is fully reserved. Paid research is paused.",
  "before_saved_counts": null,
  "live_mode_counts_before_review": null,
  "third_party_projection_offline": {
    "input_checked": 0,
    "additional_count": 0,
    "sample": []
  },
  "counts": null,
  "by_platform": null,
  "query_yield": null,
  "subreddit_yield": null,
  "evaluation_failure_counts": {
    "BudgetExceeded": 1
  },
  "rejections": {},
  "ledger_before": 100.0,
  "ledger_after": 100.0
}
```

## December 8 live verification

Live automatic result at 2026-12-08T14:58:45.809616+00:00. For You / Competitors / Conversations: 13 / 0 / 0.

Sampled from the live output, sorted by URL, with a fixed seed of 20261208 per lane. Text is the stored public excerpt.

### Competitors

0 sampled from 0 accepted.

### Conversations

0 sampled from 0 accepted.

### Third-party projection

Offline replay on 48 records with product-specific verdicts. Official competitors 0. Enabling third-party demonstrations added 0.

### Collection, query yield, rejection and spend records

```json
{
  "spend_microusd": {
    "before": 98600305,
    "gross": 2000000,
    "after": 98817705
  },
  "platform_split": {
    "Reddit": 0,
    "X": 0
  },
  "candidate_count": 294,
  "rejections": {
    "Discover videos require at least 1,000 measured views or plays.": 6,
    "Media requires a verified publication date within 365 days.": 7,
    "Semantic evaluation rejected the problem match.": 29,
    "A shared broad theme is insufficient; creative references need a concrete niche connection.": 6,
    "Semantic evaluation is required but absent.": 220,
    "The capability quote only establishes a shared audience.": 1
  },
  "failure_events": {
    "QuoteRecovery None": 1,
    "HTTPStatusError 503": 2,
    "RefreshBudgetExceeded None": 57
  },
  "replay_of_accepted_sources": {
    "discover": 13,
    "competitors": 0,
    "conversations": 0
  },
  "planning_mode": "native_product_brief",
  "collection": {
    "mode": "lexical_fallback",
    "query_strategy": "audience_topics / competing_products / unmet_needs",
    "collected_candidates": 355,
    "eligible_candidates": 300,
    "shortlisted": 90,
    "acquisition": "native",
    "indexed_queries": 0,
    "native_collections": [
      {
        "platform": "X",
        "lane": "conversations",
        "returned": 0,
        "status": "completed",
        "query": "kiln scheduling"
      },
      {
        "platform": "TikTok",
        "lane": "discover",
        "returned": 20,
        "status": "completed"
      },
      {
        "platform": "Instagram",
        "lane": "competitors",
        "returned": 3,
        "status": "completed"
      },
      {
        "platform": "Instagram",
        "lane": "discover",
        "returned": 10,
        "status": "completed"
      },
      {
        "platform": "X",
        "lane": "conversations",
        "returned": 0,
        "status": "completed",
        "query": "kiln scheduling does anyone"
      },
      {
        "platform": "TikTok",
        "lane": "competitors",
        "returned": 20,
        "status": "completed"
      },
      {
        "platform": "X",
        "lane": "conversations",
        "returned": 0,
        "status": "completed",
        "query": "schedule shared any app"
      },
      {
        "platform": "TikTok",
        "lane": "discover",
        "returned": 20,
        "status": "completed"
      },
      {
        "platform": "Instagram",
        "lane": "discover",
        "returned": 17,
        "status": "completed"
      },
      {
        "platform": "X",
        "lane": "conversations",
        "phase": "fill",
        "returned": 0,
        "status": "unavailable",
        "error_type": "RefreshBudgetExceeded",
        "query": "kiln scheduling",
        "collector": "xquik"
      },
      {
        "platform": "native",
        "lane": "competitors",
        "phase": "discovered_publishers",
        "status": "completed",
        "returned": 0,
        "accounts_verified": []
      }
    ],
    "conversation_query_yield": [
      {
        "query": "kiln scheduling",
        "platform": "X",
        "returned": 0,
        "irrelevant": 0,
        "accepted": 0,
        "status": "completed"
      },
      {
        "query": "kiln scheduling does anyone",
        "platform": "X",
        "returned": 0,
        "irrelevant": 0,
        "accepted": 0,
        "status": "completed"
      },
      {
        "query": "schedule shared any app",
        "platform": "X",
        "returned": 0,
        "irrelevant": 0,
        "accepted": 0,
        "status": "completed"
      },
      {
        "query": "kiln scheduling",
        "platform": "X",
        "returned": 0,
        "irrelevant": 0,
        "accepted": 0,
        "status": "unavailable"
      }
    ],
    "competitor_accounts": {
      "competitors_given": [],
      "competitors_discovered": [],
      "accounts_verified": [],
      "posts_collected": 0,
      "posts_accepted": 0
    }
  },
  "published_platform_counts": {
    "TikTok": 7,
    "Instagram": 6,
    "Reddit": 0,
    "X": 0
  },
  "issues": [
    "Instagram: media measurements could not be retrieved.",
    "X conversation expansion could not finish; existing checked results were kept.",
    "The evaluation service is unavailable. Try again shortly.",
    "This refresh reached its reservation limit. Independently checked sources are available.",
    "Some sources could not be evaluated; only independently checked results are shown."
  ]
}
```
