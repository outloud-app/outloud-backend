import asyncio
from copy import deepcopy
import threading
import time

import app
import desktop_research as desktop
from test_desktop_access import BRIEF, TOKEN, client, reply

HEADERS = {'Authorization':'Bearer '+TOKEN, 'X-Outloud-Research-Contract':'1'}
ATTEMPT = '976510b8-2251-4d79-9b7f-5480d74f8bd0'


def fixture_delivery():
    publications = {}
    sections = {}
    for lane, platform, url in (
        ('conversations', 'Reddit', 'https://www.reddit.com/r/saas/comments/1example/topic/'),
        ('competitors', 'X', 'https://x.com/product_founder/status/2000000000000000011/'),
        ('for_you', 'Instagram', 'https://www.instagram.com/reel/original-3/'),
    ):
        attested = {'competitor_id':'product-1', 'publisher_role':'founder',
                    'publisher_account':'https://x.com/product_founder',
                    'attribution_evidence':['https://example.com/team','https://example.com/launch']}
        ids = []
        for index in range(18):
            ident = f'{lane}-{index}'
            ids.append(ident)
            membership = {'retrieval_status':'verified_original', 'ranking':{'score':8} if index<2 else None,
                          'attribution':[attested] if lane=='competitors' else []}
            publications[ident] = {'id':ident,'platform':platform,'url':url,'indexed':None,
                'original':{'title':'Product launch','summary':'Firsthand product release details',
                            'author':'product_founder','kind':'Video' if lane=='for_you' else 'Post'},
                'sections':{lane:membership}}
        sections[lane] = {'status':'finished','completion_seconds':18.0,'publication_ids':ids}
    shared = 'competitors-2'
    publications[shared]['sections']['conversations'] = {
        'retrieval_status':'verified_original','ranking':None,'attribution':[]}
    sections['conversations']['publication_ids'].append(shared)
    return {'version':1,'sections':sections,'publications':publications,
            'competitors':{'product-1':{'id':'product-1','title':'Example product','profiles':{}}},
            'competitor_targets':[{'id':'supplied-1','input':'Example product','competitor_id':'product-1',
                                   'status':'collected'}]}


def get_when(client, url, predicate):
    for _ in range(150):
        response = client.get(url, headers=HEADERS)
        assert response.status_code == 200
        value = response.json()
        if predicate(value):
            return value
        time.sleep(.01)
    raise AssertionError('The expected research revision did not arrive')


def test_authenticated_versioned_snapshots_are_durable_and_idempotent(client, monkeypatch):
    reply(monkeypatch)
    running, release, called = threading.Event(), threading.Event(), []
    delivery = fixture_delivery()

    async def engine(data, metadata, model, deadline, update):
        called.append((data, model, deadline))
        partial = deepcopy(delivery)
        partial['sections']['for_you']['status']='active'
        update({'product':'complete','for_you':'active','competitors':'complete'}, partial)
        running.set()
        assert await asyncio.to_thread(release.wait, 3)
        update(dict.fromkeys(desktop.MILESTONES,'complete'), delivery, 'complete')

    monkeypatch.setattr(desktop,'run_engine',engine)
    created = client.post('/desktop/research',headers=HEADERS,json={**BRIEF,'competitors':['Example product']})
    assert created.status_code == 200
    url = '/desktop/projects/'+created.json()['id']+'/stream'
    assert client.get(url, headers=HEADERS).json()['status']=='not_started'
    assert client.post(url, headers=HEADERS, json={'model':'unapproved/paid'}).status_code==422
    start = client.post(url,headers=HEADERS,json={'request_id':ATTEMPT,'seconds_remaining':240}).json()
    assert running.wait(2)
    try:
        progress = get_when(client, url, lambda r:r['revision']>start['revision'])
        duplicate = client.post(url,headers=HEADERS,json={'request_id':ATTEMPT,'retry':True}).json()
        assert progress['revision']==duplicate['revision']
        assert progress['milestones']['for_you']=='active'
        assert progress['workspace']['results']['delivery']['publications']['competitors-2']['sections'].keys()=={
            'competitors','conversations'}
        assert called[0][0]['competitors']==['Example product']
        assert called[0][0]['keywords']==BRIEF['keywords']
        assert called[0][1]==desktop.DEFAULT_MODEL and called[0][2]<=time.time()+240
    finally:
        release.set()
    result = get_when(client,url,lambda r:r['status']=='complete')
    assert result['revision']>progress['revision']
    assert result['workspace']['results']['delivery']==delivery
    # The new endpoints rely on the same independent entitlement check as the old endpoints.
    assert client.get(url, headers={'X-Outloud-Research-Contract':'1'}).status_code==401
    around_restart = client.post(url,headers=HEADERS,json={'request_id':ATTEMPT,'retry':True}).json()
    assert around_restart == result
    assert len(called)==1
    reply(monkeypatch, license_subject='c'*64)
    assert client.get(url,headers=HEADERS).status_code==404
    assert client.post(url,headers=HEADERS,json={}).status_code==404


