# Unfiltered Conversations search experiment

December 11, 2026. The local report exposes all 86 distinct indexed results from the Dahir discovery run. It joins the 27 verified originals by platform identity and includes each result’s search queries, purposes, available text, publication date, community, URL, and retrieval status. Previous model decisions are attached as metadata. The export used saved files with zero new inference and zero new acquisition.

| Saved acquisition funnel | Count |
| --- | ---: |
| Raw search rows | 132 |
| Recorded indexed search observations | 125 |
| Duplicate observations across searches | 39 |
| Rows excluded upstream without a retained reason | 7 |
| Distinct indexed results exported | 86 |
| Verified originals | 27 |
| Original lookups that timed out | 4 |
| Deleted or removed original | 1 |
| Original lookups never attempted | 54 |

The historical export uses the evidence and eligibility recorded at the time of the original collection. The older trace did not distinguish the seven adapter exclusions as stale, malformed, or another reason. A saved read-only dataset audit established the deleted or removed status for one requested post. Both the 54 historically promising and 32 historically irrelevant leads appear in the report.

## Run the experiment

```sh
.venv/bin/python scripts/research/verify-agentic.py \
  --replay-unfiltered artifacts/agentic-root-cause-dahir-discovery.json \
  artifacts/agentic-root-cause-dahir-original-audit.json \
  --output artifacts/agentic-unfiltered-saved.json \
  --markdown artifacts/agentic-unfiltered-saved.md

.venv/bin/python scripts/research/verify-agentic.py \
  --public-brief docs/agentic-outloud-public-brief.json --unfiltered \
  --output artifacts/agentic-unfiltered-live.json \
  --markdown artifacts/agentic-unfiltered-live.md
```

The model receives the full public brief and independently chooses queries, platforms, and scopes. It can use recent search results to improve the next query. The report keeps all distinct, eligible results in acquisition order. A separate automated retrieval step attempts authorized originals in acquisition order and records failures or unavailable routes without removing their indexed excerpts. A confirmed stale original moves to the objective exclusions. Indexed dates remain index hints until original verification.

The unfiltered report records provider and controller counts, exact executed queries, available search purposes, scope mismatches, duplicates, malformed or stale rows, model usage, elapsed time, original retrieval attempts, and settled receipts where applicable. The existing qualified mode remains the default experimental mode. The unfiltered output is an evidence report and does not publish to the product.

## Fresh-run status

The existing Dahir OpenRouter credential authenticated at preflight. The local ledger had zero free requests remaining. Exa had 41 operations remaining under its local daily limit. This run has $0 of newly authorized prepaid acquisition, and the program exited before inference or search. The fresh search-precision audit remains pending because there is no fresh corpus. The earlier provider evidence includes an HTTP 403 from the public Reddit original route and an empty result from the authorized X direct lookup.

Offline fixtures verify that promotional and short posts survive, valid off-scope indexed results remain visible, malformed and stale records are counted, automatic retrieval does not require a semantic selection, and all 120 eligible results appear in a run.
