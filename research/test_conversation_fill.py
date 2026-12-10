import pytest
from datetime import datetime, timezone
import native_conversations as native
import research_providers as providers
import research_quality as quality
from conversation_fill import fill, plan_searches, scoped_queries


def test_paused_collection_does_not_spend_or_change_existing_results(monkeypatch):
    monkeypatch.setenv('OUTLOUD_CONVERSATION_START_ALLOWED','0')
    monkeypatch.setattr(native,'discover',lambda *a:pytest.fail('No acquisition allowed'))
    selected=[{'id':'existing'}];report={'accepted':1}
    assert fill(object(),selected,report)==(selected,report,[],[])


def test_single_network_can_satisfy_stretch_target_without_more_searches(monkeypatch):
    monkeypatch.setenv('OUTLOUD_CONVERSATION_START_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_GLOBAL_REDDIT_SEARCH','1')
    monkeypatch.setenv('OUTLOUD_NATIVE_CONVERSATION_QUERY_LIMIT','1')
    existing=[{'id':str(i),'platform':'X','intent':'conversations','section':'conversations',
               'published_at':datetime.now(timezone.utc).isoformat()} for i in range(30)]
    calls=[]
    monkeypatch.setattr(native,'queries_for',lambda p,n:['first','second','third'])
    monkeypatch.setattr(native,'discover',lambda q,l,w,n:calls.append((n,q)) or [])
    result,_,collection,_=fill(object(),existing,{'rejected':[]})
    assert result==existing and calls==[] and collection==[]


def test_failed_expansion_keeps_checked_cards_and_does_not_repeat_request(monkeypatch):
    monkeypatch.setenv('OUTLOUD_CONVERSATION_START_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_GLOBAL_REDDIT_SEARCH','1')
    monkeypatch.setenv('OUTLOUD_NATIVE_CONVERSATION_QUERY_LIMIT','1')
    calls=[]
    monkeypatch.setattr(native,'queries_for',lambda p,n:['first','second','third'])
    def fail(q,*args):
        calls.append(q)
        raise providers.BudgetExceeded('private diagnostic')
    monkeypatch.setattr(native,'discover',fail)
    selected=[{'id':'old','platform':'TikTok','intent':'discover'}]
    result,_,collection,issues=fill(object(),selected,{'rejected':[]})
    assert result==selected and calls==['second','second']
    assert len(collection)==2 and all(c['status']=='unavailable' for c in collection)
    assert 'private' not in str(issues)


def test_sparse_x_feed_does_not_start_an_unselected_collector(monkeypatch):
    monkeypatch.setenv('OUTLOUD_CONVERSATION_START_ALLOWED', '1')
    monkeypatch.setenv('OUTLOUD_X_COLLECTOR', 'raven')
    monkeypatch.setattr(native, 'queries_for', lambda project, platform: ['chart alerts', 'market scanner', 'trade watchlist'])
    calls = []

    def discover(query, limit, wait, platform, **kwargs):
        calls.append((platform, query, limit, kwargs.get('x_adapter')))
        return []

    monkeypatch.setattr(native, 'discover', discover)
    _, _, diagnostics, _ = fill(object(), [], {'rejected': []}, brief={'subreddits': []})

    assert calls and all(adapter is None for _, _, _, adapter in calls)
    assert all('collector' not in row for row in diagnostics)


@pytest.mark.parametrize('compiled', [False,True])
def test_scoped_reddit_actor_accepts_plain_and_compiled_activity(compiled,monkeypatch):
    monkeypatch.setenv('OUTLOUD_REDDIT_COLLECTOR','harshmaur')
    groups=[['kiln bookings','reserve kiln'],['firing queue','kiln reservations'],['pottery studio','shared kiln']]
    plan=native.compile_plan(groups,'Reddit') if compiled else [g[0] for g in groups]
    queries=scoped_queries(plan,{'subreddits':['Pottery','Ceramics']},'Reddit')
    payloads=[native.search_input(query,platform='Reddit') for query in queries]
    assert {payload['withinCommunity'] for payload in payloads}=={'pottery','ceramics'}
    assert payloads[0]['searchTerms']==['kiln bookings']
    assert payloads[1]['searchTerms']==['firing queue']
    assert all(' OR ' not in payload['searchTerms'][0] and ' AND ' not in payload['searchTerms'][0] for payload in payloads)


