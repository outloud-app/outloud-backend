# Unified experimental research

## Implementation

One model session receives the normal desktop project context and researches Conversations, Competitors and For You. The experimental controller extends the existing unfiltered Conversations controller. Rediscovering a post adds search provenance to its record. A verified media original can be reused across sections without another direct lookup. Each section retains its own evidence and status.

| Section | Reused components | Experimental behavior |
| --- | --- | --- |
| Conversations | Customer-language prompt, advanced Exa, corrected native Reddit, objective source and date checks, automatic original retrieval | Receives the same project context and shared limits. A redundant native Reddit `scope: reddit` argument is normalized. X remains protected by the existing adapter capability checks. |
| Competitors | Public metadata reader, profile parser, native publisher collection inputs, media normalization | The agent discovers candidate product sites and supplies a direct or substitute relationship with a brief reason. The site's metadata establishes a product identity and an outbound link establishes the publisher account. The post's actual handle must match. Verified sites are recorded independently of original social publications. |
| For You | Existing Instagram hashtag and keyword inputs, TikTok video search inputs, original lookup inputs and observed engagement normalization | The agent chooses formats, audiences, and subjects. Indexed media is visible with its verification status. Native results retain available captions, engagement and supported previews. Missing metrics remain null. Media is labeled metadata-only when no video analysis ran. |

The three objectives use one model strategy and one deadline. The scheduler runs independent searches from the same model turn together and takes one queued operation per active section before cycling to the next. The Apify adapter still serializes actor starts to guard real spending. Gate and provider state are included with each turn, which removes the need for repeated state reads. The controller blocks exact repeat operations and repeated same-route purposes that produced no new evidence. The live trace preserves attempted searches, errors and raw provider counts for inspection.

In each section, a progress event includes the record and the section's current state as evidence arrives. A failed lookup leaves the indexed record visible and does not reset other sections. A section can finish independently. Cross-section reuse requires objective destination evidence. For example, a For You original can support Competitors when a verified product site links to the exact publisher, and an existing competitor original can be reused for For You with an explicit research purpose and observed engagement. A shared record remains one original for acquisition accounting.

The session counts one initial Exa opportunity for each unfinished section before another section can exhaust the allowance. The acquisition guard protects an initial actor start for an unserved section based on its least expensive available route. It releases that hold when the section finishes or starts its first actor. Each actor is checked for a supported provider-side spending limit. Gross reservations stay in the shared ceiling until the run closes. Terminal receipts can increase later, so the difference between a provisional charge and an actor cap is not recycled. Model usage is shared strategy expenditure. Acquisition is attributed to the section that paid for the original evidence.

## Desktop and scope

Both repositories started at the reviewed `develop` heads, Backend `72a464cfaa8e2b1059ddbc2aabd70fffb934019e` and macOS `e351ef0caa167a5e77c53cb0ec34defdcb822427`. The existing macOS client creates a project, starts a background research job, and polls versioned snapshots every 1.2 seconds. Its 150-second timeout applies to individual requests. The unified experiment publishes separate progress events from the local runner. It can inform a later versioned snapshot integration after the evidence has been reviewed. Existing desktop and production routes are untouched.

Offline verification exercised concurrency across all three objectives, verified publisher attribution, shared-original accounting, engagement and missing data, a failed original lookup, repeated-intent handling, section progress, independent completion, and delivery beyond 15. A separate offline replay checked all 42 Framebird Reddit originals and eight stored native media records. Two Instagram records passed the 90-day media window, while six Instagram and TikTok records were outside that window. Neither replay nor test data seeded the live run.

## Live input

