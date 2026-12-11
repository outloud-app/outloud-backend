"""Free, read-only provider adapters for the local Conversations experiment."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import re
import sqlite3
import time
import uuid
from urllib.parse import urlsplit

import httpx

from live_discovery import ENDPOINT, exa_search_payload, exa_search_text, fresh_query, post_identity
from native_conversations import check_collection, collector, normalize, search_input
from native_conversations import ConversationUnavailable
from provider_budget import (APIFY_TERMINAL, BudgetExceeded, bind_run, budget_path, micros, release,
                             reserve, settle_run, spend_scope)

OPENROUTER = 'https://openrouter.ai/api/v1'
DEFAULT_MODEL = 'nvidia/nemotron-3.5-super-vl:free'
REDDIT_ROOT = re.compile(r'/r/[A-Za-z0-9_]{2,40}/comments/(?P<id>[a-z0-9]+)(?:/[A-Za-z0-9_-]+)?/?')
REDDIT_COMMENT = re.compile(r'/r/[A-Za-z0-9_]{2,40}/comments/(?P<root>[a-z0-9]+)/[A-Za-z0-9_-]+/(?P<id>[a-z0-9]+)/?')
REDDIT = 'https://www.reddit.com'
LINK = re.compile(r'https://[^\s<>"\])}]+')
COMMUNITY_LINK = re.compile(r'https://(?:www\.)?reddit\.com/r/([A-Za-z0-9_]{2,40})(?=[/?#\s]|$)', re.I)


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


class OpenRouterFreeModel:
    def __init__(self, client, api_key, model, allowance_path):
        if not re.fullmatch(r'[a-z0-9_.-]+/[a-z0-9_.-]+:free', model):
            raise ValueError('An exact OpenRouter :free model ID is required.')
        self.client = client
        self.headers = {'Authorization': 'Bearer ' + api_key}
        self.name = model
        self.allowance_path = allowance_path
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

    async def complete(self, messages, tools, *, forced_tool=None):
        self.allowance.consume()
        choice = {'type': 'function', 'function': {'name': forced_tool}} if forced_tool else 'auto'
        response = await bounded_request(self.client, 'POST', OPENROUTER+'/chat/completions',
                                         headers=self.headers, json={
            'model': self.name, 'messages': messages, 'tools': tools, 'tool_choice': choice,
            'max_tokens': 3200, 'temperature': 0.2, 'reasoning': {'effort': 'low'},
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
        return message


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


class PublicConversationSources:
    """Only the keyless Exa endpoint and fixed Reddit public endpoints are reachable."""
    unavailable = {'X original retrieval': 'No authorized original X adapter in this run.',
                   'Apify and Gemini': 'Metered calls are disabled for the zero-spend experiment.'}

    def __init__(self, client, native=None):
        self.client = client
        self.native = native
        self.unavailable = dict(self.unavailable)
        if native:
            self.unavailable.pop('X original retrieval')
            self.unavailable.pop('Apify and Gemini')
            self.unavailable['Gemini'] = 'Metered evaluation is disabled.'
        self._reddit_slots = asyncio.Semaphore(2)
        self._reddit_failure = None
        self._exa_failure = None

    async def search_web(self, query, scope):
        if self._exa_failure:
            raise self._exa_failure
        await asyncio.to_thread(reserve_exa_search)
        objective = 'Find original recent audience conversations and relevant public communities.'
        if scope != 'communities':
            platform = 'Reddit' if scope == 'reddit' else 'X'
            host = 'reddit.com' if scope == 'reddit' else 'x.com'
            query = fresh_query(platform, f'site:{host} {query}', 'conversations')
        else:
            query = 'site:reddit.com '+query
        response = await bounded_request(self.client, 'POST', ENDPOINT,
                                         headers={'Accept': 'application/json, text/event-stream'},
                                         json=exa_search_payload(query, objective))
        try:
            check_status(response, 'exa')
        except ProviderFailure as error:
            if error.status == 'http_429':
                self._exa_failure = error
            raise
        excerpts = exa_search_text(response)
        urls = list(dict.fromkeys(identity[1] for link in LINK.findall(excerpts)
                                  if (identity := post_identity(link.rstrip('.,;')))
                                  and identity[0] in ('Reddit', 'X')))[:8]
        communities = list(dict.fromkeys(name.casefold() for name in COMMUNITY_LINK.findall(excerpts)))[:12]
        return {'urls': urls, 'communities': communities, 'indexed_excerpt': excerpts[:1600]}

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

    async def search_reddit(self, query, community):
        if self.native:
            query = f'subreddit:{community} '+query if community else query
            return await self.native.search(query, 'Reddit')
        path = f'/r/{community}/search.json' if community else '/search.json'
        params = {'q': query, 'sort': 'relevance', 't': 'month', 'type': 'link', 'limit': 6,
                  'restrict_sr': 'true' if community else 'false', 'raw_json': 1}
        return reddit_posts(listing(await self._reddit(path, params)))

    async def search_x(self, query):
        return await self.native.search(query, 'X')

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
        posts = reddit_posts(roots)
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


def listing(response, kind='t3'):
    return [row['data'] for row in response['data']['children'][:10]
            if isinstance(row, dict) and row.get('kind') == kind and isinstance(row.get('data'), dict)]


def reddit_posts(rows):
    eligible = [row for row in rows if row.get('author') not in ('[deleted]', None, '')
                and row.get('selftext') not in ('[removed]', '[deleted]')
                and row.get('body') not in ('[removed]', '[deleted]')]
    sources = normalize(eligible, 'Reddit', limit=10)
    for source in sources:
        source['evidence']['provider'] = 'reddit_public_json'
        source['metrics']['provider'] = 'reddit_public_json'
    return sources


class ApifyPrepaidSearch:
    """Opt-in native collection through registered actors and the existing spend ledger."""
    base_url = 'https://api.apify.com/v2'

    def __init__(self, client, token, prepaid_usd):
        self.client = client
        self.headers = {'Authorization': 'Bearer '+token}
        self.owner = hashlib.sha256(token.encode()).hexdigest()
        self.limit = micros(prepaid_usd)
        self.audit_id = 'agentic-'+uuid.uuid4().hex
        self._spent_capacity = 0

    async def preflight(self):
        response = await bounded_request(self.client, 'GET', self.base_url+'/users/me/limits',
                                         headers=self.headers)
        check_status(response, 'apify')
        data = response.json()['data']
        hard_limit = Decimal(str(data['limits']['maxMonthlyUsageUsd']))
        used = Decimal(str(data['current']['monthlyUsageUsd']))
        if hard_limit != 5 or not used.is_finite() or used < 0 or hard_limit-used < Decimal(self.limit)/1_000_000:
            raise ProviderFailure('apify', 'prepaid_allowance_unverified_or_insufficient')
        return {'account_hard_limit_usd': float(hard_limit), 'reported_usage_usd': float(used),
                'authorized_prepaid_usd': self.limit/1_000_000,
                'cycle_end': data.get('monthlyUsageCycle', {}).get('endAt')}

    def remaining_usd(self):
        return (self.limit-self._spent_capacity)/1_000_000

    def usage(self):
        if not self._spent_capacity:
            return {'receipt_cost_usd': 0, 'outstanding_reservations_usd': 0, 'prepaid_remaining_usd': self.limit/1_000_000}
        with closing(sqlite3.connect(budget_path(), timeout=1)) as db:
            actual, outstanding = db.execute("""
                SELECT COALESCE(SUM(CASE WHEN s.settlement_kind='apify_receipt'
                    THEN original.reserved+s.reserved ELSE 0 END),0),
                       COALESCE(SUM(CASE WHEN s.id IS NULL THEN original.reserved ELSE 0 END),0)
                FROM provider_spend original LEFT JOIN provider_spend s ON s.id='settled:'||original.id
                WHERE original.audit_project=? AND original.settlement_kind IS NULL
                """, (self.audit_id,)).fetchone()
        return {'receipt_cost_usd': actual/1_000_000, 'outstanding_reservations_usd': outstanding/1_000_000,
                'prepaid_remaining_usd': (self.limit-self._spent_capacity)/1_000_000}

    async def search(self, query, platform):
        # A fixed adapter avoids ever invoking the metered official X API.
        adapter = 'apidojo' if platform == 'X' else None
        actor, _, cap = collector(platform, x_adapter=adapter)
        ceiling = micros(Decimal(str(cap)))
        payload = search_input(query, 6, platform, x_adapter=adapter)
        if self._spent_capacity+ceiling > self.limit:
            raise ProviderFailure('apify', 'experiment_reservation_limit')
        # Check the same account immediately before dispatch. Its $5 hard
        # limit protects against other concurrent usage on the Free plan.
        await self.preflight()
        with spend_scope(lane='conversations', audit_project=self.audit_id):
            try:
                reservation = reserve(budget_path(), 'apify-native-'+platform.lower()+'-search', ceiling)
            except BudgetExceeded:
                raise ProviderFailure('apify', 'existing_budget_limit') from None
        self._spent_capacity += ceiling
        response = await bounded_request(self.client, 'POST', self.base_url+'/acts/'+actor+'/runs',
                                         headers=self.headers, params={'maxTotalChargeUsd': cap, 'maxItems': 6,
                                                                      'timeout': 20}, json=payload)
        if 400 <= response.status_code < 500 and response.status_code != 408:
            release(reservation)
        if response.status_code != 201:
            check_status(response, 'apify')
        run = response.json()['data']
        run_id, dataset_id = run['id'], run['defaultDatasetId']
        if not all(isinstance(key, str) and re.fullmatch(r'[A-Za-z0-9]+', key) for key in (run_id, dataset_id)):
            raise ProviderFailure('apify', 'malformed_run')
        bind_run(reservation, run_id, self.owner)
        while run['status'] not in APIFY_TERMINAL:
            response = await bounded_request(self.client, 'GET', self.base_url+'/actor-runs/'+run_id,
                                             headers=self.headers, params={'waitForFinish': 3})
            check_status(response, 'apify')
            run = response.json()['data']
            if run['status'] not in APIFY_TERMINAL:
                await asyncio.sleep(0.5)
        settle_run(run_id, self.owner, run)
        if run['status'] not in ('SUCCEEDED', 'TIMED-OUT'):
            raise ProviderFailure('apify', 'run_'+run['status'].lower())
        response = await bounded_request(self.client, 'GET', self.base_url+'/datasets/'+dataset_id+'/items',
                                         headers=self.headers, params={'format': 'json', 'clean': 'true', 'limit': 6})
        check_status(response, 'apify')
        rows = response.json()
        if not isinstance(rows, list):
            raise ProviderFailure('apify', 'malformed_dataset')
        rows = [row for row in rows[:6] if isinstance(row, dict)]
        try:
            check_collection(rows, platform)
        except ConversationUnavailable as error:
            raise ProviderFailure('apify', type(error).__name__) from None
        sources = normalize(rows, platform, limit=6)
        for source in sources:
            source['evidence'].update(run_id=run_id, collection_status=run['status'])
        return sources
