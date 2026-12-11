"""Offline fixtures exercise the agent contract without implying live acquisition."""
import asyncio
from datetime import datetime, timedelta, timezone
import json

import httpx
import pytest

from agentic_providers import DEFAULT_MODEL, FreeModelAllowance, OpenRouterFreeModel, ProviderFailure, reddit_posts
from agentic_research import Limits, ResearchSession

ROOT = 'https://reddit.com/r/example/comments/post1/'
FRESH = datetime.now(timezone.utc)-timedelta(days=1)
QUOTE = 'I spend three evenings a week rewriting timestamp notes by hand.'


def call(name, **arguments):
    return {'tool_calls': [{'id': 'call_'+name, 'type': 'function',
                           'function': {'name': name, 'arguments': json.dumps(arguments)}}]}


def post(id='post1', *, age=FRESH, text=QUOTE, author='fixture_author'):
    return reddit_posts([{'id': id, 'permalink': f'/r/example/comments/{id}/',
                          'created_utc': age.timestamp(), 'author': author,
                          'title': 'Replacing my manual transcript workflow', 'selftext': text}])[0]


class Model:
    name = 'scripted_fixture'
    usage = {}

    def __init__(self, *turns):
        self.turns = iter(turns)
        self.messages = []

    def remaining(self):
        return 50-len(self.messages)

    async def complete(self, messages, tools, *, forced_tool=None):
        self.messages.append((list(messages), tools, forced_tool))
        turn = next(self.turns)
        return turn(messages) if callable(turn) else turn


class Sources:
    unavailable = {}

    def __init__(self, *rows):
        self.rows = rows or (post(),)
        self.calls = []

    async def search_web(self, query, scope):
        self.calls.append(query)
        if query == 'community failed':
            raise ProviderFailure('exa', 'http_503')
        if query == 'community empty':
            return {'urls': [], 'communities': [], 'indexed_excerpt': ''}
        return {'urls': [ROOT], 'communities': ['example'], 'indexed_excerpt': 'Indexed lead only.'}

    async def search_reddit(self, query, community):
        self.calls.append((query, community))
        return list(self.rows)

    async def read_reddit_thread(self, url, comments):
        self.calls.append((url, comments))
        return list(self.rows)


def test_observes_failures_and_empty_searches_then_adapts_using_independent_review():
    rejected = post()
    accepted = post('post2')
    sources = Sources(rejected, accepted)

    def after_web_failure(messages):
        assert 'http_503' in messages[-1]['content']
        return call('search_web', query='community empty', scope='communities')

    def after_empty(messages):
        assert json.loads(messages[-1]['content'])['returned'] == 0
        return call('search_web', query='timestamp notes from customer interviews', scope='reddit')

    def after_search(messages):
        assert json.loads(messages[-1]['content'])['communities'] == ['example']
        return call('read_reddit_threads', urls=[ROOT], comments=True)

    def after_rejection(messages):
        assert json.loads(messages[-1]['content'])['rejected_ids'] == [rejected['id']]
        return call('search_reddit', query='manual transcript timestamps', community='example')

    def after_qualification(messages):
        result = json.loads(messages[-1]['content'])
        assert result['deficit'] == 14
        return call('submit_results', ids=[accepted['id']])

    model = Model(call('search_web', query='community failed', scope='communities'),
                  after_web_failure, after_empty, after_search,
                  call('evaluate_candidates', ids=[rejected['id']]),
                  call('record_verdicts', verdicts=[{'id': rejected['id'], 'signal': 'irrelevant', 'quote': ''}]),
                  after_rejection, call('evaluate_candidates', ids=[accepted['id']]),
                  call('record_verdicts', verdicts=[{'id': accepted['id'], 'signal': 'workflow_friction',
                                                   'quote': QUOTE}]),
                  after_qualification)
    report = asyncio.run(ResearchSession({'name': 'Fixture'}, model, sources).run())

    assert report['qualified_count'] == 1
    assert report['stop_reason'] == 'submitted'
    assert report['model_requests'] == 10 and report['tool_calls'] == 8
    assert report['results'][0]['conversation_signal']['quote'] == QUOTE
    assert report['results'][0]['evidence']['type'] == 'original_platform_post'
    assert report['results'][0]['url'] == 'https://reddit.com/r/example/comments/post2/'
    assert report['communities_searched'] == ['example']
    assert report['first_qualified_seconds'] is not None
    assert report['authorized_usd'] == report['acquisition_cost_usd'] == 0
    assert model.messages[5][2] == 'record_verdicts'
    assert model.messages[5][0][0] != model.messages[4][0][0]


