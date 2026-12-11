# Customer-language search experiment

December 11, 2026. The unfiltered controller used the frozen Outloud brief and Mapped Vision’s existing free Nemotron account. It started with no results, URLs, queries, or communities. The prompt directed it to search from the customer’s circumstances, and the runner recorded blocked repeat searches separately from the tool-call budget. API Dojo’s demo-only native X channel was paused. Reddit’s native searches used relevance sorting and the one-month window.

The [complete evidence report](agentic-unfiltered-customer-search-evidence-2026-12-11.md) contains all 104 delivered records in acquisition order, with original text for all 100 verified posts. The other four remained indexed at the deadline. The [separate usefulness review](agentic-unfiltered-customer-search-audit-2026-12-11.md) records 15 confirmed Conversations. All records remain in the evidence report.

| Acquisition and runtime | Result |
| --- | ---: |
| Wall time | 420.002 seconds |
| Strategy requests | 19, with 18 usage receipts and one interrupted at the deadline |
| Reported model tokens | 106,268 input and 5,630 output |
| Semantic evaluations | 0 |
| Raw search rows | 143 |
| Distinct eligible records | 104 |
| Indexed discoveries | 49 |
| Verified original posts | 100 |
| Duplicate rows excluded | 11 |
| Malformed rows excluded | 27 |
| Unavailable rows excluded | 1 |
| Stale rows excluded | 0 |

Native searches supplied 56 originals. Automatic lookup supplied 44 originals from indexed discoveries. One Exa discovery was also verified through native search. All delivered records point to Reddit. The agent ran scoped Reddit searches in r/entrepreneur, r/indiedev, r/indiehackers, r/saas, r/sideproject, and r/solopreneur.

## Exact searches sent to providers

Exa received the following exact queries in the `communities` scope. It used global Reddit discovery with the freshness filter.

| Exact Exa query | Raw rows | New distinct records |
| --- | ---: | ---: |
| `indie developer marketing research where customers talk Reddit X manual searching` | 10 | 8 |
| `indie developer how do I find where my customers hang out online manual research` | 10 | 6 |
| `how do I find where my potential customers are talking about my product idea` | 4 | 1 |
| `bootstrapped founder manually searching social media to find customer conversations` | 10 | 7 |
| `software developer spending too much time finding where customers talk about their problem` | 10 | 8 |
| `indie hacker how do I find my target audience conversations Reddit Twitter` | 4 | 0 |
| `indie developer struggling to find where potential customers discuss problems online` | 4 | 0 |
| `indie developer how do I find where potential customers talk about their problems without spending all day searching social media` | 4 | 0 |
| `bootstrapped founder tired of manually checking Reddit and Twitter to see if anyone is discussing their product idea` | 10 | 8 |
| `indie developer how do I find where my customers are talking about their problems without spending all day searching social media` | 10 | 7 |
| `indie software developer how do I find where potential customers discuss their problems online without spending hours manually searching social media` | 10 | 4 |

Apify’s stored inputs confirm the following native searches.

| Scope | Exact native query | Raw rows | New distinct records | Outcome |
| --- | --- | ---: | ---: | --- |
| Reddit · global | `how do I find where my potential customers are talking about my product idea` | 0 | 0 | Timed out |
| X · Raven | `indie hacker marketing research finding customer conversations social media` | 0 | 0 | Adapter unavailable to the runner |
| Reddit · r/indiehackers | `how do I find where potential customers are talking about problems my software could solve` | 0 | 0 | Timed out |
| Reddit · r/indiedev | `how do I find where my customers are talking about their problems` | 0 | 0 | Timed out |
| Reddit · r/solopreneur | `spending too much time manually searching Reddit Twitter for customer feedback` | 10 | 10 | Completed |
| Reddit · r/saas | `where do I find my target audience conversations online` | 10 | 9 | Timed out with partial results |
| Reddit · r/sideproject | `how do I know if people are talking about my product idea online` | 10 | 10 | Completed |
| Reddit · r/entrepreneur | `spending hours searching social media for customer feedback and conversations` | 10 | 10 | Completed |
| Reddit · r/sideproject | `how do I find where my customers are talking about their problems` | 7 | 6 | Timed out with partial results |
| Reddit · r/indiehackers | `how do I find where my customers are talking about their problems without manually searching social media all day` | 10 | 10 | Completed |

## Search behavior and limits

Eighteen of the previous run’s 21 posts were first found by queries centered on software categories or features. This run increasingly used questions in the customer’s own words and reached more communities. It still concentrated on where customers talk and the time spent searching for them. The controller rarely used distinct circumstances such as failed launches or unsuccessful promotion to drive different queries. Several matching sources were showcases, general advice, or unrelated posts. The unfiltered report retained those records for inspection.

The previous run blocked 28 repeats and exhausted the 40-tool limit. This run blocked 29 repeats before they reached a provider. With repeats recorded separately, 32 tools counted toward the limit and the run continued until its seven-minute deadline. Seven Exa requests were rejected locally because they paired `communities` scope with a subreddit field. There were no API Dojo runs. One Raven start and two X tool outcomes marked unavailable produced no eligible results.

## Expenditure and allowances

OpenRouter charged $0. Exa executed 11 searches, with 30 left in the local daily allowance. The Mapped Vision local ledger had 24 free strategy requests remaining after the run. The Apify account had approximately $2.162 left in prepaid capacity.

Apify’s final actor receipts totaled **$0.675** across this run, comprising $0.297 for search and $0.378 for original lookups. The runner saw $0.277 settled and $0.10 reserved at its deadline. Later provider receipts exceeded this run’s configured $0.65 sub-cap by $0.025. Combined final receipts for the two runs were $0.938 against the previously approved $1 prepaid allowance. The final receipt check found all 24 actor runs terminal. The delivered evidence retains the original deadline status for the four interrupted lookups.
