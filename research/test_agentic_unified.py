"""Offline coverage for the three experimental objectives and their shared resources."""
import asyncio
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import json

import httpx
import pytest

from agentic_providers import ApifyPrepaidSearch, ProviderFailure
from agentic_research import Limits
from agentic_unified import UnifiedRedditSearch, UnifiedResearchSession, unified_evidence_markdown
from agentic_unified_sources import UnifiedSources, media_key
from research_providers import sources_from_media_rows
from test_agentic_research import Model, call, post

PRODUCT = {'name':'Stockroom Notes', 'platform':'Web', 'status':'unlaunched', 'url':'',
           'description':'Keep a shared record of stock counts and handoffs across shop shifts.',
           'audience':'Independent shop managers and stockroom staff.', 'keywords':['stock count','inventory']}
WEBSITE = 'https://fixture.example/'
PURPOSE = 'Learn how staff hand off work between shifts'
STAMP = datetime.now(timezone.utc).isoformat()


def media(index, owner='verifiedbrand', *, caption=''):
    return {'url':f'https://www.instagram.com/reel/abc_{index}/','ownerUsername':owner,'caption':caption,
            'timestamp':STAMP,'likesCount':index,'videoViewCount':120,'type':'Video'}


def turns(*calls):
    return {'tool_calls':[t for row in calls for t in row['tool_calls']]}


class Sources(UnifiedSources):
    def __init__(self):
        super().__init__(None)
        self.entered = set()
        self.ready = asyncio.Event()
        self.paid = Counter()

    async def concurrent(self, section):
        self.entered.add(section)
        if len(self.entered) == 3:
            self.ready.set()
        await self.ready.wait()

    async def search_reddit(self, query, community, limit=6):
        await self.concurrent('conversations')
        return [post()]

    async def search_index(self, query, limit, *, products=False):
        if products:
            await self.concurrent('competitors')
            return [{'url':WEBSITE,'title':'Fixture inventory tool','highlights':['Public page']}]
        return [{'url':'https://www.instagram.com/p/new_indexed/','title':'Stockroom tip','publishedDate':STAMP}]

    async def publisher_site(self, url):
        return {'website':url,'title':'Fixture inventory tool','description':'Stock counts for small shops.',
                'profiles':{'Instagram':[{'handle':'verifiedbrand','url':'https://instagram.com/verifiedbrand/'}]},
                'verification_basis':'public_publisher_site_outbound_link'}

    async def collect_media(self, platform, action, target, limit, lane):
        self.paid[(action,lane)] += 1
        if action == 'lookup':
            raise ProviderFailure('apify','http_403')
        if action == 'publisher':
            raw = [media(2,'different_account'),media(3),media(20)]
        else:
            await self.concurrent('for_you')
            raw = [media(index) for index in range(1,19)]
        return sources_from_media_rows(raw,platform,unfiltered=True),len(raw),{'status':'SUCCEEDED'}


def test_unified_delivery_is_concurrent_unfiltered_and_reuses_verified_sources():
    async def exercise():
        sources = Sources()
        events = []
        first = turns(
            call('search_reddit', query='why do we keep losing count sheets', scope='reddit', purpose=PURPOSE),
            call('search_products', query='shared stock count tools for independent shops', purpose=PURPOSE),
            call('search_media',query='#inventory',platform='Instagram',mode='hashtag',purpose=PURPOSE,limit=20),
        )
        verify = call('verify_competitor',url=WEBSITE,relation='direct',purpose='Same small shop stock handoff')
        indexed = call('search_media_index',query='stockroom shift handoff checklist ideas',purpose=PURPOSE)

        def next_turn(messages):
            context = json.loads(messages[-1]['content'])
            assert context['product'] == PRODUCT
            assert context['state']['sections']['for_you']['verified_originals'] == 18
            assert context['state']['sections']['competitors']['verified_originals'] == 18
            assert 'get_research_state' not in session.definitions
            competitor = context['verified_competitors'][0]['id']
            return turns(call('publisher_posts',competitor_id=competitor,platform='Instagram',
                              handle='verifiedbrand',purpose=PURPOSE),
                         call('retrieve_media',urls=['https://instagram.com/p/new_indexed/'],purpose=PURPOSE))

        model = Model(first,verify,indexed,next_turn,call('finish_section',section='competitors'),call('submit_results'))
        session = UnifiedResearchSession(PRODUCT,model,sources,Limits(duration=8),on_progress=events.append)
        report = await session.run()
        assert sources.entered == {'conversations','competitors','for_you'}
        assert report['sections']['competitors']['status'] == 'finished'
        assert report['sections']['competitors']['verified_originals'] == 19
        assert report['sections']['for_you']['distinct'] == 19
        assert report['sections']['for_you']['verified_originals'] == 18
        assert report['sections']['conversations']['verified_originals'] == 1
        assert report['distinct_media_originals'] == 19
        assert report['sections']['for_you']['publications'][-1]['retrieval_status'] == 'apify: http_403'
        assert sources.paid[('lookup','for_you')] == 1
        assert report['sections']['for_you']['publications'][0]['original']['summary'] == ''
        assert report['sections']['for_you']['publications'][0]['original']['metrics']['shares'] is None
        assert any(event.get('section') == 'conversations' and event.get('record') for event in events)
        assert any(event.get('section') == 'competitors' and event['state']['finished_at_seconds'] is not None
                   for event in events)
        assert 'Fixture inventory tool (direct)' in unified_evidence_markdown(report)
        assert report['model_requests'] == 6
        assert not {'evaluate_candidates','assess_indexed_leads'} & set(session.definitions)

    asyncio.run(exercise())


