"""Free, read-only provider adapters for the local Conversations experiment."""
import asyncio
from contextlib import closing, nullcontext
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
from urllib.parse import urlsplit

import httpx
import apify_mcp

from live_discovery import ENDPOINT, exa_search_payload, exa_search_text, fresh_query, post_identity
from native_conversations import (
    X_UPSTREAM_WARNING, CollectionQuotaExceeded, ConversationUnavailable, XUpstreamWarning, adapter_health,
    check_collection, collector, normalize, record_x_health, search_input,
)
from research_providers import CollectionRows
from provider_budget import (APIFY_TERMINAL, BudgetExceeded, bind_run, budget_path, micros, release,
                             reserve, settle_run, spend_scope)

OPENROUTER = 'https://openrouter.ai/api/v1'
EXA_ADVANCED_ENDPOINT = ENDPOINT+'?tools=web_search_advanced_exa'
EXA_AUTHENTICATED_ENDPOINT = 'https://api.exa.ai/search'
DEFAULT_MODEL = 'nvidia/nemotron-3.5-super-vl:free'
REDDIT_ROOT = re.compile(r'/r/[A-Za-z0-9_]{2,40}/comments/(?P<id>[a-z0-9]+)(?:/[A-Za-z0-9_-]+)?/?')
REDDIT_COMMENT = re.compile(r'/r/[A-Za-z0-9_]{2,40}/comments/(?P<root>[a-z0-9]+)/[A-Za-z0-9_-]+/(?P<id>[a-z0-9]+)/?')
X_ORIGINAL = re.compile(r'/[A-Za-z0-9_]+/status/(?P<id>[0-9]+)/?')
NATIVE_TIMEOUT = 64
MEMO23_ACTOR = 'memo23~x-twitter-search-scraper'
MEMO23_CAP = .03
REDDIT = 'https://www.reddit.com'
LINK = re.compile(r'https://[^\s<>"\])}]+')
COMMUNITY_LINK = re.compile(r'https://(?:www\.)?reddit\.com/r/([A-Za-z0-9_]{2,40})(?=[/?#\s]|$)', re.I)


def original_key(url):
    identity = post_identity(url)
    if not identity:
        return None
    platform, canonical = identity
    path = urlsplit(canonical).path
    if platform == 'Reddit':
        comment = REDDIT_COMMENT.fullmatch(path)
        if comment:
            return ('Reddit comment', comment['id'])
        match = REDDIT_ROOT.fullmatch(path)
    elif platform == 'X':
        match = X_ORIGINAL.fullmatch(path)
    else:
        return None
    return (platform, match['id']) if match else None


def indexed_candidates(text, limit):
    """Extract Exa per-result fields without elevating indexed snippets into originals."""
    chunks = re.split(r'(?m)(?=^(?:Title:\s*|# (?!#)))', text)
    results = {}
    for chunk in chunks:
        uri = re.search(r'(?m)^URL:\s*(https://[^\s)]+)', chunk)
        if not uri:
            continue
        identity = post_identity(uri[1])
        if not identity or not original_key(identity[1]) or identity[1] in results:
            continue
        def field(pattern):
            value = re.search(pattern, chunk, re.M)
            return value[1].strip()[:200] if value else None
        platform, url = identity
        body = re.sub(r'(?m)^(?:Title|URL|Author|Published(?: Date)?):.*$|^# .*$', '', chunk)
        results[url] = {'url': url, 'platform': platform,
                        'community': urlsplit(url).path.split('/')[2] if platform=='Reddit' else None,
                        'title': field(r'^(?:Title:|#)\s*(.+)$'),
                        'published_hint': field(r'^Published(?: Date)?:\s*(.+)$'),
                        'publisher': field(r'^Author:\s*(.+)$'),
                        'excerpt': re.sub(r'^Text:\s*', '', body.strip())[:360],
                        'rank': len(results)+1, 'verified': False, 'provider': 'exa'}
    # Some MCP transports return links inside a plain text result.
    if not results:
        for link in LINK.findall(text):
            identity = post_identity(link.rstrip('.,;'))
            if identity and original_key(identity[1]) and identity[1] not in results:
                platform, url = identity
                results[url] = {'url': url, 'platform': platform, 'rank': len(results)+1,
                                'verified': False, 'provider': 'exa'}
    return list(results.values())[:limit]


def advanced_indexed_candidates(text, limit, cutoff, *, unfiltered=False):
    try:
        payload = json.loads(text)
        rows = payload.get('results')
        # The hosted tool omits the results field in its successful zero-hit envelope.
        if rows is None and 'results' not in payload and isinstance(payload.get('requestId'), str) and isinstance(payload.get('searchTime'), (int, float)):
            rows = []
        if not isinstance(rows, list):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ProviderFailure('exa', 'malformed_structured_results') from None
    results = {}
    unfiltered_results = []
    stale = 0
    for rank, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            continue
        identity = post_identity(row.get('url'))
        if not identity or not original_key(identity[1]) or (not unfiltered and identity[1] in results):
            continue
        date = row.get('publishedDate')
        if date:
            try:
                published = datetime.fromisoformat(date.replace('Z', '+00:00'))
            except (ValueError, AttributeError, TypeError):
                published = None
            if unfiltered and (published is None or published.tzinfo is None):
                continue
            if published is not None and published.tzinfo is not None and published < cutoff:
                stale += 1
                continue
        platform, url = identity
        highlights = row.get('highlights') or []
        snippets = [part for part in highlights if isinstance(part, str)] if isinstance(highlights, list) else []
        lead = {'url': url, 'platform': platform,
                        'community': urlsplit(url).path.split('/')[2] if platform=='Reddit' else None,
                        'title': str(row.get('title') or '')[:200], 'published_hint': date,
                        'publisher': str(row.get('author') or '')[:200],
                        'excerpt': ' '.join(snippets)[:420], 'rank': rank,
                        'verified': False, 'provider': 'exa'}
        if unfiltered:
            text = row.get('text')
            unfiltered_results.append({**lead, 'title': str(row.get('title') or ''),
                                       'excerpt': '\n'.join(snippets) or (text if isinstance(text, str) else '')})
        else:
            results[url] = lead
    return (unfiltered_results if unfiltered else list(results.values())[:limit]), len(rows), stale


class ProviderFailure(RuntimeError):
    def __init__(self, provider, status, retry_after=None):
        self.provider = provider
        self.status = status
        self.retry_after = retry_after
        super().__init__(f'{provider}: {status}')


async def bounded_request(client, method, url, *, max_bytes=1_500_000, **kwargs):
    async with client.stream(method, url, **kwargs) as response:
        body = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=16384):
            if len(body) + len(chunk) > max_bytes:
                raise ValueError('Response exceeds the experiment payload limit.')
            body.extend(chunk)
        headers = response.headers.copy()
        headers.pop('content-encoding', None)
        headers.pop('content-length', None)
        return httpx.Response(response.status_code, headers=headers, content=bytes(body))


