import sqlite3

import httpx
import pytest

import provider_budget as budget
from native_access import actor_start
from research_providers import metered_gemini


def test_calendar_rollover_and_market_caps(monkeypatch):
    monkeypatch.setenv('OUTLOUD_MONTHLY_BUDGET_MICROUSD', '100')
    monkeypatch.setenv('OUTLOUD_MARKET_BUDGET_MICROUSD', '60')
    path = budget.budget_path()
    with budget.market_budget('studio'):
        january = budget.reserve(path, 'apify', 60)
        with pytest.raises(budget.BudgetExceeded, match='market'):
            budget.reserve(path, 'apify', 1)
    with budget.market_budget('food'):
        budget.reserve(path, 'apify', 40)
        with pytest.raises(budget.BudgetExceeded, match='monthly'):
            budget.reserve(path, 'apify', 1)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE provider_spend SET created='2001-01-01'")
    budget.release(january)
    with budget.market_budget('studio'):
        budget.reserve(path, 'apify', 60)
        with pytest.raises(budget.BudgetExceeded, match='market'):
            budget.reserve(path, 'apify', 1)


def test_failed_actor_does_not_erase_charged_usage(monkeypatch):
    path = budget.budget_path()
    reservation = budget.reserve(path, 'apify', 25)
    budget.bind_run(reservation, 'apify1', 'owner')
    budget.settle_run('apify1', 'owner', dict(id='apify1', status='FAILED', usageTotalUsd=.00003))
    with sqlite3.connect(path) as db:
        assert budget.month_used(db) == 30


def test_audit_refresh_settles_terminal_receipts_for_the_active_brief_only(monkeypatch):
    from native_conversations import credential_fingerprint

    monkeypatch.setenv('APIFY_TOKEN','audit-test')
    monkeypatch.setenv('OUTLOUD_AUDIT_PROJECT_MICROUSD','100')
    path = budget.budget_path()
    owner = credential_fingerprint()
    with budget.spend_scope(audit_project='first'):
        budget.bind_run(budget.reserve(path,'apify',50),'done',owner)
        budget.bind_run(budget.reserve(path,'apify',25),'running',owner)
        budget.bind_run(budget.reserve(path,'apify',25),'foreign','another-token')
    with budget.spend_scope(audit_project='second'):
        budget.bind_run(budget.reserve(path,'apify',50),'other',owner)

    requested = []

    def receipt(url, **kwargs):
        run = url.rsplit('/',1)[-1]
        requested.append(run)
        assert kwargs['headers']['Authorization']=='Bearer audit-test'
        return httpx.Response(200,request=httpx.Request('GET',url),json={'data':{
            'id':run,'status':'TIMED-OUT' if run=='done' else 'RUNNING','usageTotalUsd':.000005}})

    monkeypatch.setattr(httpx,'get',receipt)
    with budget.spend_scope(audit_project='first'):
        with pytest.raises(budget.RefreshBudgetExceeded):
            budget.reserve(path,'apify',1)
        budget.refresh_audit_apify_receipts()
        budget.reserve(path,'apify',45)
        with pytest.raises(budget.RefreshBudgetExceeded):
            budget.reserve(path,'apify',1)
    assert sorted(requested)==['done','running']
    with sqlite3.connect(path) as db:
        assert dict(db.execute('SELECT run_id,actual FROM apify_budget_runs'))=={
            'done':5,'running':None,'foreign':None,'other':None}


@pytest.mark.parametrize('status,remaining', [(400, 0), (503, 25)])
def test_actor_rejection_releases_only_a_confirmed_unstarted_call(status, remaining):
    path = budget.budget_path()
    reservation = budget.reserve(path, 'apify', 25)
    request = httpx.Request('POST', 'https://example.com')
    with pytest.raises(httpx.HTTPStatusError):
        actor_start(lambda *args: httpx.Response(status, request=request), str(request.url), reservation=reservation)
    with sqlite3.connect(path) as db:
        assert budget.month_used(db) == remaining


