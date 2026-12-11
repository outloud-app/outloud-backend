import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal

import httpx
import pytest
from agentic_providers import ApifyPrepaidSearch, ModelReply, ProviderFailure
from agentic_ranking import rank_arguments, rank_saved, ranked_ids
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