def check_status(response, provider):
    if response.status_code == 200:
        return
    raw_delay = response.headers.get('retry-after', '')
    retry_after = int(raw_delay) if raw_delay.isascii() and raw_delay.isdecimal() and len(raw_delay) < 8 else None
    raise ProviderFailure(provider, f'http_{response.status_code}', retry_after)


class FreeModelAllowance:
    """Count attempted requests across local experiments for one OpenRouter account."""
    def __init__(self, path, account, daily_limit=50):
        self.path = path
        self.account = account
        self.daily_limit = daily_limit

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=1)
        db.execute('CREATE TABLE IF NOT EXISTS free_model_requests (account TEXT, at REAL)')
        return db

    def _remaining(self, db, now):
        midnight = now - now % 86400
        used = db.execute('SELECT count(*) FROM free_model_requests WHERE account=? AND at>=?',
                          (self.account, midnight)).fetchone()[0]
        return max(0, self.daily_limit - used)

    def remaining(self):
        with closing(self._connect()) as db:
            return self._remaining(db, time.time())

    def minute_wait(self):
        now = time.time()
        with closing(self._connect()) as db:
            earliest = db.execute(
                'SELECT at FROM free_model_requests WHERE account=? AND at>? ORDER BY at DESC LIMIT 1 OFFSET 19',
                (self.account, now-60)).fetchone()
        return max(0, earliest[0]+60-now) if earliest else 0

    def consume(self):
        now = time.time()
        with closing(self._connect()) as db, db:
            db.execute('BEGIN IMMEDIATE')
            if not self._remaining(db, now):
                raise ProviderFailure('openrouter', 'local_daily_limit')
            minute = db.execute('SELECT count(*) FROM free_model_requests WHERE account=? AND at>?',
                                (self.account, now-60)).fetchone()[0]
            if minute >= 20:
                raise ProviderFailure('openrouter', 'local_minute_limit', 15)
            db.execute('INSERT INTO free_model_requests VALUES(?,?)', (self.account, now))


class ModelReply(dict):
    def __init__(self, message, prompt_tokens, request_usage=None):
        super().__init__(message)
        self.prompt_tokens = prompt_tokens
        self.request_usage = request_usage or {}


class OpenRouterFreeModel:
    def __init__(self, client, api_key, model, allowance_path, *, brief_strategy=False):
        if not re.fullmatch(r'[a-z0-9_.-]+/[a-z0-9_.-]+:free', model):
            raise ValueError('An exact OpenRouter :free model ID is required.')
        self.client = client
        self.headers = {'Authorization': 'Bearer ' + api_key}
        self.name = model
        self.allowance_path = allowance_path
        self.brief_strategy = brief_strategy
        self.allowance = None
        self.usage = {'prompt_tokens': 0, 'completion_tokens': 0, 'reported_responses': 0,
                      'cost_usd': 0.0}

    async def preflight(self):
        result = await bounded_request(self.client, 'GET', OPENROUTER+'/key', headers=self.headers)
        check_status(result, 'openrouter')
        key = result.json()['data']
        account = key.get('creator_user_id')
        # A stable account ID is preferred. The private local store still
        # shares a conservative allowance across rotated keys if omitted.
        self.allowance = FreeModelAllowance(self.allowance_path, account or 'local-openrouter-account')
        result = await bounded_request(self.client, 'GET',
                                       OPENROUTER+'/models/'+self.name+'/endpoints')
        check_status(result, 'openrouter')
        endpoints = result.json()['data']['endpoints']
        if not any({'tools', 'tool_choice'} <= set(row['supported_parameters'])
                   and all(Decimal(row['pricing'][key]) == 0 for key in ('prompt', 'completion'))
                   for row in endpoints):
            raise ProviderFailure('openrouter', 'no_free_tool_endpoint')
        return {'model': self.name, 'local_daily_remaining': self.allowance.remaining(),
                'account_free_tier': key.get('is_free_tier'),
                'provider_remaining_requests': None}

    def remaining(self):
        return self.allowance.remaining()

    def minute_wait(self):
        return self.allowance.minute_wait()

    async def complete(self, messages, tools, *, forced_tool=None):
        self.allowance.consume()
        choice = {'type': 'function', 'function': {'name': forced_tool}} if forced_tool else 'auto'
        evaluation = forced_tool == 'record_verdicts'
        short_call = evaluation or forced_tool == 'rank_publications' or self.brief_strategy
        response = await bounded_request(self.client, 'POST', OPENROUTER+'/chat/completions',
                                         timeout=httpx.Timeout(40, connect=8),
                                         headers=self.headers, json={
            'model': self.name, 'messages': messages, 'tools': tools, 'tool_choice': choice,
            'max_tokens': 2200 if evaluation else 3200, 'temperature': 0.2,
            'reasoning': {'enabled': False} if short_call else {'effort': 'low'},
            'provider': {'require_parameters': True, 'max_price': {'prompt': 0, 'completion': 0},
                         'allow_fallbacks': False},
        })
        check_status(response, 'openrouter')
        try:
            data = response.json()
        except ValueError:
            raise ProviderFailure('openrouter', 'malformed_response') from None
        if not isinstance(data, dict) or data.get('error'):
            raise ProviderFailure('openrouter', 'upstream_error')
        if data.get('model') != self.name:
            raise ProviderFailure('openrouter', 'unexpected_model')
        usage = data.get('usage') or {}
        if usage.get('cost') is not None:
            try:
                cost = Decimal(str(usage['cost']))
            except InvalidOperation:
                raise ProviderFailure('openrouter', 'invalid_cost_receipt') from None
            if not cost.is_finite() or cost < 0:
                raise ProviderFailure('openrouter', 'invalid_cost_receipt')
            self.usage['reported_responses'] += 1
            self.usage['cost_usd'] += float(cost)
            if cost:
                raise ProviderFailure('openrouter', 'unexpected_nonzero_cost')
        for key in ('prompt_tokens', 'completion_tokens'):
            if type(usage.get(key)) is int and usage[key] >= 0:
                self.usage[key] += usage[key]
        try:
            choice = data['choices'][0]
            if choice.get('finish_reason') == 'length':
                raise ProviderFailure('openrouter', 'truncated_response')
            if choice.get('finish_reason') in ('content_filter', 'error'):
                raise ProviderFailure('openrouter', 'incomplete_response')
            message = choice['message']
            if not isinstance(message, dict):
                raise ValueError
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderFailure('openrouter', 'malformed_response') from None
        return ModelReply(message, usage.get('prompt_tokens'), {
            key: usage[key] for key in ('prompt_tokens', 'completion_tokens', 'cost')
            if key in usage
        })