@pytest.mark.parametrize('planner_fails',[False,True])
def test_reddit_recovers_from_empty_or_failed_planning_without_suggestions(monkeypatch,planner_fails):
    from app import Project
    project=Project(name='Studio Calendar',description='Pottery studio members manage shared kiln bookings online.',
                    platform='Web',category='art-design',status='launched',keywords=['kiln bookings'])
    monkeypatch.delenv('OUTLOUD_GLOBAL_REDDIT_SEARCH',raising=False)
    def planner(*args):
        if planner_fails:
            raise ValueError('private planner response')
        return []
    monkeypatch.setattr(native,'queries_for',planner)
    _,scoped,diagnostics=plan_searches(project,{'subreddits':[None,'r/not-a-name']},'Reddit')
    assert scoped==[] and diagnostics[-1]['status']=='empty_plan'
    observed=[{'platform':'Reddit','title':'How to manage kiln bookings','summary':'I need to reserve time.',
               'url':'https://www.reddit.com/r/Ceramics/comments/abc/title/'}]
    suggestions={'subreddits':['UnconfirmedOne','UnconfirmedTwo','UnconfirmedThree']}
    _,scoped,diagnostics=plan_searches(project,suggestions,'Reddit',observed=observed)
    assert scoped[:1]==['subreddit:ceramics self:true kiln bookings']
    assert [row['status'] for row in diagnostics]==(['planning_unavailable'] if planner_fails else [])
    assert 'private' not in str(diagnostics)


def test_paid_collector_failure_preserves_automatic_reddit_feed_expansion(monkeypatch):
    from app import Project
    from live_discovery import research_live
    from native_access import NativeCapacityUnavailable
    from test_research_capacity import candidate
    import community_feeds
    import native_access
    import research_retrieval

    project=Project(name='Proof Packet',description='Track signed compliance forms from subcontractors.',
                    status='launched',platform='Web',category='business')
    communities=['first','second','third','fourth','fifth']
    lead=candidate('conversations')
    lead['url']='https://www.reddit.com/r/fourth/comments/abc/packet/'
    lead['evidence']={'type':'original_platform_post'}
    lead['title']=lead['summary']='How do you keep track of signed subcontractor forms without another spreadsheet?'
    verdict={**lead.pop('evaluation'),'evidence_quote':lead['summary'],'request_quote':lead['summary']}
    searched=[]

    def feed(name):
        searched.append(name)
        return [lead] if name=='fourth' else []

    def unavailable():
        raise NativeCapacityUnavailable('Account allowance')

    monkeypatch.setenv('OUTLOUD_RETRIEVAL_MODE','native')
    monkeypatch.setenv('OUTLOUD_CONVERSATION_START_ALLOWED','1')
    monkeypatch.setenv('APIFY_TOKEN','fixture')
    monkeypatch.setattr(native_access,'require',unavailable)
    monkeypatch.setattr(providers,'configuration',lambda: {'enabled':True,'media':True,'evaluation':True})
    monkeypatch.setattr(providers,'search_brief',lambda project: {'subreddits':communities})
    monkeypatch.setattr(providers,'evaluate',lambda project,sources,**kw:{row['id']:verdict for row in sources})
    monkeypatch.setattr(research_retrieval,'shortlist',lambda project,sources:(sources,{}))
    monkeypatch.setattr(community_feeds,'fetch_recent',feed)
    result=research_live(project)
    assert searched==communities
    assert [row['id'] for row in result['conversations']]==[lead['id']]
    report=result['quality_report']
    assert report['acquisition_blocker']=='apify_monthly_capacity'
    assert report['retrieval']['x_canary']['status']=='not_run'
    assert report['retrieval']['searched_communities']==communities


def test_scoped_plans_diversify_product_group_and_keep_neutral_activity_terms(monkeypatch):
    monkeypatch.setattr(native,'queries_for',lambda *args:['goods inventory'])
    brief={'subreddits':['foodpantry','warehouse','retail'],
           'conversation_strategies':[{'strategy':'activity','query':'stock rotation'},
                                      {'strategy':'workaround','query':'expiry date spreadsheet'},
                                      {'strategy':'alternative_request','query':'inventory labels replacement'}]}
    _,scoped,_=plan_searches(object(),brief,'Reddit')
    assert scoped[:3]==['subreddit:foodpantry self:true stock rotation',
                       'subreddit:warehouse self:true expiry date spreadsheet',
                       'subreddit:retail self:true inventory labels replacement']