@pytest.mark.parametrize('model,method,tokens,net', [
    ('gemini-3.5-flash-lite', 'generateContent',
     dict(promptTokenCount=100, cachedContentTokenCount=10, candidatesTokenCount=10,
          thoughtsTokenCount=2, totalTokenCount=112), 58),
    ('gemini-embedding-001', 'batchEmbedContents', dict(promptTokenCount=100), 15),
])
def test_gemini_settles_from_tokens_even_if_the_result_cannot_be_used(monkeypatch, model, method, tokens, net):
    monkeypatch.setenv('OUTLOUD_PAID_RESEARCH', '1')
    response = httpx.Response(200, json={'usageMetadata': tokens})
    metered_gemini(lambda *a, **kw: response, model, method, 'gemini', 'test',
                   {'generationConfig':{'maxOutputTokens':32}}, 1)
    with sqlite3.connect(budget.budget_path()) as db:
        assert budget.month_used(db) == net
        assert db.execute("SELECT settlement_kind FROM provider_spend WHERE id LIKE 'settled:%'").fetchone() == ('gemini_usage',)


def test_review_capacity_is_held_before_collection_and_unused_room_is_released(monkeypatch):
    monkeypatch.setenv('OUTLOUD_MONTHLY_BUDGET_MICROUSD', '100')
    path = budget.budget_path()
    with budget.hold_evaluation(60):
        with pytest.raises(budget.BudgetExceeded):
            budget.reserve(path, 'apify', 41)
        budget.reserve(path, 'apify', 40)
        budget.reserve(path, 'gemini', 35)
        with pytest.raises(budget.BudgetExceeded):
            budget.reserve(path, 'apify', 1)
    budget.reserve(path, 'apify', 25)


def test_audit_project_cap_counts_reservations_across_market_and_lane_changes(monkeypatch):
    monkeypatch.setenv('OUTLOUD_AUDIT_PROJECT_MICROUSD','100')
    path=budget.budget_path()
    with budget.spend_scope(audit_project='first'):
        with budget.market_budget('initial'):
            start=budget.reserve(path,'gemini-plan',60)
        with budget.market_budget('planned'), budget.spend_scope(lane='conversations'):
            with pytest.raises(budget.RefreshBudgetExceeded):
                budget.reserve(path,'apify',41)
            budget.release(start)
            budget.reserve(path,'apify',100)
    with budget.spend_scope(audit_project='second'):
        budget.reserve(path,'apify',100)
    with sqlite3.connect(path) as db:
        assert db.execute("""SELECT SUM(reserved) FROM provider_spend
            WHERE audit_project='first' AND lane='conversations'""").fetchone()[0]==100


def test_gemini_releases_completed_http_failures_but_not_client_read_timeouts(monkeypatch):
    monkeypatch.setenv('OUTLOUD_PAID_RESEARCH','1')
    model='gemini-3.5-flash-lite'
    body={'generationConfig':{'maxOutputTokens':32}}
    metered_gemini(lambda *a, **kw: httpx.Response(503),model,'generateContent','gemini','test',body,1)
    with sqlite3.connect(budget.budget_path()) as db:
        assert budget.month_used(db)==0

    def timeout(*args,**kwargs):
        raise httpx.ReadTimeout('No terminal response')

    with pytest.raises(httpx.ReadTimeout):
        metered_gemini(timeout,model,'generateContent','gemini','test',body,1)
    with sqlite3.connect(budget.budget_path()) as db:
        assert budget.month_used(db)>0


def test_tiktok_and_initial_review_fit_a_dollar_fifty(monkeypatch):
    from research_providers import gemini_reservation
    monkeypatch.setenv('OUTLOUD_AUDIT_PROJECT_MICROUSD','1500000')
    monkeypatch.setenv('OUTLOUD_MARKET_BUDGET_MICROUSD','1500000')
    path=budget.budget_path()
    one_batch=gemini_reservation('gemini-3.5-flash-lite',160_000,4096)
    with budget.track_budget_denials() as denials, budget.market_budget('audit-market'):
        with budget.spend_scope(audit_project='Calorie tracker'), budget.hold_evaluation(one_batch):
            with budget.spend_scope(lane='competitors'):
                budget.reserve(path,'apify-search',500_000)
            with budget.spend_scope(lane='conversations'):
                with pytest.raises(budget.BudgetExceeded) as caught:
                    budget.reserve(path,'apify-native-reddit-search',1_000_000)
                assert caught.value.lane=='conversations'
            budget.reserve(path,'gemini',one_batch)
        assert dict(denials)=={'conversations':1}
