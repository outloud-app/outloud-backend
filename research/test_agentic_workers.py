import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal

import httpx
import pytest
from agentic_providers import ApifyPrepaidSearch, ModelReply, ProviderFailure
from agentic_ranking import media_attention, rank_arguments, rank_saved, ranked_ids
from agentic_research import Limits
from agentic_workers import InferenceBudget, SpecializedResearchSession
from test_agentic_research import call, post
from test_agentic_unified import PRODUCT, PURPOSE, WEBSITE, Sources, media
from research_providers import sources_from_media_rows
from agentic_unified_sources import UnifiedSources


class TestSources(Sources):
    __test__ = False

    def media_status(self,platform,action):
        return 'available' if platform=='Instagram' else 'paused'

    async def search_index(self,query,limit,*,products=False):
        if products:
            return await super().search_index(query,limit,products=True)
        await self.concurrent('for_you')
        return [{'url':'https://www.instagram.com/p/new_indexed/','title':'Stockroom organization',
                 'publishedDate':datetime.now(timezone.utc).isoformat()}]

    async def collect_media(self,platform,action,target,limit,lane):
        self.paid[(action,lane)] += 1
        if action=='lookup':
            row={**media(1,'creator',caption='Count the back shelf before the shift changes.'),
                 'url':'https://www.instagram.com/reel/new_indexed/'}
        else:
            row=media(20,'verifiedbrand',caption='Keep handoff notes with each count.')
        return sources_from_media_rows([row],platform,unfiltered=True),1,{'status':'SUCCEEDED'}


class WorkerModel:
    name = 'offline'
    usage = {}

    def __init__(self):
        self.turns = {}
        self.ranking_calls = 0

    def remaining(self):
        return 30

    async def complete(self,messages,tools,*,forced_tool=None):
        state = json.loads(messages[-1]['content'])
        if forced_tool:
            self.ranking_calls += 1
            lane = state['section']
            rows = [{'id':row['id'],'score':.8,'reason':'Specific workflow evidence',
                     'routes':[{'section':'competitors','reason':'Look for inventory substitutes'}]
                     if lane=='conversations' else []} for row in state['publications']]
            return ModelReply(call('rank_publications',rankings=rows),100,{'prompt_tokens':100,
                                                                          'completion_tokens':32,'cost':0})
        lane = state['section']
        assert state['project']==PRODUCT
        names = {item['function']['name'] for item in tools}
        assert {'search_products','search_media','search_reddit'}.intersection(names) <= {
            'competitors':{'search_products'},'for_you':{'search_media'},'conversations':{'search_reddit'}}[lane]
        self.turns[lane] = self.turns.get(lane,0)+1
        if self.turns[lane]==1:
            return {'conversations':call('search_reddit',query='losing stock count sheets',purpose=PURPOSE),
                    'competitors':call('search_products',query='shared inventory tools',purpose=PURPOSE),
                    'for_you':call('search_media_index',query='warehouse handoff training',purpose=PURPOSE)}[lane]
        if lane=='competitors' and self.turns[lane]==2:
            assert state['candidate_sites'][0]['publisher_accounts']['Instagram']
            return call('verify_competitor',url=WEBSITE,relation='direct',purpose=PURPOSE)
        return call('submit_results')


def test_workers_use_narrow_contexts_and_finish_independently_with_automatic_originals():
    async def exercise():
        events=[]
        source=TestSources()
        model=WorkerModel()
        run=SpecializedResearchSession(PRODUCT,model,source,Limits(duration=6,model_requests=12),
                                       on_progress=events.append)
        report=await run.run()
        assert report['stop_reason']=='workers_finished'
        assert source.entered=={'conversations','for_you','competitors'}
        assert model.turns=={'conversations':2,'competitors':3,'for_you':2}
        assert model.ranking_calls==3
        assert source.paid=={('lookup','for_you'):1,('publisher','competitors'):1}
        for lane,values in report['sections'].items():
            assert values['status']=='finished'
            assert values['verified_originals']==1
            assert values['ranked_ids'] and values['unranked']==0
            first=next(i for i,event in enumerate(events) if event.get('section')==lane and event.get('record'))
            ranked=next(i for i,event in enumerate(events) if event.get('section')==lane and event.get('ranking_revision'))
            assert first<ranked
        assert report['sections']['competitors']['routed_leads']==1
        assert report['ranking_usage']['prompt_tokens']==300

    asyncio.run(exercise())