def test_deadline_and_failed_refresh_preserve_committed_results(client, monkeypatch):
    reply(monkeypatch)
    delivery = fixture_delivery()
    async def complete(data, metadata, model, deadline, update):
        update(dict.fromkeys(desktop.MILESTONES,'complete'),delivery,'complete')
    monkeypatch.setattr(desktop,'run_engine',complete)
    project=client.post('/desktop/research',headers=HEADERS,json=BRIEF).json()['id']
    url=f'/desktop/projects/{project}/stream'
    client.post(url,headers=HEADERS,json={})
    first=get_when(client,url,lambda r:r['status']=='complete')

    def interrupted(data, metadata, model, deadline, update):
        raise RuntimeError('fixture connection interrupted')
    monkeypatch.setattr(desktop,'run_engine',interrupted)
    client.post(url,headers=HEADERS,json={'retry':True,'request_id':ATTEMPT})
    failed=get_when(client,url,lambda r:r['status']=='failed')
    assert failed['revision']>first['revision']
    assert failed['workspace']['results']['delivery']==delivery
    with app.connect() as db:
        db.execute("UPDATE desktop_research_jobs SET status='running', deadline=?",(time.time()-1,))
    partial=client.get(url,headers=HEADERS).json()
    assert partial['status']=='partial' and partial['revision']>failed['revision']
    assert partial['workspace']['results']['delivery']==delivery


def test_desktop_engine_pauses_before_provider_calls_when_budget_is_exhausted(monkeypatch):
    calls = []
    monkeypatch.setenv('OUTLOUD_DESKTOP_AGENTIC_LIVE', '1')
    monkeypatch.setenv('OUTLOUD_DESKTOP_APIFY_PREPAID_USD', '0.75')
    monkeypatch.setenv('OPENROUTER_API_KEY','test-placeholder')
    monkeypatch.setenv('APIFY_TOKEN','test-placeholder')
    def reject(_):
        raise desktop.BudgetExceeded('Exhausted')
    monkeypatch.setattr(desktop,'within_budget',reject)
    monkeypatch.setattr(desktop.httpx,'AsyncClient',lambda *args,**kwargs: (_ for _ in ()).throw(
        AssertionError('No provider client before the budget gate')))
    asyncio.run(desktop.run_engine(BRIEF,{},desktop.DEFAULT_MODEL,time.time()+60,
                lambda progress, delivery=None, state='running', error=None: calls.append((state,error))))
    assert calls[-1][0]=='failed' and 'reserved or spent' in calls[-1][1]


def test_preview_of_versioned_original_requires_same_desktop_owner(client, monkeypatch):
    import live_discovery

    reply(monkeypatch)
    delivery = fixture_delivery()
    source = delivery['publications']['for_you-0']['url']

    async def complete(data, metadata, model, deadline, update):
        update(dict.fromkeys(desktop.MILESTONES,'complete'),delivery,'complete')

    monkeypatch.setattr(desktop,'run_engine',complete)
    monkeypatch.setattr(live_discovery,'fetch_post_preview',
                        lambda url: {'thumbnail':'https://cdn.example.com/real.jpg'} if url==source else {})
    project = client.post('/desktop/research',headers=HEADERS,json=BRIEF).json()['id']
    url = f'/desktop/projects/{project}/stream'
    client.post(url,headers=HEADERS,json={})
    get_when(client,url,lambda r:r['status']=='complete')
    preview = '/desktop/sources/thumbnail'
    assert client.post(preview,headers=HEADERS,json={'url':source,'include_video':True}).json()['thumbnail'].endswith('real.jpg')
    reply(monkeypatch,license_subject='c'*64)
    assert client.post(preview,headers=HEADERS,json={'url':source,'include_video':True}).status_code==404


def test_x_preview_reuses_captured_media_without_acquisition(client, monkeypatch):
    import live_discovery

    reply(monkeypatch)
    delivery = fixture_delivery()
    first = delivery['publications']['competitors-0']
    later = delivery['publications']['competitors-1']
    poster = 'https://pbs.twimg.com/media/original.jpg'
    clip = 'https://video.twimg.com/movie.mp4'
    later['original']['media'] = {'type': 'video', 'poster': poster, 'url': clip}

    async def complete(data, metadata, model, deadline, update):
        update(dict.fromkeys(desktop.MILESTONES, 'complete'), delivery, 'complete')

    def unexpected_fetch(_):
        raise AssertionError('A captured X attachment must never trigger acquisition')

    monkeypatch.setattr(desktop, 'run_engine', complete)
    monkeypatch.setattr(live_discovery, 'fetch_post_preview', unexpected_fetch)
    project = client.post('/desktop/research', headers=HEADERS, json=BRIEF).json()['id']
    stream = f'/desktop/projects/{project}/stream'
    client.post(stream, headers=HEADERS, json={})
    get_when(client, stream, lambda r: r['status'] == 'complete')
    path = '/desktop/sources/thumbnail'
    check = {'url': first['url']}
    assert client.post(path, headers=HEADERS, json=check).json() == {'thumbnail': poster, 'media_type': 'video'}
    assert client.post(path, headers=HEADERS, json={**check, 'include_video': True}).json()['video'] == clip
    alias = 'https://twitter.com/Product_Founder/status/2000000000000000011?s=20'
    assert client.post(path, headers=HEADERS, json={'url': alias}).json()['thumbnail'] == poster
    assert client.post(path, headers=HEADERS, json={'url': alias.replace('0011', '00110')}).status_code == 404
    reply(monkeypatch, license_subject='c'*64)
    assert client.post(path, headers=HEADERS, json=check).status_code == 404