def reserve_exa_search():
    from app import SEARCH_DAILY_LIMIT, connect, consume
    from fastapi import HTTPException
    try:
        with connect() as db:
            consume(db, 'public-search:'+datetime.now(timezone.utc).date().isoformat(), SEARCH_DAILY_LIMIT)
    except HTTPException as error:
        if error.status_code != 429:
            raise
        raise ProviderFailure('exa', 'local_daily_limit') from None


def hosted_exa_remaining():
    from app import DB, SEARCH_DAILY_LIMIT

    if not DB.exists():
        return SEARCH_DAILY_LIMIT
    with closing(sqlite3.connect(DB.resolve().as_uri()+'?mode=ro', uri=True, timeout=1)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='limits'").fetchone():
            return SEARCH_DAILY_LIMIT
        row = db.execute('SELECT hits FROM limits WHERE key=?',
                         ('public-search:'+datetime.now(timezone.utc).date().isoformat(),)).fetchone()
    return max(0, SEARCH_DAILY_LIMIT-(row[0] if row else 0))


class PublicConversationSources:
    """Use hosted Exa MCP by default. Authenticated REST requires an explicit credit cap."""
    unavailable = {'X original retrieval': 'No authorized original X adapter in this run.',
                   'Apify and Gemini': 'Metered calls are disabled for the zero-spend experiment.'}

    def __init__(self, client, native=None, *, unfiltered=False, exa_limit=None, exa_api_key=None,
                 exa_credit_cap=Decimal(0)):
        self.client = client
        self.native = native
        self.unfiltered = unfiltered
        self.exa_limit = exa_limit
        self.exa_searches = 0
        self._exa_api_key = exa_api_key
        self.exa_credit_cap = exa_credit_cap
        self.exa_reserved = Decimal(0)
        self.exa_reported_cost = Decimal(0)
        self.exa_unsettled = Decimal(0)
        self.unavailable = dict(self.unavailable)
        if native:
            self.unavailable.pop('X original retrieval')
            self.unavailable.pop('Apify and Gemini')
            self.unavailable['Gemini'] = 'Metered evaluation is disabled.'
        self._reddit_slots = asyncio.Semaphore(2)
        self._reddit_failure = None
        self._exa_failure = None

    async def exa_request(self, payload, *, advanced=True):
        if self._exa_failure:
            raise self._exa_failure
        if self.exa_limit is not None and self.exa_searches >= self.exa_limit:
            raise ProviderFailure('exa', 'experiment_search_limit')
        authenticated = bool(self._exa_api_key and advanced)
        if authenticated:
            parameters = dict(payload['params']['arguments'])
            parameters.pop('enableHighlights',None)
            # Published auto-search pricing includes ten hits and charges for each additional hit.
            reserve = Decimal('0.007')+Decimal('0.001')*max(0,parameters['numResults']-10)
            if self.exa_reserved+reserve > self.exa_credit_cap:
                raise ProviderFailure('exa','authenticated_credit_cap')
            self.exa_reserved += reserve
            self.exa_unsettled += reserve
            parameters.update(type='auto',contents={'highlights':True})
        self.exa_searches += 1
        try:
            if authenticated:
                response = await bounded_request(self.client,'POST',EXA_AUTHENTICATED_ENDPOINT,
                    headers={'x-api-key':self._exa_api_key,'Accept':'application/json'},json=parameters)
            else:
                await asyncio.to_thread(reserve_exa_search)
                response = await bounded_request(self.client, 'POST', EXA_ADVANCED_ENDPOINT if advanced else ENDPOINT,
                                                 headers={'Accept': 'application/json, text/event-stream'}, json=payload)
            check_status(response, 'exa')
            if authenticated:
                try:
                    cost = Decimal(str(response.json()['costDollars']['total']))
                except (KeyError, TypeError, ValueError, InvalidOperation):
                    cost = None
                if cost is not None and cost.is_finite() and cost >= 0:
                    self.exa_reported_cost += cost
                    self.exa_unsettled -= reserve
                    if cost > reserve:
                        raise ProviderFailure('exa','price_exceeds_reserved_amount')
        except ProviderFailure as error:
            if error.status in ('http_429','local_daily_limit') or (authenticated and error.status in
                    ('http_401','http_402','http_403','price_exceeds_reserved_amount')):
                self._exa_failure = error
            raise
        return response

    def exa_output(self,response,*,advanced=True):
        return response.text if self._exa_api_key and advanced else exa_search_text(response)

    def exa_usage(self):
        return {'transport':'authenticated_api' if self._exa_api_key else 'keyless_mcp',
                'authorized_credit_usd':float(self.exa_credit_cap),
                'gross_reserved_usd':float(self.exa_reserved),'reported_cost_usd':float(self.exa_reported_cost),
                'unconfirmed_reservations_usd':float(self.exa_unsettled)}

    async def search_web(self, query, scope, limit=8, community=None, *, diagnostics=False, advanced=True):
        objective = 'Find original recent audience conversations and relevant public communities.'
        platform = 'X' if scope=='x' else 'Reddit'
        hosts = ['x.com', 'twitter.com'] if platform=='X' else ['reddit.com']
        cutoff = datetime.now(timezone.utc)-timedelta(days=30)
        if advanced:
            if community:
                query = f'site:reddit.com/r/{community} '+query
            payload = {'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {
                'name': 'web_search_advanced_exa', 'arguments': {
                    'query': query, 'numResults': limit, 'includeDomains': hosts,
                    'startPublishedDate': cutoff.isoformat().replace('+00:00', 'Z'),
                    'enableHighlights': True}}}
        else:
            query = fresh_query(platform, f'site:{hosts[0]} {query}', 'conversations') if scope!='communities' else 'site:reddit.com '+query
            if community:
                query += f' subreddit r/{community}'
            payload = exa_search_payload(query, objective)
            payload['params']['arguments']['numResults'] = limit
        response = await self.exa_request(payload, advanced=advanced)
        excerpts = self.exa_output(response,advanced=advanced)
        raw_blocks = len(re.findall(r'(?im)^URL:\s*https://', excerpts))
        stale = 0
        if advanced:
            candidates, raw_blocks, stale = advanced_indexed_candidates(excerpts, limit, cutoff, unfiltered=self.unfiltered)
        else:
            candidates = indexed_candidates(excerpts, limit)
        matching = [item for item in candidates if item['platform'] == platform and (not community or
                    (item.get('community') or '').casefold() == community.casefold())]
        scope_mismatches = len(candidates)-len(matching)
        if not self.unfiltered:
            candidates = matching
        communities = list(dict.fromkeys(lead['community'].casefold() for lead in candidates
                                         if lead.get('community')))[:12] if advanced else list(dict.fromkeys(
                                             name.casefold() for name in COMMUNITY_LINK.findall(excerpts)))[:12]
        result = {'urls': [item['url'] for item in candidates], 'leads': candidates, 'communities': communities,
                  'executed_query': query, 'provider': 'exa', 'raw': raw_blocks,
                  'stale_indexed_leads': stale, 'scope_mismatches': scope_mismatches}
        if self.unfiltered:
            result['exclusions'] = {'stale': stale, 'malformed': max(0, raw_blocks-len(candidates)-stale)}
        if diagnostics:
            result['diagnostics'] = {'submitted_payload': payload, 'raw_response': response.text,
                                     'raw_result_count': raw_blocks, 'stale_dropped': stale}
        return result

    def capabilities(self):
        exa_room = self.exa_credit_cap-self.exa_reserved
        return {'exa': {'keyword_search': not self._exa_failure and (not self._exa_api_key or exa_room>=Decimal('.007')),
                        'transport':'authenticated_api' if self._exa_api_key else 'keyless_mcp',
                        'credit_remaining_usd':float(exa_room) if self._exa_api_key else None, 'pagination': False,
                        'max_results': 12, 'indexed_date_filter': True, 'verified_dates': False,
                        'session_searches_remaining': None if self.exa_limit is None else
                        max(0, self.exa_limit-self.exa_searches)},
                'reddit_public': {'keyword_search': not self._reddit_failure, 'direct_urls': not self._reddit_failure,
                                  'comments': not self._reddit_failure, 'max_results': 20,
                                  'status': self._reddit_failure.status if self._reddit_failure else 'unchecked'},
                **(self.native.capabilities() if self.native else {})}

    async def retrieve_originals(self, urls, expand=False):
        if self.native:
            return await self.native.retrieve_originals(urls, expand)
        batches = await asyncio.gather(*(self.read_reddit_thread(url, expand) if original_key(url)[0]=='Reddit'
                                         else self.unavailable_original() for url in urls), return_exceptions=True)
        rows, errors = [], {}
        for url, batch in zip(urls, batches):
            if isinstance(batch, Exception):
                errors[url] = str(batch) if isinstance(batch, ProviderFailure) else type(batch).__name__
            elif not batch:
                errors[url] = 'missing_or_unavailable_original'
            else:
                rows.extend(batch)
        return CollectionRows(rows, raw=len(rows)), errors

    async def unavailable_original(self):
        raise ProviderFailure('x', 'authorized_original_retrieval_unavailable')

    async def _reddit(self, path, params):
        async with self._reddit_slots:
            if self._reddit_failure:
                raise self._reddit_failure
            response = await bounded_request(self.client, 'GET', REDDIT+path, params=params,
                                             headers={'User-Agent': 'Outloud-Research/0.1',
                                                      'Accept': 'application/json'})
            try:
                check_status(response, 'reddit')
            except ProviderFailure as error:
                if error.status in ('http_401', 'http_403', 'http_429'):
                    self._reddit_failure = error
                raise
            return response.json()

    async def search_reddit(self, query, community, limit=6):
        if self.native:
            query = f'subreddit:{community} '+query if community else query
            rows = await self.native.search(query, 'Reddit', limit)
            if not community:
                return rows
            return in_community(rows, community, unfiltered=self.unfiltered)
        path = f'/r/{community}/search.json' if community else '/search.json'
        params = {'q': query, 'sort': 'relevance', 't': 'month', 'type': 'link', 'limit': limit,
                  'restrict_sr': 'true' if community else 'false', 'raw_json': 1}
        return self.reddit_listing(await self._reddit(path, params), limit)

    async def explore_reddit_community(self, community, limit):
        if not re.fullmatch(r'[A-Za-z0-9_]{2,40}', community) or not 1<=limit<=10:
            raise ValueError('A bounded subreddit sample is required.')
        if self.native:
            return in_community(await self.native.browse_reddit(community, limit), community, unfiltered=self.unfiltered)
        listing_data = await self._reddit(f'/r/{community}/new.json', {'limit': limit, 'raw_json': 1})
        return self.reddit_listing(listing_data, limit)

    def reddit_listing(self, response, limit):
        raw = len(response['data']['children']) if self.unfiltered else None
        return reddit_posts(listing(response, limit=limit if raw is None else raw), limit=limit,
                            unfiltered=self.unfiltered, raw=raw)

    async def search_x(self, query, limit=6):
        return await self.native.search(query, 'X', limit)

    async def read_reddit_thread(self, url, comments):
        path = urlsplit(url).path
        match = REDDIT_ROOT.fullmatch(path)
        if not match:
            raise ValueError('An original Reddit thread URL is required.')
        thread = await self._reddit(path.rstrip('/')+'.json',
                                    {'limit': 6 if comments else 1, 'depth': 1, 'raw_json': 1})
        if not isinstance(thread, list) or len(thread) != 2:
            raise ProviderFailure('reddit', 'malformed_thread')
        roots = [row for row in listing(thread[0]) if row.get('id') == match['id']]
        posts = reddit_posts(roots, unfiltered=self.unfiltered)
        if not comments or not roots:
            return posts
        root = roots[0]
        context = {'url': url, 'text': f"{root.get('title', '')} {root.get('selftext', '')}"[:1200]}
        replies = []
        for row in listing(thread[1], kind='t1'):
            permalink = row.get('permalink')
            parent = row.get('link_id')
            comment = REDDIT_COMMENT.fullmatch(permalink) if isinstance(permalink, str) else None
            if not comment or comment['root'] != match['id'] or parent != 't3_'+match['id']:
                continue
            for source in reddit_posts([row]):
                source.update(kind='Comment', thread_context=context)
                replies.append(source)
        return [*posts, *replies[:6]]


