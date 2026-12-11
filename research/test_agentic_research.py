"""Offline fixtures exercise the agent contract without implying live acquisition."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy

import httpx
import pytest

from agentic_providers import DEFAULT_MODEL, FreeModelAllowance, OpenRouterFreeModel, ProviderFailure, reddit_posts
from agentic_research import Limits, ResearchSession, WebSearch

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

    async def search_web(self, query, scope, limit=8, community=None):
        self.calls.append(query)
        if query == 'community failed':
            raise ProviderFailure('exa', 'http_503')
        if query == 'community empty':
            return {'urls': [], 'communities': [], 'indexed_excerpt': ''}
        return {'urls': [ROOT], 'communities': ['example'], 'indexed_excerpt': 'Indexed lead only.'}

    async def search_reddit(self, query, community, limit=6):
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
        async def search_reddit(self, query, community, limit=6):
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


def verdict_for(original, signal='workflow_friction'):
    data = {'id': original['id'], 'signal': signal, 'quote': QUOTE}
    return data


def test_partial_verdicts_preserve_five_and_retry_only_the_missing_original():
    originals = [post(f'post{index}') for index in range(6)]
    missing = originals[-1]

    def recover_only_missing(messages):
        candidates = json.loads(messages[-1]['content'])['originals']
        assert [source['id'] for source in candidates] == [missing['id']]
        return call('record_verdicts', verdicts=[verdict_for(missing)])

    model = Model(call('record_verdicts', verdicts=[verdict_for(source) for source in originals[:-1]]),
                  recover_only_missing)
    session = ResearchSession({}, model, Sources())
    session.collect(originals)

    async def check():
        ids = [source['id'] for source in originals]
        first = await session.evaluate(ids)
        assert first['reviewed'] == 5 and first['retry_ids'] == [missing['id']]
        second = await session.evaluate(ids)
        assert second['reviewed'] == 1 and len(session.qualified) == 6

    asyncio.run(check())


def test_bad_quote_can_retry_with_more_original_text_and_semantic_reasons_are_kept():
    first, second = post('post1'), post('post2')
    first['summary'] = 'More context from the original. '*100+QUOTE
    first['title'] = 'Original workflow frustration'

    def second_pass(messages):
        evidence = json.loads(messages[-1]['content'])['originals']
        assert len(evidence) == 1
        assert QUOTE in evidence[0]['later_text']
        return call('record_verdicts', verdicts=[verdict_for(first)])

    model = Model(call('record_verdicts', verdicts=[{
        **verdict_for(first), 'quote': 'This is an unsupported quotation.'
    }, {**verdict_for(second, 'irrelevant'), 'reason': 'promotional'}]), second_pass)
    session = ResearchSession({}, model, Sources())
    session.collect([first, second])

    async def check():
        result = await session.evaluate([first['id'], second['id']])
        assert result['rejection_summary'] == {'promotional': 1}
        assert result['retry_summary'] == {'invalid_quote': 1}
        assert (await session.evaluate([first['id']]))['accepted_ids'] == [first['id']]

    asyncio.run(check())


def test_expandable_search_reviews_while_collecting_and_delivers_above_the_minimum():
    async def scenario():
        originals = [post(f'post{index}') for index in range(16)]
        review_started = asyncio.Event()
        next_search = asyncio.Event()

        class ExpandedSources(Sources):
            async def search_reddit(self, query, community, limit=6):
                self.calls.append(limit)
                if limit == 6:
                    return originals[:6]
                await review_started.wait()
                next_search.set()
                return originals

        class Judge(Model):
            async def complete(self, messages, tools, *, forced_tool=None):
                assert forced_tool == 'record_verdicts'
                review_started.set()
                await next_search.wait()
                candidates = json.loads(messages[-1]['content'])['originals']
                return call('record_verdicts', verdicts=[verdict_for(source) for source in candidates])

        def feedback_or_wait(messages):
            assert len(messages) == 2
            state = json.loads(messages[-1]['content'])
            assert QUOTE not in messages[-1]['content']
            assert state['capacity']['target'] == 15
            if state['capacity']['qualified'] == 16:
                return call('submit_results', reason='target_met')
            return call('wait_for_review')

        sources = ExpandedSources()
        model = Model(call('search_reddit', query='spreadsheet timestamps', limit=6),
                      call('search_reddit', query='timestamps spreadsheet', limit=20),
                      *[feedback_or_wait]*12)
        session = ResearchSession({}, model, sources, review_on_acquisition=True, evaluator=Judge())
        report = await session.run()
        assert report['stop_reason'] == 'target_met'
        assert report['qualified_count'] == 16
        assert report['unique_originals'] == 16
        assert report['milestone_seconds'][15] is not None
        assert report['eligible_by_platform'] == {'Reddit': 16}
        assert sources.calls == [6, 20]
        assert report['request_breakdown']['evaluation'] == 4
        assert all('acquisition_provenance' in result for result in report['results'])

    asyncio.run(scenario())


def test_backpressure_preserves_review_capacity_and_drains_after_failed_strategy():
    async def scenario():
        originals = [post(f'post{index}') for index in range(13)]
        class Judge(Model):
            async def complete(self, messages, tools, *, forced_tool=None):
                await asyncio.sleep(.005)
                pending = json.loads(messages[-1]['content'])['originals']
                return call('record_verdicts', verdicts=[verdict_for(source) for source in pending])

        def failed_after_acquisition(messages):
            raise ProviderFailure('openrouter', 'http_401')

        class Controller(Model):
            async def complete(self, messages, tools, *, forced_tool=None):
                if not self.messages:
                    return await super().complete(messages, tools, forced_tool=forced_tool)
                return failed_after_acquisition(messages)

        session = ResearchSession({}, Controller(call('search_reddit', query='workflow delays', limit=20)),
                                  Sources(*originals), Limits(duration=120), review_on_acquisition=True,
                                  evaluator=Judge())
        original_dispatch = session.dispatch
        async def verify_backpressure(name, arguments):
            result = await original_dispatch(name, arguments)
            if name == 'search_reddit':
                assert session.acquisition_block(name) == 'evaluation_backpressure'
            return result
        session.dispatch = verify_backpressure

        report = await session.run()
        assert report['stop_reason'] == 'strategy_failure'
        assert report['strategy_error'] == 'openrouter: http_401'
        assert report['qualified_count'] == 13
        assert report['state']['unevaluated'] == 0

    asyncio.run(scenario())


def test_evaluation_uses_model_timeout_even_when_network_tool_budget_is_short():
    class Delayed(Model):
        async def complete(self, messages, tools, *, forced_tool=None):
            await asyncio.sleep(.03)
            return await super().complete(messages, tools, forced_tool=forced_tool)

    original = post()
    model = Delayed(call('record_verdicts', verdicts=[verdict_for(original)]))
    session = ResearchSession({}, model, Sources(), Limits(tool_seconds=.01, model_seconds=.2))
    session.collect([original])
    result = asyncio.run(session.execute('evaluate_candidates', json.dumps({'ids': [original['id']]})))
    assert result['accepted_ids'] == [original['id']]


def test_worker_retries_truncated_reviews_in_smaller_groups_without_resubmitting_accepted_ids():
    class Judge(Model):
        def __init__(self):
            super().__init__()
            self.sizes = []
        async def complete(self, messages, tools, *, forced_tool=None):
            ids = json.loads(messages[-1]['content'])['originals']
            self.sizes.append(len(ids))
            if len(ids)==4:
                raise ProviderFailure('openrouter', 'truncated_response')
            return call('record_verdicts', verdicts=[verdict_for(source) for source in ids])

    async def check():
        judge = Judge()
        model = Model()
        session = ResearchSession({}, model, Sources(), review_on_acquisition=True, evaluator=judge)
        session.collect([post(f'post{index}') for index in range(4)])
        await session.review_task
        assert judge.sizes == [4, 2, 2]
        assert len(session.qualified) == 4

    asyncio.run(check())


def test_indexed_links_retrieve_authorized_originals_across_platforms_with_partial_failures(monkeypatch):
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch, PublicConversationSources
    import agentic_providers
    monkeypatch.setattr(agentic_providers, 'reserve_exa_search', lambda: None)
    reddit = 'https://reddit.com/r/example/comments/post1/the_post/'
    bad = 'https://reddit.com/r/example/comments/post3/missing/'
    x = 'https://x.com/fixture/status/12345/'
    started = []

    def handle(request):
        path = request.url.path
        if request.url.host == 'mcp.exa.ai':
            params = json.loads(request.content)['params']['arguments']
            assert params['numResults'] == 8 and 'manual workflow' in params['query']
            assert json.loads(request.content)['params']['name']=='web_search_advanced_exa'
            assert params['startPublishedDate'].endswith('Z')
            domains = params['includeDomains']
            selected_urls = [x] if 'x.com' in domains else [reddit, bad]
            results = [{'url': url, 'title': 'Original conversation', 'publishedDate': FRESH.isoformat()}
                       for url in selected_urls]
            if 'x.com' not in domains:
                results.append({'url': ROOT, 'title': 'Stale index hit',
                                'publishedDate': (FRESH-timedelta(days=40)).isoformat()})
            return httpx.Response(200, json={'result': {'content': [
                {'type': 'text', 'text': json.dumps({'results': results})}]}})
        if path.endswith('/limits'):
            return httpx.Response(200, json={'data': {'limits': {'maxMonthlyUsageUsd': 5},
                                                      'current': {'monthlyUsageUsd': 0}}})
        if request.method == 'POST':
            payload = json.loads(request.content)
            if 'harshmaur' in path:
                assert payload['startUrls'] == [{'url': reddit}, {'url': bad}]
                assert payload['crawlCommentsPerPost'] and payload['maxCommentsPerPost'] == 3
                ids = ('redditRun', 'redditData')
            else:
                assert payload['scrapeType']=='postDetail' and payload['targets']==[x]
                assert payload['findEmails'] is False and payload['includeReplies']
                ids = ('xRun', 'xData')
            started.append(path)
            return httpx.Response(201, json={'data': {'id': ids[0], 'defaultDatasetId': ids[1],
                                                     'status': 'SUCCEEDED', 'usageTotalUsd': .005}})
        if 'redditData' in path:
            return httpx.Response(200, json=[
                {'permalink': '/r/example/comments/post1/the_post/', 'id': 'post1', 'title': 'Original workflow',
                 'author': 'root_author', 'selftext': QUOTE, 'created_utc': FRESH.timestamp()},
                {'permalink': '/r/example/comments/post1/the_post/reply1/', 'dataType': 'comment',
                 'author': 'reply_author', 'body': QUOTE, 'created_utc': FRESH.timestamp()},
                {'permalink': '/r/example/comments/unrelated/elsewhere/', 'title': 'Unrelated returned row',
                 'author': 'other_author', 'body': QUOTE, 'created_utc': FRESH.timestamp()},
            ])
        assert 'xData' in path
        return httpx.Response(200, json=[
            {'id': '12345', 'url': x, 'author': {'username': 'fixture'}, 'text': QUOTE,
             'createdAt': FRESH.isoformat()},
            {'id': '12346', 'url': 'https://x.com/reply/status/12346/', 'author': {'username': 'reply'},
             'text': QUOTE, 'createdAt': FRESH.isoformat(), 'isReply': True, 'conversationId': '12345'},
        ])

    async def check():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            native = ApifyPrepaidSearch(client, 'test-token', Decimal('.5'))
            sources = PublicConversationSources(client, native)
            def qualify(messages):
                originals = json.loads(messages[-1]['content'])['originals']
                return call('record_verdicts', verdicts=[verdict_for(item) for item in originals])
            model = Model(qualify)
            session = ResearchSession({}, model, sources)
            found = await session.execute('search_web', json.dumps(
                {'query': 'manual workflow', 'scope': 'communities'}))
            assert len(found['leads']) == 2 and found['leads'][0]['verified'] is False
            assert found['raw'] == 3 and found['stale_indexed_leads'] == 1
            found_x = await session.execute('search_web', json.dumps(
                {'query': 'manual workflow', 'scope': 'x'}))
            assert found_x['urls'] == [x]
            assert not session.candidates
            result = await session.execute('retrieve_originals', json.dumps(
                {'urls': [reddit, bad, x], 'include_comments': True}))
            assert len(started) == 2
            assert result['retrieved_urls'] == 2 and result['failed_urls'] == {
                bad: 'requested_identity_missing_from_dataset',
            }
            assert set(s['kind'] for s in session.candidates.values()) == {'Post', 'Comment', 'Reply'}
            assert all('thread_context' in source for source in session.candidates.values()
                       if source['kind'] in ('Comment', 'Reply'))
            judged = await session.evaluate(list(session.candidates))
            assert judged['reviewed'] == len(judged['accepted_ids']) == 4
            assert native.usage()['receipt_cost_usd'] == .01

    asyncio.run(check())


def test_settlement_reclaims_capacity_but_parallel_starts_cannot_overreserve():
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch

    async def check():
        started = []
        async def handle(request):
            path = request.url.path
            if path.endswith('/limits'):
                return httpx.Response(200, json={'data': {'limits': {'maxMonthlyUsageUsd': 5},
                                                          'current': {'monthlyUsageUsd': 0}}})
            if request.method == 'POST':
                started.append(path)
                await asyncio.sleep(.01)
                number = str(len(started))
                return httpx.Response(201, json={'data': {'id': 'run'+number, 'defaultDatasetId': 'data'+number,
                                                         'status': 'SUCCEEDED', 'usageTotalUsd': .02}})
            return httpx.Response(200, json=[])
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter = ApifyPrepaidSearch(client, 'test-token', Decimal('.13'))
            result = await asyncio.gather(*(adapter.run_dataset('fixture', 'fixture', .1, {}, 1, 'Reddit')
                                            for _ in range(3)), return_exceptions=True)
            assert len(started) == 2
            assert isinstance(result[2], ProviderFailure) and result[2].status == 'experiment_reservation_limit'
            assert adapter.usage()['gross_reserved_usd'] == .20
            assert adapter.usage()['receipt_cost_usd'] == .04
            assert adapter.usage()['outstanding_reservations_usd'] == 0

    asyncio.run(check())


def test_unfiltered_budget_keeps_gross_exposure_when_receipts_change():
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch

    async def check():
        starts = []
        receipt_cost = .04
        pricing = {'startedAt': '2026-01-01T00:00:00Z', 'pricingModel': 'PAY_PER_EVENT'}

        async def handle(request):
            path = request.url.path
            if path.endswith('/limits'):
                return httpx.Response(200, json={'data': {'limits': {'maxMonthlyUsageUsd': 5},
                                                          'current': {'monthlyUsageUsd': 0}}})
            if path == '/v2/acts/unbounded':
                return httpx.Response(200, json={'data': {'pricingInfos': [{**pricing, 'pricingModel': 'PAY_PER_RESULT'}]}})
            if path == '/v2/acts/fixture':
                return httpx.Response(200, json={'data': {'pricingInfos': [pricing]}})
            if request.method == 'POST':
                starts.append(request.url.params['maxTotalChargeUsd'])
                sequence = str(len(starts))
                return httpx.Response(201, json={'data': {'id': 'run'+sequence, 'defaultDatasetId': 'data'+sequence,
                                                         'status': 'SUCCEEDED', 'usageTotalUsd': .01}})
            if '/actor-runs/' in path:
                return httpx.Response(200, json={'data': {'id': path.rsplit('/', 1)[-1], 'status': 'SUCCEEDED',
                                                         'usageTotalUsd': receipt_cost}})
            return httpx.Response(200, json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter = ApifyPrepaidSearch(client, 'test-token', Decimal('.19'), unfiltered=True)
            with pytest.raises(ProviderFailure, match='actor_charge_cap_unverified'):
                await adapter.run_dataset('unbounded', 'fixture', .06, {}, 1, 'Reddit')
            for _ in range(2):
                await adapter.run_dataset('fixture', 'fixture', .06, {}, 1, 'Reddit')
            with pytest.raises(ProviderFailure, match='experiment_reservation_limit'):
                await adapter.run_dataset('fixture', 'fixture', .06, {}, 1, 'Reddit')
            assert starts == ['0.06', '0.06']
            assert adapter.usage()['receipt_cost_usd'] == .02
            revised = await adapter.reconcile()
            assert revised['gross_reserved_usd'] == .12
            assert revised['receipt_cost_usd'] == .08
            assert revised['financial_headroom_usd'] == .038
            assert await adapter.reconcile() == revised
            receipt_cost = .03
            assert await adapter.reconcile() == revised

    asyncio.run(check())


def test_exa_scoped_community_alias_and_session_cap(monkeypatch):
    from agentic_providers import PublicConversationSources

    monkeypatch.setattr('agentic_providers.reserve_exa_search', lambda: None)
    args = WebSearch(query='how do you track missing deliveries', scope='communities', community='example')
    assert args.scope == 'reddit'
    assert WebSearch(query=args.query, scope='communities').scope == 'communities'
    with pytest.raises(ValueError):
        WebSearch(query=args.query, scope='reddit', community='example/../../')

    async def check():
        submitted = []

        def handle(request):
            submitted.append(json.loads(request.content)['params']['arguments'])
            return httpx.Response(200, json={'jsonrpc': '2.0', 'id': 1, 'result': {
                'content': [{'type': 'text', 'text': '{"results": []}'}]}})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            sources = PublicConversationSources(client, unfiltered=True, exa_limit=1)
            await sources.search_web(args.query, args.scope, community=args.community)
            with pytest.raises(ProviderFailure, match='experiment_search_limit'):
                await sources.search_web('different customer situation', 'reddit')
        assert len(submitted) == 1
        assert submitted[0]['query'] == 'site:reddit.com/r/example '+args.query
        assert submitted[0]['includeDomains'] == ['reddit.com']

    asyncio.run(check())


def test_desktop_benchmark_context_matches_launched_and_unlaunched_projects():
    from app import Project

    root = Path(__file__).resolve().parents[1]
    desktop_context = runpy.run_path(str(root/'scripts/research/verify-agentic.py'))['desktop_research_context']
    payload = {'name': 'Stockroom Notes', 'platform': 'Web', 'status': 'unlaunched', 'url': '',
               'description': 'Keep a shared record of stock counts and handoffs across shop shifts.',
               'category': 'other', 'audience': 'Independent shop managers and stockroom staff.',
               'keywords': ['stock count', 'inventory', 'shift handoff'], 'competitors': [], 'followed_sources': []}
    assert desktop_context(payload) == Project.model_validate(payload).model_dump(mode='json')
    assert desktop_context(payload)['problem'] == '' and desktop_context(payload)['features'] == []
    with pytest.raises(ValueError, match='macOS ResearchBrief fields'):
        desktop_context({**payload, 'problem': 'Manually supplied benchmark context'})
    with pytest.raises(ValueError, match='requires an audience and research keywords'):
        desktop_context({**payload, 'keywords': []})

    launched = {**payload, 'status': 'launched', 'url': 'https://example.com/stockroom'}
    metadata = {'source_url': launched['url'], 'metadata': {
        'description': 'Keep a shared record of stock counts across shop shifts.',
        'details': {'headings': ['Shift notes and register handoffs']}}}
    context = desktop_context(launched, metadata)
    assert context['description'].startswith(launched['description'])
    assert 'Publisher details' in context['description']
    assert 'Shift notes and register handoffs' in context['description']
    assert context['problem'] == '' and context['features'] == []
    with pytest.raises(ValueError, match='must belong to this launched desktop project'):
        desktop_context(payload, metadata)


def test_cancelled_actor_remains_reserved_until_receipt_reconciles():
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch

    async def check():
        polling = asyncio.Event()
        finished = False

        async def handle(request):
            if request.url.path.endswith('/limits'):
                return httpx.Response(200, json={'data': {'limits': {'maxMonthlyUsageUsd': 5},
                                                          'current': {'monthlyUsageUsd': 0}}})
            if request.method == 'POST':
                return httpx.Response(201, json={'data': {'id': 'run1', 'defaultDatasetId': 'dataset1',
                                                         'status': 'RUNNING'}})
            if finished:
                return httpx.Response(200, json={'data': {'id': 'run1', 'status': 'SUCCEEDED',
                                                         'usageTotalUsd': .015}})
            polling.set()
            await asyncio.sleep(3600)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter = ApifyPrepaidSearch(client, 'test-token', Decimal('.2'))
            task = asyncio.create_task(adapter.run_dataset('fixture', 'fixture', .1, {}, 1, 'Reddit'))
            await polling.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert adapter.usage()['outstanding_reservations_usd'] == .1
            assert adapter.runs == {'run1': 'RUNNING'}
            finished = True
            after = await adapter.reconcile()
            assert after['outstanding_reservations_usd'] == 0
            assert after['receipt_cost_usd'] == .015

    asyncio.run(check())


def test_research_cannot_submit_early_treating_pending_originals_as_complete():
    async def check():
        started = asyncio.Event()
        release = asyncio.Event()

        class Judge(Model):
            async def complete(self, messages, tools, *, forced_tool=None):
                started.set()
                await release.wait()
                candidates = json.loads(messages[-1]['content'])['originals']
                return call('record_verdicts', verdicts=[verdict_for(source) for source in candidates])

        session = ResearchSession({}, Model(), Sources(), review_on_acquisition=True, evaluator=Judge())
        session.collect([post()])
        await started.wait()
        refused = await session.execute('submit_results', '{"ids":[],"reason":"acquisition_exhausted"}')
        assert refused['error'] == 'evaluations_pending'
        release.set()
        await session.review_task
        assert len(session.qualified) == 1

    asyncio.run(check())


def test_controller_context_does_not_retransmit_full_evidence_or_reasoning():
    session = ResearchSession({'name': 'Fixture'}, Model(), Sources())
    original = post()
    original['summary'] = 'Old source contents.'*400
    session.collect([original])
    for index in range(20):
        session.trace.append({'tool': 'search_web', 'arguments': {'query': f'workflow {index}'},
                              'outcome': {'returned': 8, 'source_ids': ['unused-record']*20}})
    passed = session.context(None)
    encoded = json.dumps(passed)
    assert [message['role'] for message in passed] == ['system', 'user']
    assert 'Old source contents.' not in encoded
    assert 'unused-record' not in encoded
    assert 'workflow 19' in encoded and 'workflow 0"' not in encoded
    assert len(encoded) < 6000


def test_worker_reserves_last_model_request_for_qualification():
    async def check():
        first = post()
        class Controller(Model):
            async def complete(self, messages, tools, *, forced_tool=None):
                assert forced_tool is None
                return await super().complete(messages, tools, forced_tool=forced_tool)

        judge = Model(call('record_verdicts', verdicts=[verdict_for(first)]))
        session = ResearchSession({}, Controller(call('search_reddit', query='workflow delays')),
                                  Sources(first), Limits(model_requests=2), review_on_acquisition=True,
                                  evaluator=judge)
        report = await session.run()
        assert report['stop_reason'] == 'evaluation_capacity_reserved'
        assert report['request_breakdown']['strategy'] == 1
        assert report['request_breakdown']['evaluation'] == 1
        assert report['qualified_count'] == 1

    asyncio.run(check())


def test_discovery_accepts_a_first_search_without_an_intent_or_plan():
    from agentic_intent import lead_identifier
    from agentic_providers import original_key

    class ExaFixture(Sources):
        async def search_web(self, query, scope, limit=8, community=None):
            self.calls.append((query, scope))
            return {'urls': [ROOT], 'communities': ['example'],
                    'leads': [{'url': ROOT, 'verified': False, 'title': 'Unpaid balances'}],
                    'executed_query': 'site:reddit.com '+query, 'provider': 'exa'}

    async def check():
        sources = ExaFixture()
        session = ResearchSession({'description': 'Tracks unpaid invoices for independent consultancies.'},
                                  Model(), sources, discovery_only=True)
        invalid = await session.execute('search_web', json.dumps({'scope': 'reddit'}))
        assert invalid['invalid_fields'][0] == {'field': 'query', 'type': 'missing'}
        result = await session.execute('search_web', json.dumps(
            {'query': 'cannot tell which client still owes me', 'scope': 'reddit'}))
        assert result['leads'][0]['verified'] is False
        assert sources.calls
        identifier = lead_identifier(original_key(ROOT))
        assessed = await session.execute('assess_indexed_leads', json.dumps({'decisions': [
            {'id': identifier, 'disposition': 'promising', 'reason': 'Current invoice reconciliation failure'},
        ]}))
        assert assessed['dispositions'] == {'promising': 1}
        assert session.leads_by_id[identifier]['observations'][0]['purpose'] is None
        assert session.leads_by_id[identifier]['observations'][0]['query'].startswith('site:reddit.com')
        assert not session.candidates
        assert 'retrieve_originals' not in session.definitions

    asyncio.run(check())


def test_selective_retrieval_skips_irrelevant_indexed_leads_and_keeps_intent_provenance():
    from agentic_intent import lead_identifier
    from agentic_providers import original_key
    other = 'https://reddit.com/r/example/comments/post2/'

    class FixtureSources(Sources):
        async def search_web(self, query, scope, limit=8, community=None):
            return {'urls': [ROOT, other], 'communities': ['example'], 'leads': [
                {'url': url, 'verified': False} for url in (ROOT, other)],
                'executed_query': query, 'provider': 'exa'}

        async def retrieve_originals(self, urls, expand=False):
            self.calls.append(urls)
            assert urls == [ROOT]
            return [post()], {}

    async def scenario():
        sources = FixtureSources()
        session = ResearchSession({'description': 'Tracks unpaid invoices for independent consultancies.'},
                                  Model(), sources, intent_driven=True)
        await session.execute('search_web', json.dumps(
            {'query': 'uncertain outstanding payment balances', 'scope': 'reddit',
             'purpose': 'Investigate where actual reconciliation breaks down'}))
        await session.execute('assess_indexed_leads', json.dumps({'decisions': [
            {'id': lead_identifier(original_key(other)), 'disposition': 'irrelevant',
             'reason': 'This is a product promotion'},
        ]}))
        results = await session.execute('retrieve_originals', json.dumps(
            {'urls': [ROOT, other], 'purpose': 'The excerpt leaves the cause unresolved'}))
        assert results['requested_urls'] == results['retrieved_urls'] == 1
        assert results['failed_urls'] == {other: 'not_selected_for_original_retrieval'}
        assert session.source_provenance[post()['id']][-1]['observations'][0]['purpose'] == 'Investigate where actual reconciliation breaks down'
        quality = session.acquisition_quality([], {})
        assert quality['retrieval_success_rate'] == 1
        assert quality['acquisition_cost_per_qualified_usd'] is None

    asyncio.run(scenario())


def test_qualifies_and_returns_all_one_hundred_originals_within_fixture_budget():
    class Judge(Model):
        async def complete(self, messages, tools, *, forced_tool=None):
            evidence = json.loads(messages[-1]['content'])['originals']
            return call('record_verdicts', verdicts=[verdict_for(item) for item in evidence])

    async def check():
        originals = [post(f'post{index}') for index in range(100)]
        session = ResearchSession({}, Model(call('submit_results', reason='target_met')),
                                  Sources(), Limits(review_batch=6), evaluator=Judge(),
                                  review_on_acquisition=True, intent_driven=True)
        session.collect(originals)
        report = await session.run()
        assert report['stop_reason'] == 'target_met'
        assert report['qualified_count'] == 100
        assert len(report['state']['qualified_ids']) == len(report['results']) == 100
        assert report['qualified_at_seconds'][180] == 100
        assert report['milestone_seconds'][15] is not None
        assert any(entry['tool'] == 'evaluate_candidates' and entry.get('trigger') == 'acquisition'
                   for entry in report['trace'])

    asyncio.run(check())


def test_controller_searches_first_and_changes_query_after_empty_discovery():
    class Exa(Sources):
        async def search_web(self, query, scope, limit=8, community=None):
            self.calls.append((query, scope))
            if len(self.calls)==1:
                return {'urls': [], 'communities': [], 'leads': []}
            return {'urls': [ROOT], 'communities': ['example'], 'leads': [
                {'url': ROOT, 'verified': False, 'title': 'I cannot tell which invoice is unpaid',
                 'community': 'example'}]}

    def adapt(messages):
        state = json.loads(messages[-1]['content'])
        assert state['returned'] == 0
        return call('search_web', query='cannot tell what a client still owes', scope='reddit', community='example',
                    purpose='Find people describing reconciliation problems in their own language')

    def classify(messages):
        state = json.loads(messages[-1]['content'])
        assert state['community_evidence'] == {'example': {'unassessed': 1}}
        lead = state['unassessed_indexed_leads'][0]
        return call('assess_indexed_leads', decisions=[{'id': lead['id'], 'disposition': 'promising'}])

    def finish(messages):
        state = json.loads(messages[-1]['content'])
        assert state['community_evidence'] == {'example': {'promising': 1}}
        return call('submit_results', reason='discovery_complete')

    class Controller(Model):
        async def complete(self, messages, tools, *, forced_tool=None):
            assert forced_tool is None
            assert 'record_research_plan' not in [item['function']['name'] for item in tools]
            assert 'search_web' in [item['function']['name'] for item in tools]
            return await super().complete(messages, tools, forced_tool=forced_tool)

    controller = Controller(call('search_web', query='invoice tracking tool', scope='reddit'),
                            adapt, classify, finish)
    session = ResearchSession({'description': 'Tracks unpaid invoices for independent consultancies.'},
                              controller, Exa(), discovery_only=True)
    report = asyncio.run(session.run())
    assert report['stop_reason'] == 'discovery_complete'
    assert report['request_breakdown']['strategy'] == 4
    assert report['acquisition_quality']['unique_indexed_leads'] == 1
    assert report['communities_searched'] == ['example']


def test_keyless_advanced_exa_empty_envelope_is_a_successful_zero_hit():
    from agentic_providers import advanced_indexed_candidates

    text = json.dumps({'requestId': 'fixture', 'resolvedSearchType': '', 'searchTime': 41.1})
    assert advanced_indexed_candidates(text, 6, FRESH) == ([], 0, 0)
    with pytest.raises(ProviderFailure, match='malformed_structured_results'):
        advanced_indexed_candidates('{"unrecognized": true}', 6, FRESH)


def test_balanced_audit_keeps_labels_out_of_evaluator_input():
    from agentic_recovery import evaluate_sample

    originals = [post(f'sample{index}', text=QUOTE+f' Example {index}.') for index in range(3)]

    def respond(messages):
        candidates = json.loads(messages[-1]['content'])['originals']
        assert all('label' not in item and 'sample_id' not in item for item in candidates)
        return call('record_verdicts', verdicts=[verdict_for(candidates[0]),
                                                 verdict_for(candidates[1], 'irrelevant')])

    sample = [{'label': label, 'source': source} for label, source in zip(
        ('conversation', 'non_conversation', 'ambiguous'), originals)]
    report = asyncio.run(evaluate_sample({}, sample, Model(respond)))
    assert report['requests'] == 1
    assert report['completed'] == 2
    assert report['metrics'] == {'correct_accept': 1, 'correct_reject': 1, 'incomplete': 1,
                                 'accepted_quotes': 1, 'exact_accepted_quotes': 1}


def test_experimental_relevance_input_omits_date_fields_that_force_recent_sort():
    from agentic_providers import reddit_relevance_input

    historic = {'searchTerms': ['first customers indie app'], 'searchSort': 'new', 'searchTime': 'week',
                'postedAfter': '30 days', 'postedBefore': '1 day', 'withinCommunity': 'example'}
    current = reddit_relevance_input(historic)
    assert current == {'searchTerms': ['first customers indie app'], 'searchSort': 'relevance',
                       'searchTime': 'month', 'withinCommunity': 'example'}
    assert historic['postedAfter'] == '30 days'


def test_original_retrieval_distinguishes_empty_removed_and_mismatched_rows():
    from agentic_providers import matched_originals

    assert matched_originals([], 0, 'Reddit', [ROOT], False)[1] == {ROOT: 'empty_original_dataset'}
    removed = {'permalink': '/r/example/comments/post1/', 'selftext': '[removed]'}
    assert matched_originals([removed], 1, 'Reddit', [ROOT], False)[1] == {ROOT: 'deleted_or_removed_original'}
    other = {'permalink': '/r/example/comments/post2/', 'selftext': QUOTE}
    assert matched_originals([other], 1, 'Reddit', [ROOT], False)[1] == {ROOT: 'mismatched_original_identity'}


def test_unfiltered_exposes_off_scope_and_promotional_results_with_integrity_accounting(monkeypatch):
    from agentic_providers import PublicConversationSources
    from agentic_unfiltered import UnfilteredResearchSession

    monkeypatch.setattr('agentic_providers.reserve_exa_search', lambda: None)
    x = 'https://x.com/public/status/12345/'
    stale = 'https://reddit.com/r/example/comments/oldsource/'
    bad = 'https://reddit.com/r/example/comments/baddate/'
    changes = 'https://reddit.com/r/example/comments/actualdate/'
    date = FRESH.isoformat()
    old = (FRESH-timedelta(days=37)).isoformat()

    def handle(request):
        if request.url.host == 'mcp.exa.ai':
            payload = json.loads(request.content)['params']
            assert payload['name'] == 'web_search_advanced_exa'
            assert payload['arguments']['includeDomains'] == ['reddit.com']
            assert payload['arguments']['startPublishedDate'].endswith('Z')
            results = [
                {'url': ROOT, 'title': 'Ad', 'publishedDate': date, 'highlights': ['Buy this app']},
                {'url': ROOT+'new-slug/', 'publishedDate': date},
                {'url': x, 'title': 'Off-platform result'},
                {'url': stale, 'publishedDate': old},
                {'url': bad, 'publishedDate': 'not a date'},
                {'url': changes, 'publishedDate': date},
                {'url': 'https://example.com/uncanonical'},
            ]
            return httpx.Response(200, json={'result': {'content': [
                {'type': 'text', 'text': json.dumps({'results': results})}]}})
        name = 'actualdate' if 'actualdate' in request.url.path else 'post1'
        stamp = (FRESH-timedelta(days=37) if name=='actualdate' else FRESH).timestamp()
        return httpx.Response(200, json=[{'data': {'children': [{'kind': 't3', 'data': {
            'id': name, 'author': 'author', 'created_utc': stamp, 'title': 'Ad',
            'selftext': 'Buy it', 'permalink': f'/r/example/comments/{name}/'}}]}}, {'data': {'children': []}}])

    def next_search(messages):
        state = json.loads(messages[-1]['content'])
        assert state['product']['capabilities'] == ['Track balances']
        assert any(row['title'] == 'Ad' for row in state['recent_results'])
        return call('submit_results')

    async def run():
        model = Model(call('search_web', query='how do I track unpaid invoices', purpose='Find owner workflows',
                           scope='reddit', limit=2, community='example'), next_search)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            session = UnfilteredResearchSession({'capabilities': ['Track balances']}, model,
                                                PublicConversationSources(client, unfiltered=True))
            report = await session.run()
        offered = {item['function']['name'] for item in model.messages[0][1]}
        assert offered == {'search_web', 'search_reddit', 'explore_reddit_community', 'get_research_state', 'submit_results'}
        assert report['request_breakdown'].get('evaluation', 0) == 0
        assert report['funnel']['raw_search_rows'] == 7
        assert report['funnel']['excluded_search_rows'] == {'duplicates': 1, 'malformed': 2, 'stale': 1}
        assert report['funnel']['stale_after_original_retrieval'] == 1
        assert report['funnel']['distinct_acquired'] == 3 and report['funnel']['distinct_results'] == 2
        assert report['funnel']['retrieved_originals'] == 1
        reddit, x_result = report['results']
        assert reddit['original']['summary'] == 'Buy it'
        assert reddit['indexed']['verified'] is False
        assert reddit['searches'][0]['query'].startswith('site:reddit.com/r/example')
        assert x_result['indexed']['freshness_hint'] == 'unknown'
        assert x_result['original'] is None and x_result['retrieval_status'] == 'original_route_unavailable'
        assert report['trace'][0]['outcome']['scope_mismatches'] == 1

    asyncio.run(run())


def test_unfiltered_result_delivery_has_no_hundred_result_ceiling():
    from agentic_unfiltered import UnfilteredResearchSession

    class IndexedSources(Sources):
        async def search_web(self, query, scope, limit, community):
            leads = [{'url': f'https://x.com/public/status/{query[-2:]}{index:02}/',
                      'platform': 'X', 'title': 'Unrelated material'} for index in range(limit)]
            return {'urls': [lead['url'] for lead in leads], 'leads': leads, 'communities': [], 'raw': len(leads)}

    actions = [call('search_web', scope='x', query=f'unique query {index:02}', limit=12) for index in range(10)]
    model = Model(*actions, call('submit_results'))
    report = asyncio.run(UnfilteredResearchSession({}, model, IndexedSources()).run())
    assert len(report['results']) == report['funnel']['distinct_results'] == 120
    assert all(row['retrieval_status'] == 'original_route_unavailable' for row in report['results'])


def test_unfiltered_repeat_feedback_preserves_tool_budget_for_a_different_search():
    from agentic_unfiltered import UnfilteredResearchSession

    sources = Sources()
    first = call('search_reddit', query='find applications without users', limit=4)
    repeat = call('search_reddit', query='applications without users find', limit=4)

    def adapt(messages):
        state = json.loads(messages[-1]['content'])
        assert 'one new customer situation' in state['instruction']
        assert state['state']['tool_calls_remaining'] == 1
        assert [t['query'] for t in state['recent_searches']] == ['find applications without users']
        assert state['blocked_repeats'] == [{'tool': 'search_reddit', 'query': 'applications without users find',
                                             'community': None, 'reason': 'duplicate_operation'}]
        return call('search_web', query='I keep sending cold emails and nobody replies', scope='reddit')

    model = Model(first, repeat, adapt)
    report = asyncio.run(UnfilteredResearchSession({}, model, sources, Limits(tool_calls=2)).run())
    assert len(sources.calls) == report['tool_calls_used'] == 2
    assert report['blocked_repeat_searches'] == 1
    assert len(report['trace']) == 3
    assert report['funnel']['distinct_results'] == 1


def test_demo_x_adapter_is_paused_only_for_unfiltered_experiments(monkeypatch):
    from decimal import Decimal
    from agentic_providers import ApifyPrepaidSearch, PublicConversationSources
    from agentic_unfiltered import UnfilteredResearchSession

    monkeypatch.setenv('OUTLOUD_X_COLLECTOR', 'apidojo')
    monkeypatch.delenv('OUTLOUD_X_FALLBACK_COLLECTORS', raising=False)
    filtered = ApifyPrepaidSearch(None, 'test-token', Decimal('.10'))
    unfiltered = ApifyPrepaidSearch(None, 'test-token', Decimal('.10'), unfiltered=True)
    assert filtered.x_search_adapters == ['apidojo']
    assert unfiltered.x_search_adapters == []
    assert unfiltered.capabilities()['apify']['paused_operations']['apidojo~twitter-scraper-lite'] == 'demo_only_previous_run'
    session = UnfilteredResearchSession({}, Model(), PublicConversationSources(None, unfiltered, unfiltered=True))
    assert 'search_x' not in session.definitions
    assert 'search_web' in session.definitions


def test_unfiltered_replay_includes_historical_rejections_and_matches_original_identity():
    from agentic_unfiltered import replay_discovery

    first = {'id': 'lead-one', 'url': ROOT, 'platform': 'Reddit', 'title': 'Promotion', 'verified': False,
             'observations': [{'query': 'what do clients owe me'}], 'preliminary_decision': {'disposition': 'irrelevant'}}
    second = {**first, 'id': 'lead-two', 'url': 'https://reddit.com/r/example/comments/post2/'}
    discovery = {'indexed_leads': [first, second], 'duration_seconds': 2, 'model_requests': 1, 'model_usage': {},
                 'communities_discovered': ['example'], 'trace': [{'tool': 'search_web', 'outcome': {'raw': 4, 'returned': 3}}]}
    native = {**post(), 'url': ROOT+'title-alias/'}
    audit = {'batches': [{'items': [{'url': first['url'], 'source': native,
                                    'eligible': True, 'decision': 'promotional'}]}]}
    report = replay_discovery(discovery, audit)
    assert report['funnel']['excluded_search_rows'] == {'duplicates': 1, 'unclassified_prior_adapter_exclusions': 1}
    assert report['new_model_requests'] == report['new_acquisition_requests'] == 0
    assert report['results'][0]['original'] == native
    assert report['results'][0]['historical_decisions']['original'] == 'promotional'
    assert report['results'][1]['retrieval_status'] == 'not_attempted'
