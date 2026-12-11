# Unfamiliar-product Conversations benchmark

December 11, 2026. This is one fresh unfiltered Conversations run on Backend develop, based on `af6c120ed508e5d90c0fe294fb6005a9752c78e0`. The run began with an empty evidence set. The experiment received zero seeded queries, communities, social posts or competitors. Original lookup ran automatically. Every distinct record that passed identity and recency checks is published in acquisition order. [Complete evidence](agentic-framebird-evidence-2026-12-11.md) · [Separate usefulness audit](agentic-framebird-audit-2026-12-11.md)

## Desktop initialization

The tested product was Framebird, a launched web app for organizing creative media and sharing work with reviewers. Its public documentation confirms that the review workflow supports video. The first candidate, Kollaborate, returned HTTP 422 from the existing desktop reader and asked for a short description. To retain the requested link-based flow with only the specified customer answers, I selected Framebird before any social search or inference. [Framebird public site](https://framebird.io/) · [Publisher guide](https://framebird.io/help/general/what-is-framebird)

| Desktop prompt | Input |
| --- | --- |
| Platform | Web |
| Launch status | Launched |
| Public product URL | https://framebird.io/ |
| Who is it for? | Freelance video editors and small production teams. |
| Research keywords | `video editing,client feedback,video review,revision,approval` |
| Competitors | Skipped |

I read the macOS onboarding and `ResearchBrief` implementation at `e351ef0caa167a5e77c53cb0ec34defdcb822427`. I invoked the actual Backend `desktop_metadata` handler locally with an already-established request identity and an isolated cache. This reproduces the public extraction behind **Read my app**. The benchmark did not launch the macOS UI or call the production project endpoint. The desktop description transformation joined the returned subtitle, description and first six headings. The app supplied the default category `other` and an empty followed-source list. I froze the exact ten-field wire payload before the run. [Frozen desktop payload](agentic-framebird-desktop-brief-2026-12-11.json) · [Complete metadata response](agentic-framebird-publisher-metadata-2026-12-11.json)

The runner passed the validated payload and returned publisher metadata to the same `research_project` enrichment used by the existing Backend. The effective description included Backend-generated **Publisher details** from the extracted headings. The Backend supplied an empty `problem` string and an empty `features` list. The metadata response records public publisher profiles. The research context contains no seeded social URLs.

### Unlaunched compatibility check

The offline fixture used **Stockroom Notes**, a Web project with status `unlaunched`, an empty URL, the description “Keep a shared record of stock counts and handoffs across shop shifts,” the audience “Independent shop managers and stockroom staff,” and the keywords `stock count,inventory,shift handoff`. Competitors were skipped. The same Backend initialization accepted the payload and preserved the user-written description, empty problem and empty features. It needed no metadata, acquisition or inference.

## Acquisition and execution

The run delivered **69 distinct eligible Reddit records**, including **42 verified originals** and **27 indexed-only discoveries**. The separate audit confirmed **10 useful Conversations** against a target of 15. The agent reached the 15th verified original in 63 seconds. That milestone counts publication verification.

| Measure | Observed result |
| --- | --- |
| Raw search rows | 135 |
| Distinct eligible deliveries | 69 |
| Verified originals | 42 · 32 looked up from Exa discoveries and 10 returned directly by the native Reddit search |
| Exa discoveries | 59 distinct eligible records · 32 later verified and 27 indexed only |
| Excluded search rows | 36 duplicates, 28 malformed, 2 stale, 0 reported unavailable |
| Indexed-only statuses | 4 originals lost to an incomplete actor run and 23 blocked by the prepaid reservation guard |
| Original retrieval batches | 15 considered, including 9 actor starts · 8 successful and 1 timed out |
| Successful search operations | 16 · 15 Exa and 1 native Reddit |
| Blocked repeat operations | 20 · all recorded as exact normalized repeats before provider contact |
| Invalid tool operations | 4 · the agent passed an unexpected `scope` field to `search_reddit` |
| Other search operations blocked locally | 4 at the Exa cap and 5 at the Apify reservation guard |
| Strategy inference | 20 attempted and 20 reported responses · 104,243 input tokens and 4,097 output tokens · $0 |
| Other model use | 0 evaluation, planning or retry requests |
| State reads | 7 tool calls · 5 consecutive during the run |
| Stop reason | Model request limit, with 20 requests used |
| Provider failures | One original-lookup actor timed out. There were no inference errors or failed Exa responses in the trace. |

The first verified original appeared at 19.586 seconds. The two title-only verified originals are retained with their empty body. No indexed record was later excluded as a stale or malformed original. A missing original never removed its eligible indexed record.

| Stage | Elapsed time |
| --- | ---: |
| Publisher metadata extraction | 1.385 s |
| Context preparation | 0.002742 s |
| First indexed discovery | 13.709 s |
| First verified original | 19.586 s |
| Fifth verified original | 24.607 s |
| Tenth verified original | 33.985 s |
| Fifteenth verified original | 63.077 s |
| Research execution | 188.639 s |
| End-to-end benchmark | 193.782 s |

Result milestones are relative to research start. End-to-end timing adds the selected product's measured extraction to the runner's wall time through receipt reconciliation. It excludes the interval between preparing and launching the benchmark, the unsuccessful link candidate, later read-only checks and report writing. This was a local benchmark of the existing experimental controller. It does not establish completion within the macOS client's 150-second request timeout.

## Provider usage and settlement

| Allowance or expenditure | Before | Consumed | Remaining |
| --- | ---: | ---: | ---: |
| OpenRouter local daily free request allowance | 24 | 20 | 4 |
| Exa local daily allowance | 30 | 15 | 15 |
| Apify account prepaid capacity | $2.161763 | $0.288 in actor receipts | $1.873711 reported by the account |
| Apify benchmark prepaid authority | $0.70 | $0.288 | $0.412 unused at close |

The runner used the previously authorized free model `nvidia/nemotron-3.5-super-vl:free`, the existing keyless Exa route and the existing Apify account. OpenRouter verified free pricing and tool support. It did not expose an account-wide remaining request count. Exa reached the experiment cap. No new credits or accounts were used.

At stop, ten actor starts accounted for **$0.60 gross reserved** under the **$0.65 cumulative start ceiling** and **$0.05 held in headroom**. Apify recorded the requested $0.06 per-start cap on all ten runs. The runner's provisional receipts showed **$0.100 settled** and **$0.000 outstanding reservations**. The conservative gross ceiling continued to count every start despite those early settlements. The first reconciliation and later read-only checks both showed **$0.288 final actor charges**. Nine original-lookup actors accounted for $0.244 and the one native search cost $0.044. All ten receipts were terminal. The $0.188 upward revision was absorbed without additional starts. The account meter ticked up by approximately $0.2880527. That includes a small difference from the sum of the receipts without a per-actor attribution. All charges were within the approved cap. [Apify actor spending controls](https://docs.apify.com/api/client/js/reference/2/interface/ActorStartOptions)

## Research strategy and diversity

The agent searched for access and delivery friction around password-protected links, difficulty giving and applying vague or timecoded revision notes, feedback scattered across email and text, and how small teams organize files and present galleries. It investigated Vimeo, Google Drive and Dropbox as existing workarounds. Its media-organization searches first looked at storing and sharing files, then moved toward shared galleries and approvals. The most approval-specific query was blocked by the Exa cap. The publisher description gave the agent broad storage and gallery context.

The early queries covered more customer circumstances than the previous Outloud run, which repeatedly investigated where customers talk online. The new run also had fewer blocked repeats, 20 compared with 29, while using 20 model requests compared with 19. The two runs concerned different products, so the effect of the prompt or feedback change remains uncertain. Four repeated Exa queries ran again at a higher requested depth and added zero new records. The agent often reused the same purpose with slightly different words. Underexplored circumstances included feedback on an outdated draft, resolving overlapping stakeholder requests, waiting for final sign-off and getting permission to share review links. [Prior Outloud experiment](agentic-unfiltered-customer-search-2026-12-11.md)

Exa produced both useful audience threads and broad lexical matches. The file-organization rewording at attempt 9 returned no new records. Attempt 20 moved to timecoded notes and found seven new records. Attempt 31 moved to scattered messages and found ten, primarily from cross-industry communities. When Exa hit 15 searches, the agent attempted native Reddit in communities it had discovered. The one executed scoped search returned ten original posts, all from r/VideoEditing, about editing or peer critique with little evidence of client-review needs. Five other scoped search attempts were blocked by the prepaid guard. Community selection alone did not make that executed result set precise.

The agent used the audience and several plausible situations from the publisher context. A general failure to understand the product is therefore unproven. The observed concentration is consistent with the model repeatedly defaulting to a few templates, and the controller's recent results included off-topic examples. A permissive native relevance match and broad Exa retrieval also returned off-topic material from precise questions. The approved caps limited recovery, especially after repeated Exa calls and automatic lookups consumed their reservations. This run provides no causal test that separates the relative contribution of prompt, model and provider.

There were zero X calls or results. The defective API Dojo route remained paused. No scoped Exa call happened in the live trace, so alias normalization was exercised in a test fixture. Neither observation proves a change in X capability or in Exa's live scoped-search quality.

### Communities

The only completed community-targeted search was in **r/VideoEditing**. The agent attempted r/VideoEditors, r/VideoProduction, r/Premiere and r/Videography, where the reservation guard blocked provider contact. All 15 Exa calls used global Reddit scope. The product brief supplied none of these communities.

Discovered in returned records or structured provider results (47) · r/ai_agents, r/aidictationapp, r/aidiscussion, r/architects, r/askmanagers, r/best_passwordmanager, r/bestofredditorupdates, r/claudeai, r/claudecode, r/cloudflare, r/documentaryfilmmaking, r/editors, r/fictionwriting, r/graphic_design, r/hireaneditor, r/hobbydrama, r/libraries, r/logodesign, r/managers, r/masseffect, r/millennials, r/msp, r/obsidianmd, r/office365, r/openwebui, r/photography, r/politics, r/powerplatform, r/premiere, r/productivityhq, r/prusa3d, r/recruitmentagencies, r/selfhosted, r/socialmediamanagers, r/sysadmin, r/todoist, r/ugccreators, r/ukjobs, r/unethicallifeprotips, r/userexperiencedesign, r/videoediting, r/videoeditors, r/videography, r/videoproduction, r/weddingvideography, r/work, r/youtubedl.

### Exact executed queries and purposes

Attempt numbers are the order in which the runner logged search calls. Parallel calls can finish in a different order. Exa searched Reddit with a rolling publication-date cutoff and returned structured date hints. The native search used relevance sorting, a one-month window and no overriding explicit date fields, confirmed in the stored actor input.

| Attempt | Provider and scope | Exact executed query | Agent purpose | Requested | Raw | Added |
| ---: | --- | --- | --- | ---: | ---: | ---: |
| 1 | Exa · Reddit global | `how to share video with client for feedback without Vimeo password` | Find freelance video editors describing the difficulty of getting clear client feedback on media files | 8 | 8 | 7 |
| 2 | Exa · Reddit global | `client keeps sending vague feedback on video edits how do you handle revisions` | Find conversations about unresolved frustration with unclear client revision requests | 8 | 8 | 7 |
| 3 | Exa · Reddit global | `best way to organize video project files and share with small team` | Find freelance editors and small production teams looking for a central place to archive and present media | 8 | 8 | 8 |
| 7 | Exa · Reddit global | `how to send video edits to client for review without password protected Vimeo` | Find freelance video editors describing the difficulty of getting clear client feedback on media files | 10 | 8 | 2 |
| 8 | Exa · Reddit global | `client sends vague feedback on video edits how do you handle revisions` | Find conversations about unresolved frustration with unclear client revision requests | 10 | 10 | 4 |
| 9 | Exa · Reddit global | `best way to organize video project files and share with small production team` | Find freelance editors and small production teams looking for a central place to archive and present media | 10 | 10 | 0 |
| 10 | Exa · Reddit global | `how do you share video edits with clients for feedback without Vimeo` | Find freelance video editors describing difficulty getting clear client feedback on media files | 10 | 10 | 6 |
| 20 | Exa · Reddit global | `how do you collect timecoded comments from clients on video edits` | Find freelance editors describing difficulty getting precise, timestamped client feedback on media | 10 | 10 | 7 |
| 21 | Exa · Reddit global | `freelance video editor client feedback process Google Drive Dropbox Vimeo review` | Find conversations about current workarounds for sharing edits and collecting client notes | 10 | 6 | 2 |
| 22 | Exa · Reddit global | `small production team media asset organization client gallery sharing workflow` | Find small teams looking for a central place to archive, present, and get approval on creative assets | 10 | 10 | 6 |
| 23 | Exa · Reddit global | `how do you share video edits with clients for feedback without Vimeo` | Find freelance video editors describing difficulty getting clear client feedback on media files | 12 | 12 | 0 |
| 24 | Exa · Reddit global | `how do you collect timecoded comments from clients on video edits` | Find freelance editors describing difficulty getting precise timestamped client feedback on media | 12 | 4 | 0 |
| 25 | Exa · Reddit global | `freelance video editor client feedback process Google Drive Dropbox Vimeo review` | Find conversations about current workarounds for sharing edits and collecting client notes | 12 | 5 | 0 |
| 26 | Exa · Reddit global | `small production team media asset organization client gallery sharing workflow` | Find small teams looking for a central place to archive present and get approval on creative assets | 12 | 4 | 0 |
| 31 | Exa · Reddit global | `client keeps sending video feedback in emails texts and scattered notes how do you keep track` | Find freelance editors describing fragmented client feedback across multiple channels | 10 | 10 | 10 |
| 34 | Apify · r/videoediting | `client feedback scattered email text screenshots video edits` | Find freelance editors describing fragmented client feedback across multiple channels | 12 | 12 | 10 |

Attempts 4–6, 11–19, 27–30 and 38–41 repeated earlier operations and were blocked before provider contact. Attempts 46–49 included the unsupported `scope` field on the native Reddit tool and failed validation. The trace retained the invalid field name. The following other proposed searches were likewise blocked locally.

| Attempt | Requested scope | Proposed query | Agent purpose | Local limit |
| ---: | --- | --- | --- | --- |
| 32 | Reddit global | `freelance video editor tired of clients saying I don't like it but can't explain what to change` | Find editors describing vague client revision requests and unclear feedback | Exa session cap |
| 33 | Reddit global | `small production team needs one place to share video galleries with clients and get approvals` | Find small teams looking for a centralized client review and approval workspace | Exa session cap |
| 35 | r/videoeditors | `how do you share rough cuts with clients for notes` | Find editors describing current workarounds for sharing edits and collecting client notes | Apify cumulative reservation cap |
| 36 | r/videoproduction | `client says I don't like it but can't explain what to change video` | Find editors describing vague client revision requests and unclear feedback | Apify cumulative reservation cap |
| 37 | r/premiere | `one link to share video gallery with client approval` | Find small teams looking for a centralized client review and approval workspace | Apify cumulative reservation cap |
| 42 | Reddit global | `freelance video editor client feedback email text messages screenshots scattered hard to track revisions` | Find freelance editors describing fragmented client feedback across multiple channels | Exa session cap |
| 43 | Reddit global | `small production team share video gallery with client one link approval notes` | Find small teams looking for a centralized client review and approval workspace | Exa session cap |
| 44 | r/videoproduction | `client feedback scattered email text screenshots video edits` | Find freelance editors describing fragmented client feedback across multiple channels | Apify cumulative reservation cap |
| 45 | r/videography | `how do you share rough cuts with clients for notes` | Find editors describing current workarounds for sharing edits and collecting client notes | Apify cumulative reservation cap |

### Exact model context

The frozen desktop payload and publisher response above preserve the original inputs. This is the effective project context delivered to the agent after existing Backend normalization and enrichment.

```json
{
  "name": "Framebird - Organize and share Media better",
  "platform": "Web",
  "status": "launched",
  "url": "https://framebird.io/",
  "description": "Framebird\nShare your Media in impressive Galleries and receive more precise feedback to complete your projects faster and more efficiently. Start sharing your Media today. It's free!\nYour Creative Command Center. Used by the World's Biggest Brands, Creators & Professionals. One home for PhotosPhotos. Archive your files.. One home for everything.. Simplify your workflow.\nPublisher details: Framebird - Organize and share Media better Framebird Share your Media in impressive Galleries and receive more precise feedback to complete your projects faster and more efficiently. Start sharing your Media today. It's free! Your Creative Command Center Used by the World's Biggest Brands, Creators & Professionals One home for PhotosPhotos Archive your files. One home for everything. Simplify your workflow. Stay organized. Share and present creative assets beautifully and securely. Collaborate Better with Framebird Share with one URL Make it yours Private and secure.",
  "category": "other",
  "audience": "Freelance video editors and small production teams.",
  "problem": "",
  "features": [],
  "competitors": [],
  "keywords": [
    "video editing",
    "client feedback",
    "video review",
    "revision",
    "approval"
  ]
}
```

## Verification

The Backend suite passed 521 tests. Offline coverage included launched and unlaunched initialization, safe Exa normalization and cap enforcement, duplicate feedback, provider errors, later receipts and delivery beyond 15. Code changes are limited to the experimental controller, its runner and provider safeguards. macOS, billing, subscriptions and the production research routes were outside the implementation scope.