def test_request_budget_protects_multiple_turns_for_unserved_workers_and_releases_stopped_holds():
    budget=InferenceBudget(15)
    assert budget.initial_turns==3 and budget.ranking_reserve==3
    budget.calls['conversations']=6
    assert budget.available('conversations') is None
    assert budget.available('for_you') is True
    budget.finish('competitors')
    assert budget.available('conversations') is True
    budget.calls['ranking']=3
    assert budget.available('ranking') is False
    budget.finish('conversations')
    budget.finish('for_you')
    assert budget.available('ranking') is True


def test_ranking_is_advisory_and_failed_batches_preserve_acquisition_order():
    rows=[{'id':f'post-{n}','original':post(f'post{n}'),'platform':'Reddit'} for n in range(4)]
    rows[3]['original']=None
    result=rank_arguments(call('rank_publications',rankings=[
        {'id':'post-1','score':0,'reason':'Low relevance'},
        {'id':'post-0','score':.9,'reason':'Useful problem'},
        {'id':'post-2','score':2,'reason':'Invalid'},
        {'id':'unknown','score':.8,'reason':'Not requested'}]),{r['id'] for r in rows},'conversations')
    assert set(result)=={'post-0','post-1'}
    assert ranked_ids(rows,result)==[r['id'] for r in rows]

    class FailingModel(WorkerModel):
        async def complete(self,*args,**kwargs):
            raise ProviderFailure('openrouter','http_503')

    out=asyncio.run(rank_saved(FailingModel(),PRODUCT,'conversations',rows,1))
    assert out['unranked']==4
    assert out['ranked_ids']==out['acquisition_order']


