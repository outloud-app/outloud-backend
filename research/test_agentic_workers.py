import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal

import httpx
import pytest
from agentic_providers import ApifyPrepaidSearch, ModelReply, ProviderFailure, memo23_post_row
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
                       'role':'affiliate','evidence_url':WEBSITE,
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


@pytest.mark.parametrize('automatic',[False,True])
def test_resolve_competitor_uses_the_cited_name_and_collects_from_the_verified_brand(automatic):
    article = 'https://directory.example/alternatives/stockroom'
    vendor = 'https://inventorykit.example/'
    guessed = 'https://unsubstantiated.example/'

    class ResolutionSources(TestSources):
        async def product_site(self,url):
            assert url!=guessed
            if url==article:
                return {'website':url,'title':'Inventory tools compared','description':'InventoryKit is one option.',
                        'site_role':'discovery_source','profiles':{'Instagram':[{'handle':'directory'}]}}
            return {'website':url,'title':'InventoryKit – Stock counts','description':'Software to track shared stock counts.',
                    'site_role':'product_site','product_name':'InventoryKit',
                    'profiles':{'Instagram':[{'handle':'verifiedbrand','url':'https://instagram.com/verifiedbrand/'}]}}

        async def search_index(self,query,limit,*,products=False):
            assert query=='"InventoryKit" official product website' and products
            return [{'url':vendor+'pricing','title':'InventoryKit pricing'}]

    async def exercise():
        sources=ResolutionSources()
        session=SpecializedResearchSession(PRODUCT,WorkerModel(),sources,Limits(duration=6,model_requests=12))
        session.product_leads[article]={'title':'Inventory tools compared','excerpt':'InventoryKit is one option.'}
        attempted = await session.execute('verify_competitor',json.dumps({
            'url':article,'relation':'direct','purpose':PURPOSE}))
        assert attempted['error']=='discovery_source_resolve_the_named_product'
        assert not session.products and not sources.paid
        path = {'url':guessed} if automatic else {'evidence_url':article}
        tool_name = 'verify_competitor' if automatic else 'resolve_competitor'
        resolved = await session.execute(tool_name,json.dumps({
            **path,'product_name':'InventoryKit','relation':'direct','purpose':PURPOSE}))
        product = session.products[resolved['source_ids'][0]]
        assert product['website']==vendor
        assert product['identity_evidence']['name_source']==article
        assert product['identity_evidence']['search_result']==vendor+'pricing'
        assert sources.paid=={('publisher','competitors'):1}
        invalid = await session.execute('resolve_competitor',json.dumps({
            'evidence_url':article,'product_name':'Unmentioned brand','relation':'direct','purpose':PURPOSE}))
        assert invalid['error']=='product_name_missing_from_cited_evidence'

    asyncio.run(exercise())


def test_hosted_exa_retains_the_historical_advanced_contract(monkeypatch):
    reserved=[]
    monkeypatch.setattr('agentic_providers.reserve_exa_search',lambda: reserved.append(True))

    def request(request):
        assert str(request.url)=='https://mcp.exa.ai/mcp?tools=web_search_advanced_exa'
        assert request.headers.get('x-api-key') is None and request.headers.get('authorization') is None
        assert request.headers['accept']=='application/json, text/event-stream'
        sent=json.loads(request.content)
        assert sent['method']=='tools/call' and sent['params']['name']=='web_search_advanced_exa'
        args=sent['params']['arguments']
        assert args['query']=='site:reddit.com/r/events looking for RSVP help'
        assert args['includeDomains']==['reddit.com']
        assert args['enableHighlights'] is True and args['startPublishedDate'].endswith('Z')
        assert 'type' not in args and 'contents' not in args and 'category' not in args
        envelope={'results':[{'url':'https://www.reddit.com/r/events/comments/first/how_do_i_track_rsvps/',
                              'title':'How do I track RSVPs?', 'highlights':['I tried a spreadsheet.']},
                             {'url':'https://www.reddit.com/r/events/','title':'Community directory'}]}
        rpc={'jsonrpc':'2.0','id':1,'result':{'content':[{'type':'text','text':json.dumps(envelope)}]}}
        return httpx.Response(200,text='event: message\ndata: '+json.dumps(rpc)+'\n\n')

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(request)) as client:
            result = await UnifiedSources(client).search_web('looking for RSVP help','reddit',community='events')
            assert result['raw']==2 and result['exclusions']['malformed']==1
            assert result['leads'][0]['excerpt']=='I tried a spreadsheet.'
            assert reserved==[True]
    asyncio.run(exercise())