def in_community(rows, community, *, unfiltered=False):
    scoped = CollectionRows((source for source in rows if urlsplit(source['url']).path.split('/')[2].casefold()==community.casefold()),
                            raw=rows.raw, normalized=rows.normalized)
    scoped.receipts = rows.receipts
    scoped.effective_limit = rows.effective_limit
    scoped.provider = getattr(rows, 'provider', 'apify')
    scoped.executed_query = getattr(rows, 'executed_query', None)
    scoped.scope_mismatches = len(rows)-len(scoped)
    if unfiltered:
        rows.scope_mismatches = scoped.scope_mismatches
        return rows
    return scoped


def listing(response, kind='t3', limit=10):
    return [row['data'] for row in response['data']['children'][:limit]
            if isinstance(row, dict) and row.get('kind') == kind and isinstance(row.get('data'), dict)]


def reddit_posts(rows, limit=10, *, unfiltered=False, raw=None):
    eligible = [row for row in rows if row.get('author') not in ('[deleted]', None, '')
                and row.get('selftext') not in ('[removed]', '[deleted]')
                and row.get('body') not in ('[removed]', '[deleted]')]
    sources = normalize(eligible, 'Reddit', limit=limit, unfiltered=unfiltered)
    for source in sources:
        source['evidence']['provider'] = 'reddit_public_json'
        source['metrics']['provider'] = 'reddit_public_json'
    collected = CollectionRows(sources, raw=len(rows) if raw is None else raw)
    if unfiltered:
        collected.exclusions = {'unavailable': len(rows)-len(eligible),
                                'malformed': collected.raw-len(rows)+len(eligible)-len(sources)}
    return collected