def test_worker_failure_leaves_other_sections_intact():
    class FailingModel(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            if not forced_tool and json.loads(messages[-1]['content'])['section']=='for_you':
                raise ProviderFailure('openrouter','fixture_limited')
            return await super().complete(messages,tools,forced_tool=forced_tool)

    async def exercise():
        sources=TestSources()
        async def proceed(section):
            sources.entered.add(section)
        sources.concurrent=proceed
        run=SpecializedResearchSession(PRODUCT,FailingModel(),sources,Limits(duration=6,model_requests=12))
        report=await run.run()
        assert report['sections']['for_you']['stop_reason']=='openrouter: fixture_limited'
        assert report['sections']['conversations']['verified_originals']==1
        assert report['sections']['competitors']['verified_originals']==1

    asyncio.run(exercise())


def test_worker_retries_one_transient_strategy_failure_within_the_request_budget():
    class TransientModel(WorkerModel):
        failed_once = False

        async def complete(self,messages,tools,*,forced_tool=None):
            if not forced_tool and json.loads(messages[-1]['content'])['section']=='conversations' and not self.failed_once:
                self.failed_once = True
                raise ProviderFailure('openrouter','http_502')
            return await super().complete(messages,tools,forced_tool=forced_tool)

    async def exercise():
        sources=TestSources()
        async def proceed(section):
            sources.entered.add(section)
        sources.concurrent=proceed
        session=SpecializedResearchSession(PRODUCT,TransientModel(),sources,Limits(duration=6,model_requests=12))
        report=await session.run()
        assert report['sections']['conversations']['verified_originals']==1
        assert report['model_requests']<=12
        assert [t['error'] for t in report['strategy_telemetry'] if 'error' in t]==['openrouter: http_502']

    asyncio.run(exercise())


def test_alternative_profile_requires_a_matching_publisher_domain(monkeypatch):
    monkeypatch.setenv('OUTLOUD_MEDIA_START_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_MEDIA_SEARCH_ALLOWED','1')

    class Native:
        paused = {}

        def remaining_usd(self):
            return .2

        async def run_dataset(self,actor,purpose,cap,payload,limit,platform,*,lane):
            assert lane=='competitors'
            assert payload['searchType']=='profile'
            return [{'username':'wrong','displayName':'Fixture inventory tool','website':'https://other.example/'},
                    {'username':'verifiedbrand','displayName':'Fixture inventory tool','website':WEBSITE}],2,{'status':'SUCCEEDED'}

    sources=UnifiedSources(None,Native())
    accounts,raw,_=asyncio.run(sources.find_publisher('Instagram',{'website':WEBSITE},'Fixture inventory tool'))
    assert raw==2
    assert accounts==[{'handle':'verifiedbrand','url':'https://www.instagram.com/verifiedbrand/',
                       'verification_basis':'profile_links_to_official_product_domain'}]


def test_financial_floor_holds_the_followup_even_after_the_first_actor_settles():
    async def exercise():
        launches = 0

        def handle(request):
            nonlocal launches
            if request.url.path.endswith('/limits'):
                return httpx.Response(200,json={'data':{'limits':{'maxMonthlyUsageUsd':5},'current':{'monthlyUsageUsd':0}}})
            if request.method=='POST':
                launches += 1
                return httpx.Response(201,json={'data':{'id':f'run{launches}','defaultDatasetId':f'ds{launches}',
                                                       'status':'SUCCEEDED','usageTotalUsd':.01}})
            if '/acts/' in request.url.path:
                return httpx.Response(200,json={'data':{'pricingInfos':[
                    {'startedAt':'2026-01-01T00:00:00Z','pricingModel':'PAY_PER_EVENT'}]}})
            return httpx.Response(200,json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            native = ApifyPrepaidSearch(client,'offline',Decimal('.36'),unfiltered=True)
            native.lane_floors = {'competitors':200_000}
            await native.run_dataset('fixture','search',.06,{},1,'Reddit')
            await native.run_dataset('fixture','profile',.10,{},1,'Instagram',lane='competitors')
            with pytest.raises(ProviderFailure,match='experiment_reservation_limit'):
                await native.run_dataset('fixture','search',.06,{},1,'Reddit')
            native.lane_floors.pop('competitors')
            await native.run_dataset('fixture','search',.06,{},1,'Reddit')
            assert native.totals()==(30_000,0,220_000)
            assert launches==3

    asyncio.run(exercise())


def test_authenticated_exa_uses_a_private_header_and_its_explicit_credit_cap(monkeypatch):
    def reject_keyless():
        raise AssertionError('The keyless allowance must not be touched by authenticated requests.')
    monkeypatch.setattr('agentic_providers.reserve_exa_search',reject_keyless)
    calls = []

    def handle(request):
        calls.append(request)
        assert str(request.url)=='https://api.exa.ai/search'
        assert request.headers['x-api-key']=='synthetic-fixture-value'
        data = json.loads(request.content)
        assert data['includeDomains']==['reddit.com']
        assert data['query']=='site:reddit.com/r/events attendees cancelled on the morning of an event'
        assert data['contents']=={'highlights':True}
        assert data['type']=='auto' and 'startPublishedDate' in data
        return httpx.Response(200,json={'results':[],'costDollars':{'total':.007}})

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            sources = UnifiedSources(client,exa_limit=2,exa_api_key='synthetic-fixture-value',
                                     exa_credit_cap=Decimal('.007'))
            outcome = await sources.search_web('attendees cancelled on the morning of an event','reddit',limit=8,
                                               community='events')
            assert outcome['raw']==0
            assert sources.exa_usage()['reported_cost_usd']==.007
            assert not sources.capabilities()['exa']['keyword_search']
            with pytest.raises(ProviderFailure,match='authenticated_credit_cap'):
                await sources.search_web('how do you confirm headcount for a dinner','reddit',community='events')
            assert len(calls)==1

    asyncio.run(exercise())


def test_empty_social_exa_falls_back_without_disabling_competitor_discovery():
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _: httpx.Response(200,json={'results':[]}))) as client:
            sources = UnifiedSources(client,exa_limit=10,exa_api_key='synthetic-fixture-value',
                                     exa_credit_cap=Decimal('.070'))
            session = SpecializedResearchSession(PRODUCT,WorkerModel(),sources,Limits(duration=6,model_requests=12))
            for query in ('the organizer cancelled my birthday venue without notice',
                          'unable to track last minute dinner attendance'):
                result = await session.execute('search_web',json.dumps({'query':query,'scope':'reddit'}))
                assert result['raw'] == 0
            offered = {lane:{item['function']['name'] for item in session.worker_tools(lane)}
                       for lane in ('conversations','competitors','for_you')}
            assert 'search_web' not in offered['conversations']
            assert 'search_reddit' in offered['conversations']
            assert 'search_products' in offered['competitors']
            assert 'search_media_index' in offered['for_you']
            assert sources.exa_searches == 2

    asyncio.run(exercise())