def test_independent_apify_runs_overlap_without_exceeding_the_combined_cap(monkeypatch,tmp_path):
    monkeypatch.setenv('OUTLOUD_BUDGET_DB',str(tmp_path/'budget.sqlite3'))

    async def exercise():
        both_started = asyncio.Event()
        started = []

        async def handle(request):
            path=request.url.path
            if path.endswith('/users/me/limits'):
                return httpx.Response(200,json={'data':{'limits':{'maxMonthlyUsageUsd':5},
                                                        'current':{'monthlyUsageUsd':0}}})
            if request.method=='POST':
                index=len(started)+1
                name=f'run{index}'
                started.append(name)
                if index==2:
                    both_started.set()
                return httpx.Response(201,json={'data':{'id':name,'status':'RUNNING','defaultDatasetId':f'data{index}'}})
            if '/actor-runs/' in path:
                await asyncio.wait_for(both_started.wait(),1)
                return httpx.Response(200,json={'data':{'id':path.rsplit('/',1)[-1],'status':'SUCCEEDED',
                                                        'usageTotalUsd':.002}})
            return httpx.Response(200,json=[])

        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            native=ApifyPrepaidSearch(client,'synthetic-fixture-value',Decimal('.15'),unfiltered=True)
            native.slots=asyncio.Semaphore(2)
            native.verified_actor_caps.add('verified-actor')
            launches=await asyncio.gather(*(
                native.run_dataset('verified-actor','fixture',.05,{},4,'Reddit',lane=lane)
                for lane in ('conversations','for_you','competitors')),return_exceptions=True)
            assert len(started)==2
            assert isinstance(launches[2],ProviderFailure)
            assert launches[2].status=='experiment_reservation_limit'
            assert native.totals()==(4000,0,100000)

    asyncio.run(exercise())


def test_memo23_keeps_observed_engagement_and_rejects_inconsistent_identity():
    row={'tweetId':'1234567890','url':'https://x.com/Example/status/1234567890',
         'authorHandle':'example','text':'Firsthand workflow question',
         'createdAt':datetime.now(timezone.utc).isoformat(),
         'views':63,'likes':0,'replies':2,'retweets':1,'quotes':0,'bookmarks':3}
    assert memo23_post_row({**row,'tweetId':'9'}) is None
    assert memo23_post_row({**row,'authorHandle':'different_person'}) is None
    native=ApifyPrepaidSearch(None,'synthetic-fixture-value',Decimal('.12'),unfiltered=True)
    original=native.search_rows([memo23_post_row(row)],1,'X',10)[0]
    assert original['author']=='example'
    assert original['evidence']['engagement_verified']
    assert {key:original['metrics'][key] for key in ('views','likes','comments','shares','quotes','bookmarks')}=={
        'views':63,'likes':0,'comments':2,'shares':1,'quotes':0,'bookmarks':3}


def test_sentence_length_x_brief_is_rejected_before_actor_start():
    from agentic_research import XSearch
    run = SpecializedResearchSession(PRODUCT, WorkerModel(), TestSources(), Limits(duration=6, model_requests=12))
    query = XSearch(query='freelancer struggling to build consistent work habits without to do list')
    result = asyncio.run(run.dispatch_section('search_x', query))
    assert result == {'error':'shorten_x_query_to_one_distinctive_phrase','unique_added':0}


def test_targeted_queries_keep_scopes_and_remove_excess_terms():
    from agentic_workers import CompetitorPostSearch
    from agentic_research import XSearch
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources())
    run.competitor_targets['a']={'name':'Countly'}
    args=CompetitorPostSearch(platform='Reddit',mode='native',purpose=PURPOSE,
                              query='Countly app iPhone iPad Mac launch')
    assert run.compact_native_query('search_competitor_posts',args)=='Countly'
    args=XSearch(query='small stores struggling with stock count after closing')
    assert run.compact_native_query('search_x',args)=='stock count'
    scoped=XSearch(query='from:shopkeeper small stores struggling with stock count after closing')
    assert run.compact_native_query('search_x',scoped)==scoped.query