def test_unified_search_rejects_unproductive_rephrases_and_exhausted_route():
    async def exercise():
        sources = Sources()
        sources.exa_limit = 1

        async def empty(query, limit, *, products=False):
            sources.exa_searches += 1
            return []

        sources.search_index = empty
        session = UnifiedResearchSession(PRODUCT,Model(),sources)
        first = await session.execute('search_products',json.dumps(dict(query='find a stock tool',purpose=PURPOSE)))
        assert first['unique_added'] == 0
        repeat = await session.execute('search_products',json.dumps(dict(query='look for a stock app',purpose=PURPOSE)))
        assert repeat['error'] == 'unproductive_expansion'
        limit = await session.execute('search_media_index',json.dumps(dict(query='different direction',purpose=PURPOSE)))
        assert limit['error'] == 'exa: provider_capacity_unavailable'
        assert sources.exa_searches == 1

    asyncio.run(exercise())
    assert UnifiedRedditSearch(query='lost count sheets',scope='reddit').query == 'lost count sheets'
    with pytest.raises(ValueError):
        UnifiedRedditSearch(query='lost count sheets',scope='x')
    assert media_key('https://instagram.com/p/abC123/') == media_key('https://instagram.com/reel/abC123/')
    assert media_key('https://instagram.com/reel/abC123/extra/') is None


def test_shared_budget_protects_an_unserved_section_and_attributes_settlement():
    async def exercise():
        starts = []
        pricing = {'startedAt':'2026-01-01T00:00:00Z','pricingModel':'PAY_PER_EVENT'}

        def handle(request):
            path = request.url.path
            if path.endswith('/limits'):
                return httpx.Response(200,json={'data':{'limits':{'maxMonthlyUsageUsd':5},
                                                         'current':{'monthlyUsageUsd':0}}})
            if request.method == 'POST':
                starts.append(request.url.params['maxTotalChargeUsd'])
                index = str(len(starts))
                return httpx.Response(201,json={'data':{'id':'run'+index,'defaultDatasetId':'data'+index,
                                                        'status':'SUCCEEDED','usageTotalUsd':.02}})
            if '/acts/' in path:
                return httpx.Response(200,json={'data':{'pricingInfos':[pricing]}})
            return httpx.Response(200,json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            actor = ApifyPrepaidSearch(client,'offline-fixture',Decimal('.25'),unfiltered=True)
            actor.lane_floors = {'conversations':60_000,'for_you':100_000}
            await actor.run_dataset('fixture','search',.06,{},1,'Reddit')
            with pytest.raises(ProviderFailure,match='experiment_reservation_limit'):
                await actor.run_dataset('fixture','search',.06,{},1,'Reddit')
            await actor.run_dataset('fixture','search',.10,{},1,'Instagram',lane='for_you')
            assert starts == ['0.06','0.1']
            assert actor.totals() == (40000,0,160000)
            assert actor.totals('conversations') == (20000,0,60000)
            assert actor.totals('for_you') == (20000,0,100000)

    asyncio.run(exercise())


def test_unified_recovery_offers_next_operations_after_a_replayed_batch():
    session = UnifiedResearchSession(PRODUCT,Model(),Sources())
    session.product_leads[WEBSITE] = {'url':WEBSITE,'title':'Warehouse Helper','excerpt':'Public site'}
    session.trace.extend({'tool':name,'outcome':{'error':'duplicate_operation'}} for name in
                         ('search_web','search_products','search_media_index'))
    state = json.loads(session.context(None)[-1]['content'])
    assert state['paused_after_repetition'] == ['search_media_index','search_products','search_web']
    names = {item['function']['name'] for item in session.strategy_tools()}
    assert 'verify_competitor' in names
    assert not {'search_web','search_products','search_media_index'} & names
    assert session.context(None)
    assert 'search_products' in {item['function']['name'] for item in session.strategy_tools()}


def test_publisher_site_preserves_only_unambiguous_platform_attribution(monkeypatch):
    monkeypatch.setattr('app.page_metadata',lambda url: {
        'url':url,'title':'Warehouse Helper','description':'Inventory management for independent shops.',
        'social_links':['https://www.instagram.com/warehousehelper/','https://www.instagram.com/partner/',
                        'https://www.tiktok.com/@warehousehelper/']})
    result = asyncio.run(UnifiedSources(None).publisher_site(WEBSITE))
    assert result['profiles'] == {'TikTok':[{'handle':'warehousehelper','url':'https://www.tiktok.com/@warehousehelper/'}]}
