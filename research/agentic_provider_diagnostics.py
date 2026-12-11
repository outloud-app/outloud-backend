"""Small provider controls that run without a model or a production research session."""
import time

import httpx

from agentic_providers import ApifyPrepaidSearch, ProviderFailure, PublicConversationSources, original_key
from agentic_providers import attach_run, reddit_relevance_input, visible_originals
from native_conversations import normalize, search_input

EXA_CONTROLS = (
    ('first_customers', 'I launched my own indie software app but still have no paying customers. What did you try to get your first users?', 'reddit', None),
    ('distribution', 'Independent software developer describes their own unsuccessful efforts to market a side project and asks where to reach likely users', 'reddit', None),
    ('audience_channels', 'Solo software founder cannot work out where people who need the app spend time or where to post about it', 'reddit', 'indiehackers'),
    ('content_creation', 'Indie app builder describing an unresolved problem deciding what promotional content to create about their own app', 'x', None),
)

REDDIT_CONTROLS = (
    ('same_query_new', 'first customers indie app', None, False),
    ('same_query_relevance', 'first customers indie app', None, True),
    ('unrelated_relevance', 'repair leaking kitchen tap', None, True),
    ('scoped_relevance', 'first paying customers', 'indiehackers', True),
)


async def diagnose_exa(client, *, advanced=True):
    sources = PublicConversationSources(client)
    results = []
    for label, query, scope, community in EXA_CONTROLS:
        started = time.monotonic()
        try:
            output = await sources.search_web(query, scope, 6, community, diagnostics=True, advanced=advanced)
        except (ProviderFailure, httpx.HTTPError, ValueError, RuntimeError) as error:
            output = {'error': str(error) if isinstance(error, ProviderFailure) else type(error).__name__}
        results.append({'label': label, 'query': query, 'scope': scope, 'community': community,
                        'seconds': round(time.monotonic()-started, 3), **output})
        if output.get('error') in ('exa: http_429', 'exa: local_daily_limit'):
            break
    unique = {original_key(lead['url']) for result in results for lead in result.get('leads', [])}
    return {'mode': 'independent_keyless_exa', 'structured_date_filter': advanced, 'operations': results,
            'unique_indexed_originals': len(unique), 'model_requests': 0,
            'live_originals_retrieved': 0, 'qualified_conversations': 0, 'incremental_cash_usd': 0}


async def diagnose_apify(client, token, allowance, originals):
    # This entry point is called only with a separately approved prepaid cap.
    native = ApifyPrepaidSearch(client, token, allowance)
    preflight = await native.preflight()
    controls, direct = [], []
    actor = 'harshmaur~reddit-scraper'
    for label, query, community, relevance in REDDIT_CONTROLS:
        scoped = f'subreddit:{community} '+query if community else query
        payload = search_input(scoped, 4, 'Reddit')
        if 'searchTerms' not in payload:
            raise ProviderFailure('apify', 'historical_reddit_actor_not_configured')
        if relevance:
            payload = reddit_relevance_input(payload)
        started = time.monotonic()
        try:
            rows, raw, receipt = await native.run_dataset(actor, 'diagnostic-reddit-search', .10,
                                                          payload, 4, 'Reddit')
        except (ProviderFailure, httpx.HTTPError, ValueError, RuntimeError) as error:
            item = {'error': str(error) if isinstance(error, ProviderFailure) else type(error).__name__}
        else:
            normalized = attach_run(normalize(visible_originals(rows), 'Reddit', 4), rows, raw)
            item = {'receipt': receipt, 'raw_count': raw, 'raw_rows': rows, 'normalized': normalized}
        controls.append({'label': label, 'query': query, 'community': community, 'limit': 4,
                         'payload': payload, 'actor': actor,
                         'seconds': round(time.monotonic()-started, 3), **item})
    keys = [{original_key(row['url']) for row in result.get('normalized', [])} for result in controls]
    for url in originals:
        started = time.monotonic()
        rows, errors = await native.retrieve_originals([url])
        direct.append({'requested_url': url, 'requested_identity': original_key(url),
                       'seconds': round(time.monotonic()-started, 3),
                       'returned': rows, 'errors': errors, 'receipts': rows.receipts})
    return {'mode': 'approved_apify_controls', 'preflight': preflight, 'controls': controls,
            'shared_id_counts': [[len(left & right) for right in keys] for left in keys],
            'direct': direct, 'spend': await native.reconcile(), 'incremental_cash_usd': 0}
