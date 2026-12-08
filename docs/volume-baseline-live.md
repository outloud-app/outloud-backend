# Watchers live-service baseline

21 November 2026. Wire Networks collector access verified. The local service was in live native mode. The ledger limited additional reservations to $0.00. The fresh pipeline invocation reused prior evidence and hit budget refusals. These counts cannot establish fresh provider yield.

| Path | For You | Competitors | Conversations | Reddit | X |
|---|---:|---:|---:|---:|---:|
| Desktop saved workspace | 26 | 28 | 24 | 16 | 8 |
| Fresh pipeline invocation | 26 | 11 | 3 | 1 | 2 |

## Native collections

```json
[
  {
    "platform": "TikTok",
    "lane": "discover",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "Instagram",
    "lane": "discover",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "Instagram",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "TikTok",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "X",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "Technical Analysis"
  },
  {
    "platform": "TikTok",
    "lane": "discover",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "Instagram",
    "lane": "discover",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "TikTok",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "TikTok",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "Reddit",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "Technical Analysis"
  },
  {
    "platform": "Instagram",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "Instagram",
    "lane": "competitors",
    "returned": 0,
    "status": "unavailable",
    "http_status": null
  },
  {
    "platform": "X",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "mac productivity"
  },
  {
    "platform": "X",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "desktop applications"
  },
  {
    "platform": "Reddit",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "mac productivity"
  },
  {
    "platform": "Reddit",
    "lane": "conversations",
    "returned": 0,
    "status": "unavailable",
    "http_status": null,
    "query": "desktop applications"
  },
  {
    "platform": "X",
    "lane": "conversations",
    "phase": "fill",
    "returned": 0,
    "status": "unavailable",
    "error_type": "BudgetExceeded",
    "query": "Technical Analysis",
    "collector": "xquik"
  },
  {
    "platform": "Reddit",
    "lane": "conversations",
    "phase": "fill",
    "returned": 0,
    "status": "unavailable",
    "error_type": "BudgetExceeded",
    "query": "subreddit:daytrading self:true Technical Analysis"
  },
  {
    "platform": "native",
    "lane": "competitors",
    "phase": "discovered_publishers",
    "status": "completed",
    "returned": 0,
    "accounts_verified": []
  },
  {
    "platform": "TikTok",
    "lane": "competitors",
    "phase": "publisher_fill",
    "returned": 0,
    "status": "unavailable",
    "error_type": "BudgetExceeded"
  }
]
```

## Conversation query yield

```json
[
  {
    "query": "Technical Analysis",
    "platform": "X",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "Technical Analysis",
    "platform": "Reddit",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "mac productivity",
    "platform": "X",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "desktop applications",
    "platform": "X",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "mac productivity",
    "platform": "Reddit",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "desktop applications",
    "platform": "Reddit",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "Technical Analysis",
    "platform": "X",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  },
  {
    "query": "subreddit:daytrading self:true Technical Analysis",
    "platform": "Reddit",
    "returned": 0,
    "irrelevant": 0,
    "accepted": 0,
    "status": "unavailable"
  }
]
```

## Saved workspace refresh coverage

```json
{
  "Instagram": {
    "collected": 61,
    "evaluated": 36,
    "accepted": 27,
    "pending_evaluation": 25,
    "status": "has_matches"
  },
  "TikTok": {
    "collected": 53,
    "evaluated": 13,
    "accepted": 9,
    "pending_evaluation": 40,
    "status": "has_matches"
  },
  "X": {
    "collected": 75,
    "evaluated": 71,
    "accepted": 2,
    "pending_evaluation": 4,
    "status": "has_matches"
  },
  "Reddit": {
    "collected": 53,
    "evaluated": 47,
    "accepted": 2,
    "pending_evaluation": 6,
    "status": "has_matches"
  }
}
```

## Fresh pipeline rejection histogram

```json
{
  "The quoted evidence is not itself an unresolved request or frustration.": 4,
  "Competitor engagement is too low or could not be verified.": 8,
  "For You contains native short-form media; text posts belong in Conversations only when an actual need is evidenced.": 14,
  "Semantic evaluation rejected the problem match.": 25,
  "Semantic evaluation is required but absent.": 10,
  "Competitors requires evidenced first-party publication and a competing product; reviews are excluded.": 1,
  "Discover videos require at least 1,000 measured views or plays.": 2,
  "Builder wording alone does not establish a same-job competitor.": 1,
  "No current unresolved audience need is evidenced.": 3
}
```

## Evaluation failures

```json
{
  "BudgetExceeded": 3
}
```

## Reservations

| Check | Maximum additional | Before | After |
|---|---:|---:|---:|
| Watchers desktop | $0.00 | $100.00 | $100.00 |
| KilnQueue desktop stream | $0.00 | $100.00 | $100.00 |
| Watchers fresh pipeline | $0.00 | $100.00 | $100.00 |

## December 8 paid live refresh

Watchers returned 31 For You, 12 Competitors and five Conversations (four Reddit, one X). The final buyer-intent correction removed one developer solicitation on offline replay. The [December verification](volume-verification-2026-12-08.md) records the comparable results for all three projects. The [Watchers review](review-watchers.md#december-8-live-verification) includes collection, yield and rejection records.
