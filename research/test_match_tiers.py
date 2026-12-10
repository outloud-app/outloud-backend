from datetime import datetime, timezone

import pytest

from app import Project
from research_quality import select_results
from test_research_capacity import candidate


PROJECT = Project(name='Task Organizer', description='Keep track of important tasks and appointments.',
                  problem='Missing important tasks and appointments', competitors=['Named Rival'],
                  category='productivity', platform='Web', status='unlaunched')


def article(lane, index, tier):
    item = candidate(lane, index)
    now = datetime.now(timezone.utc).isoformat()
    item.update(url=f'https://www.reddit.com/r/tasks/comments/a{index}/post/',
                evidence={'type':'original_platform_post'}, author=f'author{index}')
    item['evaluation']['relevance'] = .95 if tier=='exact' else .72
    if lane=='competitors':
        name = 'Named Rival' if tier=='exact' else f'Other Maker {index}'
        quote = f'We built our app {name} to remind users of important tasks and appointments.'
        item.update(title=quote, summary=quote)
        item['evaluation'].update(policy_version=17, competitor_name=name, competitor_job_quote=quote,
            competitor_publisher_quote='We built our app', evidence_quote=quote, checked_at=now)
    return item


@pytest.mark.parametrize('lane', ['competitors','conversations'])
@pytest.mark.parametrize('quantity,expected', [(25,(25,0,0)),(4,(4,6,5)),(2,(2,1,2))])
def test_lane_fills_by_tier_and_never_pads_or_displaces_exact(monkeypatch, lane, quantity, expected):
    import research_quality as quality
    exact = [article(lane,index,'exact') for index in range(quantity)]
    adjacent_count = 6 if quantity >= 4 else 1
    adjacent = [article(lane,index,'adjacent') for index in range(100,100+adjacent_count)]
    category_count = 12 if quantity >= 4 else 2
    broad = [article(lane,index,'category') for index in range(200,200+category_count)]
    scope_checked,_,_ = quality.qualify_results(PROJECT,broad,True,True)
    monkeypatch.setattr(quality,'market_matches',lambda project:scope_checked)
    selected,report = select_results(PROJECT,adjacent+exact,require_evaluation=True,native_only=True)
    if quantity==25:
        from research_quality import LANE_LIMITS
        expected=(25,min(adjacent_count,LANE_LIMITS[lane]-25),0)
    assert tuple(report['tier_counts'][lane].values()) == expected
    assert [source['match_tier'] for source in selected] == [
        tier for tier,count in zip(('exact','adjacent','category'),expected) for _ in range(count)
    ]
    assert {source['id'] for source in selected if source['match_tier']=='exact'} == {source['id'] for source in exact}


@pytest.mark.parametrize('tier', ['exact','adjacent'])
def test_conversation_without_popularity_qualifies_with_original_evidence(tier):
    item=article('conversations',1,tier)
    item.pop('metrics')
    selected,report=select_results(PROJECT,[item],require_evaluation=True,native_only=True)
    assert [source['match_tier'] for source in selected]==[tier]
    assert selected[0]['attention']['status']=='unverified'
    assert not report['pending']


@pytest.mark.parametrize('problem', ['spam','stale','index_excerpt','no_verdict'])
def test_conversation_still_requires_safety_and_evidence(problem):
    from datetime import timedelta
    item=article('conversations',1,'exact')
    if problem=='spam':
        item['summary']+=' Join my Discord.'
    elif problem=='stale':
        item['published_at']=(datetime.now(timezone.utc)-timedelta(days=31)).isoformat()
    elif problem=='index_excerpt':
        item['evidence']={'type':'indexed_public_post'}
    else:
        item.pop('evaluation')
    assert select_results(PROJECT,[item],True,True)[0]==[]