def test_late_publisher_verification_reuses_only_matching_originals():
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources())
    for key,owner in [('post1','maker'),('post2','other')]:
        row=post(key,author=owner,text='I launched InventoryKit today for stores tracking their stock after closing.')
        run.competitor_post_leads[key]={'original':row}
    run.competitor_post_leads['snippet']={'original':None}
    run.reuse_competitor_originals()
    assert not run.rows_for('competitors')
    run.products['vendor']={'id':'vendor','title':'InventoryKit','website':WEBSITE,
        'profiles':{'Reddit':[{'handle':'maker','url':'https://www.reddit.com/user/maker',
                               'role':'founder','evidence':[WEBSITE]}]}}
    run.reuse_competitor_originals()
    run.reuse_competitor_originals()
    rows=run.rows_for('competitors')
    assert len(rows)==1 and len(run.rank_queues['competitors'])==1
    assert run.coverage('competitors')['qualified']==0
    run.ranking['competitors'][rows[0]['id']]={'score':.9}
    assert run.coverage('competitors')['qualified']==1
    assert not run.sources.paid


def test_early_submission_is_bounded_and_requests_another_direction():
    from agentic_workers import FiveMinuteLimits
    class Early(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            seen.append(json.loads(messages[-1]['content']))
            return call('submit_results')
    seen=[]
    run=SpecializedResearchSession(PRODUCT,Early(),TestSources(),FiveMinuteLimits())
    assert asyncio.run(run.work('conversations'))=='no_strategy_progress'
    assert len(seen)==3
    assert seen[1]['coverage']['shortfall']==15 and 'next_step' in seen[1]


def test_x_query_uses_a_shared_phrase_without_adding_private_details():
    from agentic_research import XSearch
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources())
    query=XSearch(query='how do teams track stock counts every morning with no software')
    assert run.compact_native_query('search_x',query)=='stock counts'


def test_recover_only_missing_ranking_ids_without_refetching():
    from agentic_workers import FiveMinuteLimits
    class Partial(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            ids=[p['id'] for p in json.loads(messages[-1]['content'])['publications']]
            batches.append(ids)
            return call('rank_publications',rankings=[{'id':ids[0],'score':.8,
                        'reason':'Directly relevant evidence','routes':[]}])
    batches=[]
    run=SpecializedResearchSession(PRODUCT,Partial(),TestSources(),FiveMinuteLimits())
    run.collect([post('abc12'),post('abc13')])
    run.inference.active.clear()
    asyncio.run(run.rank_worker())
    # IDs are request-local. Both underlying rows must be ranked exactly once.
    assert [len(batch) for batch in batches]==[2,1]
    assert set(run.ranking['conversations'])=={r['id'] for r in run.rows_for('conversations')}
    assert run.coverage('conversations')['qualified']==2
    assert not run.sources.paid


def test_zero_x_results_force_source_rotation_before_another_x_request():
    class Empty(TestSources):
        async def search_x(self,query,limit):
            calls.append(query)
            return []
        async def search_reddit(self,query,scope,limit):
            return [post()]
    calls=[]
    source=Empty()
    source.native=ApifyPrepaidSearch(None,"fixture",Decimal("1"))
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),source)
    async def search():
        for name,query in [('search_x','handoff problem'),('search_x','shift notes'),
                           ('search_reddit','stock records'),('search_x','missing count')]:
            await run.execute(name,json.dumps(dict(query=query,purpose='Find evidence for '+query)))
    asyncio.run(search())
    assert calls==['handoff problem','missing count']


def test_keyword_overlap_breaks_ties_between_brief_phrases():
    from agentic_research import XSearch
    project={**PRODUCT,'description':'Plan daily routines and track habits.',
             'keywords':['daily routines','habit tracking']}
    run=SpecializedResearchSession(project,WorkerModel(),TestSources())
    query=XSearch(query='Mac app plan daily routine track habits no to do list distraction free')
    assert run.compact_native_query('search_x',query)=='track habits'


def test_underfilled_lane_checks_actual_scores_before_requesting_more():
    from agentic_workers import FiveMinuteLimits
    async def exercise():
        run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources(),FiveMinuteLimits())
        run.collect([post('post'+str(i)) for i in range(15)])
        assert run.coverage('conversations')['unranked_originals']==15
        async def rank():
            await asyncio.sleep(0)
            for i,row in enumerate(run.rows_for('conversations')):
                run.ranking['conversations'][row['id']]={'score':.4 if i==0 else .8}
            run.scores_updated['conversations'].set()
        await asyncio.wait_for(asyncio.gather(run.await_scores('conversations'),rank()),1)
        assert run.coverage('conversations')['shortfall']==1
        assert run.needs_more_evidence('conversations')
        run.ranking['conversations'][run.rows_for('conversations')[0]['id']]={'score':.8}
        assert not run.needs_more_evidence('conversations')
    asyncio.run(exercise())