def test_desktop_source_icon_caches_metadata_without_onboarding_usage(client, monkeypatch):
    reply(monkeypatch)
    calls = []
    icon = 'https://example.com/source-icon.png'
    monkeypatch.setattr(app, 'page_metadata', lambda url: calls.append(url) or {'icon': icon})
    request = {'url': 'https://example.com/product'}
    path = '/desktop/sources/icon'
    for _ in range(2):
        assert client.post(path, headers=HEADERS, json=request).json() == {'icon': icon}
    assert calls == [request['url']]
    with app.connect() as db:
        assert db.execute("SELECT key FROM limits WHERE key LIKE 'metadata-attempt:%'").fetchone() is None


def test_usage_counts_accepted_attempt_once_and_stays_private(client, monkeypatch):
    reply(monkeypatch, founding_number=12)

    async def complete(data, metadata, model, deadline, update):
        update(dict.fromkeys(desktop.MILESTONES, 'complete'), fixture_delivery(), 'complete')

    monkeypatch.setattr(desktop, 'run_engine', complete)
    project = client.post('/desktop/research', headers=HEADERS, json=BRIEF).json()['id']
    stream = f'/desktop/projects/{project}/stream'
    client.post(stream, headers=HEADERS, json={'request_id': ATTEMPT})
    get_when(client, stream, lambda r: r['status'] == 'complete')
    client.post(stream, headers=HEADERS, json={'request_id': ATTEMPT, 'retry': True})
    path = '/desktop/research/usage'
    usage = client.get(path, headers=HEADERS).json()
    assert (usage['recorded_sessions'], usage['plan'], usage['last_model']) == (1, 'Founding access', desktop.DEFAULT_MODEL)
    reply(monkeypatch, license_subject='c'*64)
    assert client.get(path, headers=HEADERS).json()['recorded_sessions'] == 0


def test_landing_icon_prefers_highest_resolution_publisher_asset():
    parser = app.MetadataParser()
    parser.feed('<link rel="icon" href="/icon32.png" sizes="32x32">'
                '<link rel="apple-touch-icon" href="/touch.png" sizes="180x180">'
                '<link rel="icon" href="/icon192.png" sizes="192x192">'
                '<link rel="stylesheet" href="/not-artwork.css">')
    assert parser.icon == '/icon192.png'


def test_interrupted_research_reconciles_known_runs(monkeypatch):
    import pytest
    from unittest.mock import AsyncMock

    monkeypatch.setenv('OUTLOUD_DESKTOP_AGENTIC_LIVE','1')
    monkeypatch.delenv('OUTLOUD_TEST_LICENSING', raising=False)
    monkeypatch.setenv('OUTLOUD_DESKTOP_APIFY_PREPAID_USD','0.75')
    for key in ('APIFY_TOKEN','OPENROUTER_API_KEY'):
        monkeypatch.setenv(key,'test-placeholder')
    monkeypatch.setattr(desktop,'within_budget',lambda _:None)
    monkeypatch.setattr(desktop,'hosted_exa_remaining',lambda:10)
    monkeypatch.setattr(desktop.OpenRouterFreeModel,"remaining",lambda _:30)
    monkeypatch.setattr(desktop.OpenRouterFreeModel,'preflight',AsyncMock(return_value={'local_daily_remaining':30}))
    monkeypatch.setattr(desktop.ApifyPrepaidSearch,'preflight',AsyncMock(return_value={'account_remaining_usd':1}))
    reconcile=AsyncMock()
    monkeypatch.setattr(desktop.ApifyPrepaidSearch,'reconcile',reconcile)
    monkeypatch.setattr(desktop.SpecializedResearchSession,'run',AsyncMock(side_effect=RuntimeError('interrupted')))
    with pytest.raises(RuntimeError,match='interrupted'):
        asyncio.run(desktop.run_engine(BRIEF,{},desktop.DEFAULT_MODEL,time.time()+60,lambda _:None))
    reconcile.assert_awaited_once()