def test_validates_tool_arguments_and_ignores_unverified_or_fabricated_evidence():
    fresh = post()
    stale = post('old', age=FRESH-timedelta(days=30))
    sources = Sources(fresh, stale)
    model = Model(call('read_reddit_threads', urls=['https://127.0.0.1/example']),
                  call('search_reddit', query='something', community='../../evil'),
                  call('search_reddit', query='timestamp workflow'),
                  call('search_reddit', query='timestamp   workflow'),
                  call('evaluate_candidates', ids=[fresh['id']]),
                  call('record_verdicts', verdicts=[{'id': fresh['id'], 'signal': 'workflow_friction',
                                                   'quote': 'This quotation never appeared in the source.'}]),
                  call('submit_results', ids=[fresh['id']]),
                  call('submit_results', ids=[]))
    report = asyncio.run(ResearchSession({'name': 'Fixture'}, model, sources).run())
    assert sources.calls == [('timestamp workflow', None)]
    assert report['unique_originals'] == 2 and report['eligible_originals'] == 1
    assert report['qualified_count'] == 0
    assert {entry['outcome'].get('error') for entry in report['trace']} >= {
        'unobserved_or_unsupported_thread', 'ValidationError', 'duplicate_operation', 'unqualified_submission',
    }


def test_request_cap_preserves_partial_verified_evidence():
    fresh = post()
    model = Model(call('search_reddit', query='timestamp workflow'),
                  call('evaluate_candidates', ids=[fresh['id']]),
                  call('record_verdicts', verdicts=[{'id': fresh['id'], 'signal': 'workflow_friction',
                                                   'quote': QUOTE}]))
    report = asyncio.run(ResearchSession({}, model, Sources(), Limits(model_requests=3)).run())
    assert report['stop_reason'] == 'model_request_limit'
    assert report['qualified_count'] == 1
    assert report['model_requests'] == 3


def test_deadline_cancels_in_flight_tool():
    class SlowSources(Sources):
        async def search_reddit(self, query, community):
            try:
                await asyncio.sleep(3600)
            finally:
                self.calls.append('cancelled')

    sources = SlowSources()
    report = asyncio.run(ResearchSession({}, Model(call('search_reddit', query='timestamp workflow')),
                                         sources, Limits(duration=0.02)).run())
    assert report['stop_reason'] == 'deadline'
    assert sources.calls == ['cancelled']


def test_free_allowance_is_shared_across_sessions_and_accounts_are_distinct(tmp_path):
    path = tmp_path/'requests.sqlite'
    first = FreeModelAllowance(path, 'one', daily_limit=2)
    second = FreeModelAllowance(path, 'one', daily_limit=2)
    first.consume()
    second.consume()
    assert first.remaining() == 0
    with pytest.raises(ProviderFailure, match='local_daily_limit'):
        second.consume()
    assert FreeModelAllowance(path, 'other').remaining() == 50


def test_openrouter_sends_only_one_fixed_free_model_and_checks_receipts(tmp_path):
    def respond(request):
        assert request.url.host == 'openrouter.ai'
        if request.url.path == '/api/v1/key':
            return httpx.Response(200, json={'data': {'creator_user_id': 'fixture'}})
        if request.url.path.endswith('/endpoints'):
            return httpx.Response(200, json={'data': {'endpoints': [
                {'pricing': {'prompt': '0', 'completion': '0'}, 'supported_parameters': ['tools', 'tool_choice']},
            ]}})
        body = json.loads(request.content)
        assert body['model'] == DEFAULT_MODEL and 'models' not in body and 'plugins' not in body
        assert body['provider'] == {'require_parameters': True, 'max_price': {'prompt': 0, 'completion': 0},
                                    'allow_fallbacks': False}
        return httpx.Response(200, json={
            'model': DEFAULT_MODEL, 'usage': {'cost': 0, 'prompt_tokens': 32},
            'choices': [{'finish_reason': 'tool_calls', 'message': call('search_reddit', query='test search')}],
        })

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            model = OpenRouterFreeModel(client, 'test-key', DEFAULT_MODEL, tmp_path/'requests.sqlite')
            assert (await model.preflight())['local_daily_remaining'] == 50
            assert (await model.complete([], []))['tool_calls']
            assert model.remaining() == 49
            assert model.usage['reported_responses'] == 1 and model.usage['cost_usd'] == 0
            with pytest.raises(ValueError, match='exact OpenRouter'):
                OpenRouterFreeModel(client, 'test-key', 'openrouter/auto', tmp_path/'requests.sqlite')

    asyncio.run(check())


def test_reddit_thread_reads_matching_original_and_retains_comment_context():
    from agentic_providers import PublicConversationSources

    def handle(request):
        assert request.url.host == 'www.reddit.com'
        assert request.url.path == '/r/example/comments/post1/alternate_slug.json'
        root = {'id': 'post1', 'author': 'thread_author', 'selftext': 'Original post text',
                'title': 'Original discussion title',
                'created_utc': FRESH.timestamp(), 'permalink': '/r/example/comments/post1/real_slug/'}
        comment = {'author': 'comment_author', 'created_utc': FRESH.timestamp(), 'body': QUOTE,
                   'permalink': '/r/example/comments/post1/real_slug/replyid/', 'link_id': 't3_post1'}
        def listing(kind, *rows):
            return {'data': {'children': [{'kind': kind, 'data': row} for row in rows]}}
        return httpx.Response(200, json=[listing('t3', root),
                                        listing('t1', comment, {**comment, 'link_id': 't3_wrong'})])

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            sources = PublicConversationSources(client)
            records = await sources.read_reddit_thread(ROOT+'alternate_slug/', True)
            assert len(records) == 2
            reply = records[1]
            assert reply['author'] == 'comment_author' and reply['kind'] == 'Comment'
            assert reply['url'].endswith('/replyid/')
            assert 'Original post text' in reply['thread_context']['text']
            assert reply['evidence']['provider'] == 'reddit_public_json'

    asyncio.run(check())