class ApifyPrepaidSearch:
    """Opt-in native collection. Receipts reclaim unused capacity; unknown runs keep reserves."""
    base_url = 'https://api.apify.com/v2'

    def __init__(self, client, token, prepaid_usd, *, unfiltered=False):
        self.client = client
        self.unfiltered = unfiltered
        self.headers = {'Authorization': 'Bearer '+token}
        self.owner = hashlib.sha256(token.encode()).hexdigest()
        self.limit = micros(prepaid_usd)
        self.headroom = min(50_000, self.limit//5) if unfiltered else 0
        self.verified_actor_caps = set()
        self.lane_floors = {}
        self.audit_id = 'agentic-'+uuid.uuid4().hex
        self.started_run_or_reserved = False
        self.runs = {}
        self.competitor_actor_operations = []
        self.slots = asyncio.Semaphore(1)
        self.start_lock = asyncio.Lock()
        self.actor_locks = {}
        self.mcp_schema_verified = False
        self.monthly_ceiling = None
        self.verified_x_adapter = None
        self.experimental_x_only = False
        self.paused = {}
        self.actor_seconds = 32
        self.reddit_actor_seconds = None
        self.deadline = None
        configured = [os.getenv('OUTLOUD_X_COLLECTOR', 'apidojo'),
                      *os.getenv('OUTLOUD_X_FALLBACK_COLLECTORS', '').split(','), 'apidojo']
        self.x_search_adapters = list(dict.fromkeys(name.strip() for name in configured
            if name.strip() in {'apidojo', 'raven', 'atomus', 'scrapesmith', 'xquik'}))
        if self.unfiltered:
            # The previous run verified that this channel returned demo records without post identities.
            self.x_search_adapters.remove('apidojo')
            self.paused['apidojo~twitter-scraper-lite'] = 'demo_only_previous_run'

    def capabilities(self):
        return {'apify': {'reddit_search': True, 'scoped_reddit_search': True,
                          'x_search_adapters': self.x_search_adapters, 'direct_urls': ['Reddit', 'X'],
                          'thread_expansion': ['Reddit comments', 'X replies'], 'pagination': False,
                          'max_search_results': 20, 'batch_urls': 4, 'verified_dates': True,
                          'apidojo_free_limits': {'maximum_items': 10, 'documented_monthly_runs': 5},
                          'paused_operations': dict(self.paused)}}

    async def preflight(self):
        response = await self.request('GET', '/users/me/limits', seconds=6)
        check_status(response, 'apify')
        data = response.json()['data']
        hard_limit = Decimal(str(data['limits']['maxMonthlyUsageUsd']))
        used = Decimal(str(data['current']['monthlyUsageUsd']))
        if hard_limit != 5 or not used.is_finite() or used < 0 or used >= hard_limit:
            raise ProviderFailure('apify', 'prepaid_allowance_unverified_or_insufficient')
        return {'account_hard_limit_usd': float(hard_limit), 'reported_usage_usd': float(used),
                'account_remaining_usd': float(hard_limit-used),
                'authorized_prepaid_usd': self.limit/1_000_000,
                'cycle_end': data.get('monthlyUsageCycle', {}).get('endAt')}

    def totals(self, lane=None):
        if not self.started_run_or_reserved:
            return 0, 0, 0
        with closing(sqlite3.connect(budget_path(), timeout=1)) as db:
            return db.execute("""
                SELECT COALESCE(SUM(CASE WHEN s.settlement_kind='apify_receipt'
                    THEN original.reserved+s.reserved ELSE 0 END),0),
                       COALESCE(SUM(CASE WHEN s.id IS NULL THEN original.reserved ELSE 0 END),0),
                       COALESCE(SUM(original.reserved),0)
                FROM provider_spend original LEFT JOIN provider_spend s ON s.id='settled:'||original.id
                WHERE original.audit_project=? AND original.settlement_kind IS NULL
                AND (? IS NULL OR original.lane=?)
                """, (self.audit_id, lane, lane)).fetchone()

    def remaining_usd(self):
        actual, outstanding, gross = self.totals()
        exposure = max(gross, actual+outstanding) if self.unfiltered else actual+outstanding
        return max(0, self.limit-self.headroom-exposure)/1_000_000

    def usage(self):
        actual, outstanding, gross = self.totals()
        return {'receipt_cost_usd': actual/1_000_000, 'outstanding_reservations_usd': outstanding/1_000_000,
                'gross_reserved_usd': gross/1_000_000,
                'prepaid_remaining_usd': self.remaining_usd(), 'financial_headroom_usd': self.headroom/1_000_000,
                'external_runs': dict(self.runs)}

    async def request(self, method, path, *, seconds, **kwargs):
        return await bounded_request(self.client, method, self.base_url+path, headers=self.headers,
                                     timeout=httpx.Timeout(seconds, connect=min(5, seconds)), **kwargs)

    async def verify_charge_cap(self, actor):
        if actor in self.verified_actor_caps:
            return
        response = await self.request('GET', '/acts/'+actor, seconds=5)
        check_status(response, 'apify')
        now = datetime.now(timezone.utc)
        effective = []
        for version in response.json()['data'].get('pricingInfos') or []:
            try:
                start = datetime.fromisoformat(version['startedAt'].replace('Z', '+00:00'))
                if start <= now:
                    effective.append((start, version))
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
        price = max(effective, key=lambda item: item[0])[1] if effective else {}
        event_price = price.get('pricingPerEvent') or {}
        if (price.get('pricingModel') != 'PAY_PER_EVENT'
                or price.get('isPPEPlatformUsagePaidByUser') is True
                or event_price.get('isPPEPlatformUsagePaidByUser') is True):
            self.paused[actor] = 'actor_charge_cap_unverified'
            raise ProviderFailure('apify', self.paused[actor])
        self.verified_actor_caps.add(actor)

    async def start_dataset(self, actor, purpose, cap, payload, limit, lane, seconds):
        self.require_start_time(seconds)
        if actor in self.paused:
            raise ProviderFailure('apify', self.paused[actor])
        ceiling = micros(Decimal(str(cap)))
        actual, outstanding, gross = self.totals()
        exposure = max(gross, actual+outstanding) if self.unfiltered else actual+outstanding
        held = sum(max(0, amount-self.totals(section)[2]) for section, amount in self.lane_floors.items()
                   if section != lane)
        if exposure+ceiling+self.headroom+held > self.limit:
            raise ProviderFailure('apify', 'experiment_reservation_limit')
        try:
            apify_mcp.check_pending(budget_path(),actor)
        except ValueError:
            raise ProviderFailure('apify','pending_actor_reservation') from None
        try:
            via_mcp = await apify_mcp.route(self.headers,actor,payload,limit,cap,seconds,
                                             schema_verified=self.mcp_schema_verified)
            self.mcp_schema_verified = via_mcp
        except ValueError:
            raise ProviderFailure('apify','mcp_invalid_options_or_schema') from None
        except Exception:
            raise ProviderFailure('apify','mcp_preflight') from None
        if via_mcp or self.unfiltered:
            await self.verify_charge_cap(actor)
        capacity = await self.preflight()
        delayed = max(0, exposure-actual) if self.unfiltered else outstanding
        if micros(Decimal(str(capacity['account_remaining_usd']))) < ceiling+delayed+self.headroom:
            raise ProviderFailure('apify', 'prepaid_allowance_unverified_or_insufficient')
        self.require_start_time(seconds)
        with spend_scope(lane=lane, audit_project=self.audit_id):
            try:
                reservation = reserve(budget_path(), 'apify-'+purpose, ceiling,
                                      ceiling_microusd=self.monthly_ceiling)
            except BudgetExceeded:
                raise ProviderFailure('apify', 'existing_budget_limit') from None
        self.started_run_or_reserved = True
        # A start timeout is ambiguous. Keep its reserve unless rejected explicitly.
        if via_mcp:
            try:
                accepted = await apify_mcp.start(self.headers,budget_path(),reservation,actor,payload,limit,cap,seconds,owner=self.owner)
                # The run is bound to a reservation before the first status read.
                # Keep it available to receipt reconciliation if polling fails.
                self.runs[accepted]='accepted'
                response = await self.request('GET','/actor-runs/'+accepted,seconds=6)
                check_status(response,'apify')
                if response.json()['data']['id'] != accepted:
                    raise ValueError()
            except asyncio.CancelledError:
                self.paused[actor]='mcp_start_uncertain'
                raise
            except Exception as error:
                # Streamable HTTP can wrap a rejected tool response in an
                # ExceptionGroup. Keep the hold and isolate that actor.
                self.paused[actor]='mcp_start_uncertain'
                raise ProviderFailure('apify','mcp_start_uncertain') from error
        else:
            response = await self.request('POST', '/acts/'+actor+'/runs', seconds=8,
                                          params={'maxTotalChargeUsd': cap, 'maxItems': limit,
                                                  'timeout': seconds}, json=payload)
            if 400 <= response.status_code < 500 and response.status_code != 408:
                release(reservation)
            if response.status_code in (401, 403, 429):
                self.paused[actor] = f'http_{response.status_code}'
            if response.status_code != 201:
                check_status(response, 'apify')
        run = response.json()['data']
        run_id, dataset_id = run['id'], run['defaultDatasetId']
        if not all(isinstance(key, str) and re.fullmatch(r'[A-Za-z0-9]+', key) for key in (run_id, dataset_id)):
            raise ProviderFailure('apify', 'malformed_run')
        if via_mcp:
            with sqlite3.connect(budget_path()) as db:
                db.execute('UPDATE mcp_requests SET dataset=? WHERE reservation=?',(dataset_id,reservation))
        else:
            bind_run(reservation, run_id, self.owner)
        self.runs[run_id] = run['status']
        if lane=='competitors':
            self.competitor_actor_operations.append({'actor':actor,'operation':purpose,'request':payload,
                                                     'ceiling_usd':cap,'run_id':run_id})
        return run, run_id, dataset_id, via_mcp

    async def run_dataset(self, actor, purpose, cap, payload, limit, platform, *, lane='conversations'):
        seconds = (self.reddit_actor_seconds or self.actor_seconds) if platform=='Reddit' else self.actor_seconds
        # Same-actor operations share a ledger guard. Queue them before taking
        # a global slot so an unrelated actor can still make progress.
        lock = (nullcontext() if os.getenv('OUTLOUD_APIFY_TRANSPORT')=='direct'
                else self.actor_locks.setdefault(actor,asyncio.Lock()))
        async with lock, self.slots, asyncio.timeout(max(NATIVE_TIMEOUT, seconds+55)):
            async with self.start_lock:
                run, run_id, dataset_id, via_mcp = await self.start_dataset(actor,purpose,cap,payload,limit,lane,seconds)
            async with asyncio.timeout(seconds+5):
                while run['status'] not in APIFY_TERMINAL:
                    response = await self.request('GET', '/actor-runs/'+run_id, seconds=6,
                                                  params={'waitForFinish': 3})
                    check_status(response, 'apify')
                    run = response.json()['data']
                    if run.get('id') != run_id:
                        raise ProviderFailure('apify', 'malformed_run')
                    self.runs[run_id] = run['status']
                    if run['status'] not in APIFY_TERMINAL:
                        await asyncio.sleep(0.25)
            settle_run(run_id, self.owner, run, refresh=self.unfiltered)
            if run['status'] not in ('SUCCEEDED', 'TIMED-OUT'):
                raise ProviderFailure('apify', 'run_'+run['status'].lower())
            if platform == 'X' and X_UPSTREAM_WARNING.search(str(run.get('statusMessage', ''))):
                raise XUpstreamWarning('Upstream status reports unavailable X results.')
            if via_mcp:
                if run.get('defaultDatasetId')!=dataset_id:
                    raise ProviderFailure('apify','dataset_changed')
                try:
                    rows=await apify_mcp.items(self.headers,budget_path(),run,limit)
                except Exception as error:
                    # The run is settled. Isolate malformed or unavailable data
                    # to this dataset, without disabling other searches.
                    raise ProviderFailure('apify','mcp_dataset_unavailable') from error
            else:
                response = await self.request('GET', '/datasets/'+dataset_id+'/items', seconds=6,
                                              params={'format': 'json', 'clean': 'true', 'limit': limit})
                check_status(response, 'apify')
                rows = response.json()
            if not isinstance(rows, list):
                raise ProviderFailure('apify', 'malformed_dataset')
            valid = []
            for row in (rows if self.unfiltered else rows[:limit]):
                if isinstance(row, dict):
                    if actor==MEMO23_ACTOR and not row.get('error'):
                        row = memo23_post_row(row)
                        if row is None:
                            continue
                    valid.append({**row, '_agentic_run_id': run_id, '_agentic_status': run['status']})
            check_collection(valid, platform)
            if not valid and (run['status'] == 'TIMED-OUT' or run.get('isStatusMessageTerminal') is False
                              and 'incomplete' in str(run.get('statusMessage', '')).casefold()):
                raise ProviderFailure('apify', 'incomplete_actor_execution')
            if not valid and platform == 'X' and purpose.endswith('-search'):
                log = await self.request('GET', '/actor-runs/'+run_id+'/log', seconds=4, max_bytes=128_000)
                if log.status_code == 200 and X_UPSTREAM_WARNING.search(log.text):
                    raise XUpstreamWarning('Upstream logs report unavailable X results.')
            return valid, len(rows[:limit]), {'run_id': run_id, 'status': run['status'],
                                              'settled_usd': run.get('usageTotalUsd'),
                                              'reserved_usd': cap}

    def require_start_time(self,seconds):
        if self.deadline is not None and time.monotonic()+seconds+14 > self.deadline:
            raise ProviderFailure('apify','insufficient_time_for_actor')

    def x_health(self, prefix, started=None, state=None):
        path = Path(os.environ.get('OUTLOUD_PROVIDER_CACHE', Path(__file__).parent/'.data/provider-media.sqlite3'))
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=1)) as db, db:
            if state:
                record_x_health(db, prefix, self.owner, state, started)
            else:
                return adapter_health(db, prefix, self.owner)

    async def search(self, query, platform, limit=6):
        adapters = self.x_search_adapters if platform == 'X' else [None]
        for adapter in adapters[:2]:
            if adapter=='memo23' and self.verified_x_adapter==adapter:
                return await self.search_memo23(query,limit)
            actor, prefix, cap = collector(platform, x_adapter=adapter)
            if self.unfiltered and platform == 'Reddit':
                cap = .06
            started = time.time()
            if adapter and (health := self.x_health(prefix)) and health[2] > started:
                self.paused[actor] = 'cached_upstream_unavailable'
                continue
            try:
                effective_limit = min(limit, 10) if adapter=='apidojo' else limit
                payload = search_input(query, effective_limit, platform, x_adapter=adapter)
                if actor == 'harshmaur~reddit-scraper':
                    payload = reddit_relevance_input(payload)
                rows, raw, receipt = await self.run_dataset(actor, 'native-'+platform.lower()+'-search',
                                                            cap, payload, effective_limit, platform)
            except (XUpstreamWarning, CollectionQuotaExceeded) as error:
                if not adapter:
                    raise ProviderFailure('apify', type(error).__name__) from None
                self.paused[actor] = ('upstream_account_pool_unavailable' if isinstance(error, XUpstreamWarning)
                                      else 'actor_free_tier_exhausted')
                self.x_health(prefix, started, 'failed')
                continue
            except ConversationUnavailable as error:
                raise ProviderFailure('apify', type(error).__name__) from None
            results = self.search_rows(rows, raw, platform, limit)
            results.receipts = [receipt]
            results.effective_limit = effective_limit
            results.provider = 'apify/'+actor
            terms = payload.get('searchTerms') or payload.get('targets')
            results.executed_query = terms[0] if terms else (payload.get('twitterContent')
                                                             or payload.get('searchQuery') or query)
            if adapter:
                self.x_health(prefix, started, 'healthy' if results else 'empty')
            return results
        raise ProviderFailure('apify', 'x_search_adapters_unavailable')

    async def search_memo23(self,query,limit,*,lane='conversations',days=30):
        effective_limit = max(10,limit)
        cutoff = (datetime.now(timezone.utc)-timedelta(days=days)).date().isoformat()
        payload = {'searchQueries':[query], 'searchType':'Latest', 'start':cutoff,
                   'tweetLanguage':'en', 'maxTweetsPerQuery':effective_limit, 'excludeRetweets':True}
        try:
            rows,raw,receipt = await self.run_dataset(MEMO23_ACTOR,'native-x-search',MEMO23_CAP,
                                                       payload,effective_limit,'X',lane=lane)
        except ConversationUnavailable as error:
            self.paused[MEMO23_ACTOR] = type(error).__name__
            raise ProviderFailure('apify',self.paused[MEMO23_ACTOR]) from None
        if raw and not any(original_key(provider_row_url(row)) for row in rows):
            self.paused[MEMO23_ACTOR] = 'no_authentic_x_post_identity'
            raise ProviderFailure('apify',self.paused[MEMO23_ACTOR])
        results = self.search_rows(rows,raw,'X',effective_limit)
        results.receipts = [receipt]
        results.effective_limit = effective_limit
        results.provider = 'apify/'+MEMO23_ACTOR
        results.executed_query = query
        return results

    async def browse_reddit(self, community, limit):
        payload = {'startUrls': [{'url': f'{REDDIT}/r/{community}/new/'}],
                   'maxPostsCount': limit, 'postedAfter': '30 days', 'includeNSFW': False,
                   'crawlCommentsPerPost': False, 'aiAnalysis': False}
        try:
            rows, raw, receipt = await self.run_dataset('harshmaur~reddit-scraper', 'native-reddit-community',
                                                       .06 if self.unfiltered else .10, payload, limit, 'Reddit')
        except ConversationUnavailable as error:
            raise ProviderFailure('apify', type(error).__name__) from None
        results = self.search_rows(rows, raw, 'Reddit', limit)
        results.receipts = [receipt]
        results.effective_limit = limit
        return results

    def search_rows(self, rows, raw, platform, limit):
        visible = visible_originals(rows)
        results = attach_run(normalize(visible, platform, limit, unfiltered=self.unfiltered), rows, raw)
        if self.unfiltered:
            results.exclusions = {'unavailable': len(rows)-len(visible),
                                  'malformed': raw-len(rows)+len(visible)-len(results)}
        return results

    async def retrieve_originals(self, urls, expand=False, *, lane='conversations'):
        groups = {platform: [url for url in urls if original_key(url)[0] == platform]
                  for platform in ('Reddit', 'X')}

        async def fetch(platform, batch):
            if platform == 'Reddit':
                actor, cap = 'harshmaur~reddit-scraper', .06 if self.unfiltered else .10
                payload = {'startUrls': [{'url': url} for url in batch], 'maxPostsCount': 1,
                           'includeNSFW': False, 'aiAnalysis': False,
                           'crawlCommentsPerPost': expand, 'maxCommentsPerPost': 3 if expand else 0,
                           'searchPosts': False, 'searchComments': False}
                limit = len(batch)*(4 if expand else 1)
            elif self.verified_x_adapter=='memo23' and not expand:
                actor,cap = MEMO23_ACTOR,MEMO23_CAP
                payload = {'startUrls':batch}
                limit = len(batch)
            elif self.experimental_x_only:
                return CollectionRows([],raw=0),dict.fromkeys(batch,'verified_x_original_route_unavailable')
            else:
                actor, cap = 'pro100chok~x-twitter-all-in-one-scraper', .01
                per_post = 4 if expand else 1
                payload = {'scrapeType': 'postDetail', 'targets': batch, 'includeReplies': expand,
                           'maxItems': per_post, 'findEmails': False, 'includeAbout': False}
                limit = len(batch)*per_post
            try:
                rows, raw, receipt = await self.run_dataset(actor, 'native-'+platform.lower()+'-original',
                                                   cap, payload, limit, platform,lane=lane)
            except (ProviderFailure, ConversationUnavailable, httpx.HTTPError, TimeoutError, ValueError) as error:
                reason = str(error) if isinstance(error, ProviderFailure) else type(error).__name__
                return CollectionRows([], raw=0), dict.fromkeys(batch, reason)
            sources, failures = matched_originals(rows, raw, platform, batch, expand, unfiltered=self.unfiltered)
            sources.receipts = [receipt]
            return sources, failures

        retrieved = await asyncio.gather(*(fetch(platform, batch) for platform, batch in groups.items() if batch))
        sources = CollectionRows([source for rows, _ in retrieved for source in rows],
                                 raw=sum(rows.raw for rows, _ in retrieved))
        sources.receipts = [receipt for rows, _ in retrieved for receipt in getattr(rows, 'receipts', [])]
        return sources, {url: reason for _, failures in retrieved for url, reason in failures.items()}

    async def reconcile(self):
        pending_runs = []
        if self.unfiltered:
            pending_runs = [(run_id,) for run_id in self.runs]
        elif self.runs:
            with closing(sqlite3.connect(budget_path(), timeout=1)) as db:
                pending_runs = db.execute('''SELECT r.run_id FROM apify_budget_runs r
                    JOIN provider_spend s ON r.reservation=s.id
                    WHERE s.audit_project=? AND r.actual IS NULL ORDER BY s.reserved DESC LIMIT 2''',
                    (self.audit_id,)).fetchall()
        async def refresh(run_id):
            try:
                async with asyncio.timeout(3):
                    response = await self.request('GET', '/actor-runs/'+run_id, seconds=3)
                    check_status(response, 'apify')
                    receipt = response.json()['data']
                    if receipt.get('id') == run_id:
                        self.runs[run_id] = receipt['status']
                        settle_run(run_id, self.owner, receipt, refresh=self.unfiltered)
            except (ProviderFailure, httpx.HTTPError, TimeoutError, KeyError, ValueError):
                return
        for start in range(0, len(pending_runs), 4):
            await asyncio.gather(*(refresh(run_id) for run_id, in pending_runs[start:start+4]))
        return self.usage()