def test_market_conversations_with_no_metrics_still_need_a_project_verdict(monkeypatch):
    import research_providers as providers
    import research_retrieval as retrieval
    matching=article('conversations',1,'adjacent')
    unrelated=article('conversations',2,'adjacent')
    for source in (matching,unrelated):
        source.pop('metrics')
    monkeypatch.setattr(retrieval,'market_sources',lambda _: [matching,unrelated])
    def evaluate(brief,sources):
        return sources if brief.name.startswith('Market ') else [row for row in sources if row['id']==matching['id']]
    monkeypatch.setattr(providers,'cached_evaluations',evaluate)
    selected,_=select_results(PROJECT,[],True,True)
    assert [(row['id'],row['match_scope'],row['match_tier']) for row in selected]==[(matching['id'],'market','category')]


def test_competitor_tier_uses_verified_capability_instead_of_supplied_name():
    found=article('competitors',1,'adjacent')
    found['evaluation'].update(relevance=.96,competitor_relationship='same_job')
    supplied=article('competitors',2,'exact')
    supplied['evaluation'].update(competitor_relationship='partial_overlap')
    selected,_=select_results(PROJECT,[found,supplied],True,True)
    assert {row['id']:row['match_tier'] for row in selected}=={found['id']:'exact',supplied['id']:'adjacent'}


@pytest.mark.parametrize('promotion', [False,True])
def test_personal_software_workaround_has_to_express_a_remaining_need(promotion):
    item=article('conversations',1,'exact')
    quote='I still cannot track overdue tasks reliably. Does anyone have a better tool?'
    item.update(title='I built a small tool for my own use',summary=quote+(' Join the waitlist for early access.' if promotion else ''))
    item['evaluation'].update(need_type='workflow_friction',policy_version=17,evidence_quote=quote,request_quote=quote)
    selected,_=select_results(PROJECT,[item],True,True)
    assert bool(selected)==(not promotion)


def test_builder_asking_practitioners_about_their_work_cannot_be_an_exact_lead():
    item=article('conversations',1,'exact')
    quote='Sometimes nobody notices until a certificate expires.'
    item.update(title='How do you track contractor compliance?',
                summary=quote+' I would like to understand how this works on your projects. '
                "I'm working on a small tool in this area. I'm not a construction PM myself, so I'd rather hear from people who deal with this.")
    item['evaluation'].update(need_type='workflow_friction',policy_version=17,evidence_quote=quote,request_quote=quote)
    selected,quality=select_results(PROJECT,[item],True,True)
    assert selected==[]
    assert quality['rejected']==[{'id':item['id'],'reason':'No current unresolved audience need is evidenced.'}]


def test_hypothetical_demand_poll_cannot_be_an_exact_lead():
    item=article('conversations',1,'exact')
    quote='Which part of logging meals would you pay to never do again?'
    item.update(title=quote,summary=quote)
    item['evaluation'].update(need_type='workflow_friction',policy_version=17,evidence_quote=quote,request_quote=quote)
    selected,quality=select_results(PROJECT,[item],True,True)
    assert selected==[]
    assert quality['rejected']==[{'id':item['id'],'reason':'The evidence asks other people about hypothetical demand.'}]


def test_query_plan_drops_generic_and_proven_low_yield_phrases():
    from collect_public import plan_queries,record_query_yield
    from research_retrieval import market_key

    model={'conversations':['mac productivity','desktop applications','missed appointments reminders',
                            'forgot important tasks','appointment reminder software']}
    key=market_key(PROJECT,model)
    checked=[{'id':'accepted','intent':'conversations'}]
    good={'query':'appointment reminder software','platform':'X','lane':'conversations','status':'completed',
          'returned':1,'source_ids':['accepted']}
    bad={**good,'query':'forgot important tasks','returned':0,'source_ids':[]}
    for _ in range(3):
        record_query_yield(key,[bad,good],checked,checked)
    assert plan_queries(PROJECT,model,'conversations','X') == [
        'site:x.com appointment reminder software','site:x.com missed appointments reminders']