def test_prepaid_apify_requires_verified_capacity_and_reconciles_existing_ledger():
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch

    starts = []
    balance = 4.99

    def handle(request):
        if request.url.path.endswith('/users/me/limits'):
            return httpx.Response(200, json={'data': {
                'limits': {'maxMonthlyUsageUsd': 5}, 'current': {'monthlyUsageUsd': balance},
            }})
        if request.method == 'POST':
            starts.append(request)
            assert request.url.params['maxTotalChargeUsd'] == '0.1'
            return httpx.Response(201, json={'data': {'id': 'run1', 'defaultDatasetId': 'dataset1',
                                                     'status': 'RUNNING'}})
        if request.url.path.endswith('/actor-runs/run1'):
            return httpx.Response(200, json={'data': {'id': 'run1', 'status': 'SUCCEEDED',
                                                     'usageTotalUsd': 0.023}})
        return httpx.Response(200, json=[])

    async def check():
        nonlocal balance
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter = ApifyPrepaidSearch(client, 'test-token', Decimal('0.1'))
            with pytest.raises(ProviderFailure, match='prepaid_allowance_unverified_or_insufficient'):
                await adapter.search('example search', 'X')
            assert not starts
            balance = 0
            assert await adapter.search('example search', 'X') == []
            assert adapter.usage()['receipt_cost_usd'] == 0.023
            assert adapter.usage()['outstanding_reservations_usd'] == 0
            with pytest.raises(ProviderFailure, match='experiment_reservation_limit'):
                await adapter.search('different search', 'X')
            assert len(starts) == 1

    asyncio.run(check())


def test_bounded_requests_decode_compressed_response_once():
    import gzip
    from agentic_providers import bounded_request

    class EncodedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield gzip.compress(b'{"ok":true}')

    async def check():
        transport = httpx.MockTransport(lambda _: httpx.Response(
            200, headers={'Content-Encoding': 'gzip'}, stream=EncodedStream()))
        async with httpx.AsyncClient(transport=transport) as client:
            response = await bounded_request(client, 'GET', 'https://example.org')
            assert response.json() == {'ok': True}

    asyncio.run(check())


def test_one_truncated_strategy_response_recovers_with_current_evidence():
    fresh = post()

    def truncated(_):
        raise ProviderFailure('openrouter', 'truncated_response')

    def after_truncation(messages):
        assert len(messages) == 2
        state = json.loads(messages[-1]['content'])
        assert state['capacity']['qualified_ids'] == [fresh['id']]
        assert state['recent_actions'][-1]['outcome']['accepted_ids'] == [fresh['id']]
        return call('submit_results', ids=[fresh['id']])

    model = Model(call('search_reddit', query='timestamp workflow'),
                  call('evaluate_candidates', ids=[fresh['id']]),
                  call('record_verdicts', verdicts=[{'id': fresh['id'], 'signal': 'workflow_friction',
                                                   'quote': QUOTE}]), truncated, after_truncation)
    report = asyncio.run(ResearchSession({}, model, Sources()).run())
    assert report['stop_reason'] == 'submitted' and report['qualified_count'] == 1
    assert report['state']['provider_errors']['openrouter: truncated_response'] == 1
    assert report['model_requests'] == 5


def test_new_originals_are_reviewed_before_the_model_picks_its_next_search():
    first, second = post('post1'), post('post2')
    sources = Sources(first, second)

    def review_first_batch(messages):
        originals = json.loads(messages[-1]['content'])['originals']
        assert [item['id'] for item in originals] == [first['id'], second['id']]
        return call('record_verdicts', verdicts=[
            {'id': first['id'], 'signal': 'workflow_friction', 'quote': QUOTE},
            {'id': second['id'], 'signal': 'irrelevant', 'quote': ''},
        ])

    def after_review(messages):
        result = json.loads(messages[-1]['content'])
        assert result['deficit'] == 14
        assert result['review_batches'] == [{
            'reviewed': 2, 'accepted_ids': [first['id']], 'rejected_ids': [second['id']],
        }]
        return call('submit_results', ids=[first['id']])

    model = Model(call('search_reddit', query='first pass'), review_first_batch, after_review)
    report = asyncio.run(ResearchSession({}, model, sources, review_on_acquisition=True).run())
    assert report['state']['unevaluated'] == 0
    assert report['qualified_count'] == 1
    assert report['trace'][1]['trigger'] == 'acquisition'
    assert report['model_requests'] == 3