def provider_row_url(row):
    permalink = row.get('permalink')
    if isinstance(permalink, str) and permalink.startswith('/r/'):
        return REDDIT+permalink
    return row.get('postUrl') or row.get('url') or permalink


def memo23_post_row(row):
    url = row.get('url')
    handle = row.get('authorHandle')
    key = original_key(url)
    if (key != ('X',str(row.get('tweetId'))) or not isinstance(handle,str)
            or urlsplit(url).path.split('/')[1].casefold()!=handle.casefold()):
        return None
    return {**row, 'data_source':'memo23',
            'author':{'username':handle}, 'viewCount':row.get('views'), 'likeCount':row.get('likes'),
            'replyCount':row.get('replies'), 'repostCount':row.get('retweets')}


def attach_run(sources, rows, raw):
    by_key = {original_key(provider_row_url(row)): row for row in rows}
    for source in sources:
        row = by_key.get(original_key(source['url']), {})
        if row.get('_agentic_run_id'):
            source['evidence'].update(run_id=row['_agentic_run_id'], collection_status=row['_agentic_status'])
        if row.get('data_source')=='memo23':
            for field in ('quotes','bookmarks'):
                if type(value := row.get(field)) is int and value>=0:
                    source['metrics'][field] = value
                    source['evidence']['engagement_verified'] = True
    return CollectionRows(sources, raw=raw)