def test_supplemental_search_reaches_delivery_threshold_after_deduplication():
    from agentic_workers import FiveMinuteLimits
    from desktop_research import snapshot
    from wallet import accepted

    queries=[]
    class TwoPages(TestSources):
        async def search_reddit(self,query,community,limit=6):
            offset=len(queries)*7
            queries.append(query)
            return [post('item'+str(i)) for i in range(offset,offset+8)]

    class Supplement(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            if forced_tool:
                return await super().complete(messages,tools,forced_tool=forced_tool)
            state=json.loads(messages[-1]['content'])
            if not queries or (len(queries)==1 and state.get('next_step')):
                return call('search_reddit',query=['stock sheets','shift handoff'][len(queries)],
                            purpose=PURPOSE,limit=10)
            return call('submit_results')

    async def exercise():
        run=SpecializedResearchSession(PRODUCT,Supplement(),TwoPages(),FiveMinuteLimits())
        run.active_sections=('conversations',)
        run.inference.active={'conversations'}
        report=await asyncio.wait_for(run.run(),4)
        assert queries==['stock sheets','shift handoff']
        assert run.coverage('conversations')['qualified']==15
        assert accepted(snapshot(run,final=report))=={'conversations'}
    asyncio.run(exercise())


def test_same_author_crosspost_cannot_fill_two_slots():
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources())
    body='I lose count when people swap shifts and move inventory. '*5
    result=run.collect([post('abc10',text=body),post('abc11',text=body+'Any advice?'),
                        post('abc12',text=body,author='other')])
    assert len(run.rows_for('conversations'))==result['unique_added']==2
    assert len(run.rank_queues['conversations'])==2
    assert result['exclusions']['crossposts']==1


def test_generic_keyword_does_not_replace_an_entire_competitor_search():
    from agentic_workers import CompetitorPostSearch
    run=SpecializedResearchSession({**PRODUCT,'keywords':['focus']},WorkerModel(),TestSources())
    run.competitor_targets['a']={'name':'Focus — Block Distracting Websites'}
    args=CompetitorPostSearch(platform='Reddit',mode='native',purpose=PURPOSE,
                              query='Mac habit tracker launch routine focus app')
    assert run.compact_native_query('search_competitor_posts',args)==args.query