Buttondown is an independently operated newsletter service. I selected it before searching social platforms. The ordinary onboarding answers were Web, Launched, the official public homepage, “Independent newsletter writers and small creative teams,” and the keywords `newsletter,email publishing,subscriber,email deliverability,mailing list`. I skipped competitors. The existing desktop metadata reader extracted the public page. I applied the desktop description transformation and froze the exact wired payload. Existing Backend publisher enrichment supplied context. The research context had empty problem, feature, competitor and watched-source fields. [Buttondown website](https://buttondown.com/) · [Frozen project input](agentic-buttondown-desktop-brief-2026-12-11.json) · [Publisher metadata](agentic-buttondown-publisher-metadata-2026-12-11.json)

The owner approved one live run of up to 420 seconds, 28 free OpenRouter requests, 15 keyless Exa searches and $1.70 from the existing Apify prepaid balance, including Instagram and TikTok. The preflight confirmed 50 remaining local OpenRouter requests under the dedicated PayWithWire key, 15 local Exa searches and approximately $1.874 prepaid on Apify. The actor metadata confirmed cap-compatible pricing for Reddit, TikTok and the existing Instagram search and publisher routes. No additional cash, evaluations or training calls were authorized.

## Live result

The benchmark was **incomplete across the three-section objective**. Conversations surpassed its usefulness target. Competitors and For You never reached original social acquisition. The agent made discovery calls for all three sections, with simultaneous search starts at approximately 127.69 seconds. It did not independently complete any section before the deadline. [Complete evidence](agentic-buttondown-unified-evidence-2026-12-11.md) · [Separate usefulness audit](agentic-buttondown-unified-audit-2026-12-11.md)

| Section | Raw search rows | Distinct deliveries | Verified originals | Confirmed useful | First evidence from research start | At stop |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| Conversations | 187 | 108 | 100 | 21 | Verified original at 45.945 s | Partial at 420.016 s |
| Competitors | 12 | 0 publications · 12 website leads | 0 | 0 | Websites from the first Exa query at about 133 s | Blocked at 420.016 s |
| For You | 12 | 12 indexed Instagram posts | 0 | 0 | Indexed reference at 133.463 s | Partial at 420.016 s |

Conversations discovered 66 records through Exa. Fifty originals came from automatic URL lookup and 50 came from native Reddit search. Some native originals were also independently indexed, so those source counts overlap with indexed discovery counts. Eight remained indexed only. One incomplete lookup left four without originals. Four other lookups were interrupted at the deadline. The search funnel excluded 43 duplicate, 35 malformed and one stale row. The 15th verified original arrived at 72.292 seconds. The trace encountered 54 subreddits across returned records and searched r/Newsletters explicitly. [Complete evidence and source locations](agentic-buttondown-unified-evidence-2026-12-11.md)

The model made 26 strategy requests, with 26 usage receipts and no additional planning or evaluation requests. All 15 Exa searches completed, 13 for Conversations and one for each other section. The controller blocked 81 repeated or unproductive operations before provider contact. Six attempts hit exhausted Exa capacity. Two native searches returned incomplete-operation errors and the last native search was interrupted by the deadline. There were zero Instagram, TikTok or X actor starts. Provider and model allowances were still available for native media. The trace shows repeated discovery requests where site verification, publisher collection and media lookup could have advanced the other sections.

| Stage | Measured time |
| --- | ---: |
| Publisher metadata extraction | 1.365 s |
| Project context preparation | 0.003024 s |
| Unified research execution | 420.016 s |
| End-to-end through initial reconciliation | 425.645 s |

The application-level target was approximately seven minutes for initial research across all three sections. This experiment reached its seven-minute research limit with partial results. End-to-end time includes preflight, metadata extraction, context preparation and initial receipt reconciliation. The read-only check of the final active actor occurred later. Its late data did not enter the experimental output.

### What the live run exposed

The researcher found recognizable customer circumstances around shifting away from a publishing platform, exporting an established subscriber list, starting a newsletter, inbox placement and building a new audience. It also repeated the same batch across many turns. The broader deliverability queries pulled in cold outreach and generic mail administration. The narrow native newsletter searches recovered useful creator requests alongside promotional posts. The target in Conversations came from a mix of direct platform problems and adjacent subscriber or monetization work. The run did not establish original-publication coverage for For You or Competitors.

I added a targeted recovery after this run started. When a turn contains only blocked repeat searches and a follow-up operation is available, the committed experimental runner temporarily surfaces the other available tools and points the model to the evidence it already acquired. The committed publisher check also treats multiple accounts on a single platform as ambiguous. Both changes passed offline verification. The benchmark reflects the code as it ran and provides no live proof for these follow-up changes. There was one paid acquisition session.

## Financial results

| Measure | Actual |
| --- | ---: |
| OpenRouter inference | $0 · 264,519 input tokens and 7,643 output tokens |
| Exa search | $0 · 15 searches |
| Conversations native search | $0.304 |
| Conversations original retrieval | $0.384 |
| Competitors native acquisition | $0 |
| For You native acquisition and media processing | $0 |
| Total settled acquisition | **$0.688** |
| Gross reservations | $1.320 across 22 starts of $0.06 |
| Outstanding at deadline and initial reconciliation | $0.060 |
| Outstanding after final confirmation | $0 |
| Unused portion of approved prepaid authority | $1.012 |
| Remaining Apify account prepaid capacity | Approximately $1.1854 |
| Remaining local OpenRouter daily capacity | 24 free requests |
| Remaining local Exa daily capacity | 0 searches |

At the deadline, the runner had provisionally recorded $0.328 in charges. Initial reconciliation showed $0.644 settled with a $0.060 reservation for one actor still running. A later read-only receipt check found all 22 runs terminal, including three timed out. Final receipts were $0.688. The final per-actor charges stayed within their limits and the $1.70 experiment ceiling. The account meter decreased by approximately $0.6882, which includes a small difference from the run receipts.

At the observed token volume, an illustrative production rate of $0.50 per million input tokens and $2.00 per million output tokens would cost **$0.148 for inference** and approximately **$0.836 including this run's acquisition**. These are assumed rates and exclude future media processing, infrastructure, and volume discounts. They do not set a credit price or imply that a complete three-section run would have the same cost.

## Executed queries and research intentions

Attempt numbers refer to the search tool trace. Blocked repetitions and exhausted-capacity attempts did not reach a provider. The Reddit actor used relevance sorting and the one-month window. Stored actor inputs confirm the query and scope on its eight starts. An interrupted search that completed after cutoff remains an interrupted operation for the live experiment.

| Attempt | Provider and scope | Exact query | Agent purpose | Raw rows | New results |
| ---: | --- | --- | --- | ---: | ---: |
| 1 | Apify · Reddit global | `newsletter platform migration difficult switching email service` | Find prospective customers frustrated with moving newsletters between platforms | — | Incomplete |
| 2 | Apify · Reddit global | `Buttondown newsletter alternative Substack migration` | Find conversations comparing Buttondown to other newsletter tools | 12 | 10 |
| 3 | Apify · Reddit global | `how to start newsletter email list independent writer` | Find prospective newsletter creators asking for platform recommendations | 12 | 11 |
| 4 | Apify · Reddit global | `email deliverability newsletter landing in spam` | Find writers struggling with newsletter email delivery problems | 12 | 12 |
| 9 | Exa · Reddit | `newsletter platform migration difficult switching email service Reddit` | Find prospective customers frustrated with moving newsletters between platforms | 12 | 9 |
| 10 | Exa · Reddit | `Buttondown newsletter alternative Substack migration Reddit` | Find conversations comparing Buttondown to other newsletter tools | 4 | 1 |
| 11 | Exa · Reddit | `how to start newsletter email list independent writer Reddit` | Find prospective newsletter creators asking for platform recommendations | 12 | 8 |
| 12 | Exa · Reddit | `email deliverability newsletter landing in spam Reddit` | Find writers struggling with newsletter email delivery problems | 12 | 10 |
| 13 | Exa · Reddit | `moving newsletter from Substack to another platform difficult export subscribers Reddit` | Find prospective customers frustrated with migrating newsletters away from Substack | 12 | 8 |
| 14 | Exa · product websites | `newsletter software independent writers small creative teams alternative to Substack` | Find comparable newsletter products and substitutes for Competitors section | 12 | 12 |
| 15 | Exa · Instagram or TikTok | `newsletter writing tips independent creator email list` | Find indexed TikTok and Instagram publications about newsletter creation for For You section | 12 | 12 |
| 16 | Exa · Reddit | `starting newsletter independent writer which platform should I use Reddit` | Find prospective newsletter creators asking for platform recommendations | 12 | 5 |
| 17 | Exa · Reddit | `newsletter emails going to spam deliverability independent writer Reddit` | Find writers struggling with newsletter email delivery problems | 11 | 6 |
| 49 | Exa · Reddit | `newsletter landing in spam Gmail deliverability independent writer Reddit` | Find writers struggling with newsletter email delivery problems | 4 | 0 |
| 52 | Exa · Reddit | `switching newsletter platforms export subscribers difficult Reddit` | Find prospective customers frustrated with moving newsletters between platforms | 10 | 5 |
| 60 | Exa · Reddit | `newsletter platform recommendation independent writer Reddit` | Find prospective newsletter creators asking for platform recommendations | 12 | 1 |
| 67 | Exa · Reddit | `switching newsletter platforms export subscribers difficult Reddit` | Find prospective customers frustrated with moving newsletters between platforms | 12 | 2 |
| 77 | Exa · Reddit | `newsletter migration nightmare lost subscribers Reddit` | Find writers describing failed attempts to move newsletter subscriber lists between platforms | 10 | 6 |
| 80 | Exa · Reddit | `newsletter platform migration export import subscribers failed Reddit` | Find prospective customers frustrated with moving newsletters between platforms | 4 | 0 |
| 99 | Apify · Reddit global | `newsletter platform recommendation independent writer` | Find prospective newsletter creators asking for platform recommendations | — | Incomplete |
| 102 | Apify · Reddit global | `switching newsletter platforms export subscribers difficult` | Find writers frustrated with moving newsletter subscriber lists between platforms | 12 | 6 |
| 107 | Apify · r/newsletters | `newsletter platform recommendation independent writer` | Find prospective newsletter creators asking for platform recommendations | 12 | 8 |
| 110 | Apify · r/newsletters | `switching newsletter platforms export subscribers difficult` | Find writers frustrated with moving newsletter subscriber lists between platforms | — | Interrupted |

Subreddits in returned evidence and provider results · r/ai_agents, r/antiai, r/askbrits, r/asterprivacy, r/atlanta, r/automation, r/azure, r/b2bemailing, r/b2bmarketing, r/beehiiv, r/bloggers, r/books, r/chase, r/claudecode, r/codex, r/coldemailing, r/crm, r/data_enrichment, r/digitalmarketing, r/domandaonesta, r/emaildeliverability, r/emailmarketing, r/emailprivacy, r/emailprospecting, r/fashion_design, r/foundersmarketing, r/galascribe, r/ghost, r/homeassistant, r/hubspot, r/indiehackers, r/internalcomms, r/kdp, r/leadgeninsiders, r/mailchimp, r/museagent, r/newslettergrowth, r/newsletters, r/outboundb2b, r/politics, r/productmarketing, r/protonmail, r/quickbooks, r/scams, r/selfpublish, r/smtpmaster, r/substack, r/sysadmin, r/television, r/thehybridsai_humanity, r/tmobile, r/tradingview, r/virginmedia, r/webflow.

## Effective model input

```json
{
  "name": "Buttondown — Newsletter software for people like you",
  "platform": "Web",
  "status": "launched",
  "url": "https://buttondown.com/",
  "description": "Buttondown\nNewsletter software for people like you. Everyone from Pulitzer Prize winners and Fortune 500s to study groups and first-time authors love Buttondown.\nWhy is running a newsletter so hard?. Buttondown is the last email platform you'll switch to.. The last email platform you'll migrate to.. And we're here to help.. Busy? Let us handle it.\nPublisher details: Buttondown — Newsletter software for people like you Buttondown Newsletter software for people like you. Everyone from Pulitzer Prize winners and Fortune 500s to study groups and first-time authors love Buttondown. Why is running a newsletter so hard? Buttondown is the last email platform you'll switch to. The last email platform you'll migrate to. And we're here to help. Busy? Let us handle it.",
  "category": "other",
  "audience": "Independent newsletter writers and small creative teams.",
  "problem": "",
  "features": [],
  "competitors": [],
  "keywords": [
    "newsletter",
    "email publishing",
    "subscriber",
    "email deliverability",
    "mailing list"
  ]
}
```

## Verification and remaining limitation

The Backend suite passed 526 tests. The combined runner remains experimental. The single live run established Conversations usefulness on the unfamiliar product and demonstrated independent discovery progress across all three lanes. It did not establish that the agent can consistently move from discovery into For You retrieval and competitor-publisher collection, or complete the three-section workload within the performance target.