def reddit_relevance_input(payload):
    """The actor's explicit date filter overrides sorting and ignores searchTime."""
    return {**{key: value for key, value in payload.items() if key not in ('postedAfter', 'postedBefore')},
            'searchSort': 'relevance', 'searchTime': 'month'}


def visible_originals(rows):
    deleted = {'[removed]', '[deleted]'}
    return [row for row in rows if not (row.get('isDeleted') is True or row.get('isRemoved') is True
            or any(isinstance(row.get(field), str) and row[field].strip().casefold() in deleted
                   for field in ('body', 'selftext', 'text', 'fullText', 'author', 'authorName')))]


def matched_originals(rows, raw, platform, urls, expand, *, unfiltered=False):
    by_key = {original_key(url): url for url in urls}
    visible = visible_originals(rows)
    visible_keys = {original_key(provider_row_url(row)) for row in visible}
    removed_keys = {original_key(provider_row_url(row)) for row in rows} - visible_keys
    canonical_rows = [{**row, 'url': provider_row_url(row),
                       **({'dataType': 'post'} if platform == 'Reddit'
                          and (key := original_key(provider_row_url(row))) and key[0]=='Reddit comment' else {})}
                      for row in visible]
    sources = attach_run(normalize(canonical_rows, platform, len(rows), unfiltered=unfiltered), canonical_rows, raw)
    roots = {original_key(source['url']): source for source in sources
             if original_key(source['url']) in by_key}
    output = [source for key, source in roots.items() if key[0] != 'Reddit comment']
    if expand:
        row_by_key = {original_key(provider_row_url(row)): row for row in canonical_rows}
        for source in sources:
            key = original_key(source['url'])
            row = row_by_key.get(key)
            if not row:
                continue
            root_key = None
            if platform == 'Reddit' and key and key[0] == 'Reddit comment':
                match = REDDIT_COMMENT.fullmatch(urlsplit(source['url']).path)
                root_key = ('Reddit', match['root'])
            elif platform == 'X' and key not in roots and row.get('isReply') is True:
                root_id = row.get('conversationId') or row.get('inReplyToId')
                root_key = ('X', str(root_id))
            parent = roots.get(root_key)
            if parent and key != root_key:
                source.update(kind='Comment' if platform == 'Reddit' else 'Reply',
                              thread_context={'url': parent['url'],
                                              'text': (parent['title']+' '+parent['summary'])[:1200]})
                output.append(source)
    failures = {}
    for key, url in by_key.items():
        if key in roots and roots[key] in output:
            continue
        if key in removed_keys:
            reason = 'deleted_or_removed_original'
        elif key in visible_keys:
            reason = 'unusable_original_evidence'
        elif not raw:
            reason = 'empty_original_dataset'
        elif not expand and len(by_key) == 1 and any(returned and returned[0] == platform for returned in visible_keys):
            reason = 'mismatched_original_identity'
        else:
            reason = 'requested_identity_missing_from_dataset'
        failures[url] = reason
    return CollectionRows(output, raw=raw), failures