@pytest.mark.parametrize('failure',[True,False])
def test_media_switches_actor_with_model_provided_topic(failure):
    from agentic_workers import FiveMinuteLimits
    events=[]
    class Media(TestSources):
        async def collect_media(self,platform,action,target,limit,lane):
            events.append((action,target))
            if action=='keyword':
                if failure:
                    raise ProviderFailure('apify','mcp_preflight')
                return [],0,{}
            return await super().collect_media(platform,action,target,limit,lane)
    class Strategy(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            if events:
                return call('submit_results')
            return call('search_media',purpose=PURPOSE,query='warehouse handoff',
                        mode='keyword',platform='Instagram',alternate='#stocktaking')
    run=SpecializedResearchSession(PRODUCT,Strategy(),Media(),FiveMinuteLimits())
    asyncio.run(run.work('for_you'))
    assert events==[('keyword','warehouse handoff'),('search','#stocktaking')]
    assert len(run.rows_for('for_you'))==1


def test_model_can_collect_and_rank_one_hundred_originals_in_multiple_batches():
    from agentic_workers import FiveMinuteLimits
    from desktop_research import snapshot
    from wallet import accepted
    searches=['shift handover','missing inventory','supplier mismatch','stockroom notes','lost receipts']
    class Pages(TestSources):
        async def search_reddit(self,query,community,limit):
            number=searches.index(query)
            return [post(f'page{number}item{i}',author=f'worker{number}_{i}') for i in range(limit)]
    class Strategy(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            if forced_tool:
                return await super().complete(messages,tools,forced_tool=forced_tool)
            if not remaining:
                return call('submit_results')
            return call('search_reddit',query=remaining.pop(0),limit=20,purpose=PURPOSE)
    async def exercise():
        run=SpecializedResearchSession(PRODUCT,Strategy(),Pages(),FiveMinuteLimits())
        run.active_sections=('conversations',)
        run.inference.active={'conversations'}
        report=await asyncio.wait_for(run.run(),4)
        delivery=snapshot(run,final=report)
        assert len(delivery['sections']['conversations']['publication_ids'])==100
        assert run.coverage('conversations')['qualified']==100
        assert accepted(delivery)=={'conversations'}
    remaining=searches.copy()
    asyncio.run(exercise())


def test_changed_title_crosspost_requires_long_matching_body():
    run=SpecializedResearchSession(PRODUCT,WorkerModel(),TestSources())
    body='I lose count when people swap shifts and move inventory. '*9
    posts=[post('abc10',text=body),post('abc11',text=body+' Any advice?'),
           post('abc12',text=body[:240]+' This is a different question.')]
    posts[1]['title']='Same problem, posted in another community'
    posts[2]['title']='Another problem'
    run.collect(posts)
    assert len(run.rows_for('conversations'))==2
    assert len(run.crossposts)==1


@pytest.mark.parametrize('score,error,expected',[
    (.8,'duplicate_operation','submitted'),(.4,'duplicate_operation','no_strategy_progress'),
    (.8,'apify: mcp_dataset_unavailable','no_strategy_progress')])
def test_repeated_search_can_end_fully_ranked_section_only(score,error,expected):
    from agentic_workers import FiveMinuteLimits
    class Repeating(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            available={t['function']['name'] for t in tools}
            name='search_reddit' if 'search_reddit' in available else 'search_web'
            assert name in available
            return call(name,query='stock counts',purpose=PURPOSE)
    run=SpecializedResearchSession(PRODUCT,Repeating(),TestSources(),FiveMinuteLimits())
    run.collect([post('item'+str(i)) for i in range(15)])
    for item in run.rows_for('conversations'):
        run.ranking['conversations'][item['id']]={'score':score}
    async def repeat(*args):
        return {'error':error}
    run.execute=repeat
    assert asyncio.run(run.work('conversations'))==expected


def test_malformed_ranking_recovers_in_smaller_batches_without_refetching():
    from agentic_workers import DesktopLimits
    batches=[]
    class Model(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            batch=json.loads(messages[-1]['content'])['publications']
            batches.append(len(batch))
            if len(batch)>8:
                return {'content':'unusable'}
            return {'content':json.dumps({'rankings':[
                {'id':r['id'],'score':.85,'reason':'Relevant original'} for r in reversed(batch)]})}
    run=SpecializedResearchSession(PRODUCT,Model(),TestSources(),DesktopLimits())
    run.collect([post('rank'+str(i)) for i in range(16)])
    run.inference.active.clear()
    asyncio.run(run.rank_worker())
    assert batches==[16,8,8]
    assert run.rank_batches[0]['error']=='no_valid_ranking_ids'
    assert run.coverage('conversations')['qualified']==16
    assert not run.sources.paid


def test_for_you_switches_after_twenty_low_ranked_videos_until_fifteen_qualify():
    from agentic_workers import DesktopLimits
    events=[]
    class Media(TestSources):
        async def collect_media(self,platform,action,target,limit,lane):
            events.append((action,target))
            offset=0 if action=='keyword' else 20
            caption='unrelated' if not offset else 'inventory handoff'
            data=[media(i+offset,owner=f'worker{i+offset}',caption=caption) for i in range(1,limit+1)]
            return sources_from_media_rows(data,platform,unfiltered=True),len(data),{'status':'SUCCEEDED'}
    class Strategy(WorkerModel):
        async def complete(self,messages,tools,*,forced_tool=None):
            state=json.loads(messages[-1]['content'])
            if forced_tool:
                return call('rank_publications',rankings=[
                    {'id':r['id'],'score':.9 if r['text']=='inventory handoff' else .1,
                     'reason':'Workflow comparison'} for r in state['publications']])
            if events:
                return call('submit_results')
            return call('search_media',purpose=PURPOSE,query='warehouse handoff',
                        mode='keyword',platform='Instagram',alternate='#stocktaking')
    async def exercise():
        run=SpecializedResearchSession(PRODUCT,Strategy(),Media(),DesktopLimits())
        run.active_sections=('for_you',)
        run.inference.active={'for_you'}
        await asyncio.wait_for(run.run(),25)
        assert events==[('keyword','warehouse handoff'),('search','#stocktaking')]
        assert run.coverage('for_you')['qualified']==20
        assert len(run.rows_for('for_you'))==40
    asyncio.run(exercise())