def test_exa_media_falls_back_when_only_non_post_urls_are_returned():
    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda _: httpx.Response(
                200,json={'results':[{'url':'https://www.instagram.com/creator/', 'title':'Profile'}]}))) as client:
            sources = UnifiedSources(client,exa_limit=10,exa_api_key='synthetic-fixture-value',
                                     exa_credit_cap=Decimal('.070'))
            session = SpecializedResearchSession(PRODUCT,WorkerModel(),sources,Limits(duration=6,model_requests=12))
            for query,purpose in (
                    ('birthday party recap ideas','Find formats for recapping events after they happen'),
                    ('event day reminder videos','Find reminder formats for attendees before arrival')):
                result = await session.execute('search_media_index',json.dumps({'query':query,'purpose':purpose}))
                assert result['raw'] == result['exclusions']['malformed'] == 1
            assert session.exa_unavailable('for_you')
            assert not session.exa_unavailable('competitors')

    asyncio.run(exercise())


def test_media_attention_keeps_measurement_basis_and_missing_counts():
    assert media_attention({'metrics':{'plays':500,'likes':20,'comments':0,'shares':None}})=={
        'counts':{'plays':500,'likes':20,'comments':0},
        'exposure_basis':'plays','per_1000_exposures':{'likes':40.0,'comments':0.0}}
    assert media_attention({'metrics':{'views':0,'likes':2,'shares':True}})['per_1000_exposures']=={}


def test_competitor_batch_requires_distinct_domains_and_checks_each_independently():
    async def exercise():
        sources = TestSources()
        session = SpecializedResearchSession(PRODUCT,WorkerModel(),sources,Limits(duration=6,model_requests=12))
        urls = ['https://first.example/','https://second.example/']
        for url in urls:
            session.product_leads[url] = {'title':'Comparison product','url':url}
        args = {'candidates':[{'url':url,'relation':'direct','purpose':PURPOSE} for url in urls]}
        result = await session.execute('investigate_competitors',json.dumps(args))
        assert result['returned']==2 and len(session.products)==2
        trace_length = len(session.trace)
        result = await session.execute('investigate_competitors',json.dumps(args))
        assert result['error']=='retry_after_different_research_step'
        assert len(session.trace)==trace_length+1
        duplicate = {'candidates':[args['candidates'][0],{**args['candidates'][1],
                                                         'url':'https://first.example/compare'}]}
        result = await session.execute('investigate_competitors',json.dumps(duplicate))
        assert result['error']=='use_distinct_product_domains'

    asyncio.run(exercise())


def test_competitor_official_homepage_can_be_read_from_an_observed_host():
    async def exercise():
        session=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources(),Limits(duration=6,model_requests=12))
        session.product_leads['https://www.first.example/blog/roundup']={}
        assert session.observed_product_site('https://first.example/')
        assert not session.observed_product_site('https://first.example/other-page')
        assert not session.observed_product_site('https://first.example.other.example/')

    asyncio.run(exercise())
