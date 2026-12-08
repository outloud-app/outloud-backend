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
    assert tuple(report['tier_counts'][lane].values()) == expected
    assert [source['match_tier'] for source in selected] == [
        tier for tier,count in zip(('exact','adjacent','category'),expected) for _ in range(count)
    ]
    assert {source['id'] for source in selected if source['match_tier']=='exact'} == {source['id'] for source in exact}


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
