import asyncio
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import pytest
from fastapi import HTTPException
import wallet
import apify_mcp as m
from test_desktop_access import client,reply,BRIEF,TOKEN


def test_founder(tmp_path):
    anchor=datetime(2024,1,31,12,tzinfo=timezone.utc)
    terms=dict(access_starts_at=anchor.isoformat(),access_ends_at=wallet.anniversary(anchor,12).isoformat(),
               plan_id='founding',credits=3000)
    with sqlite3.connect(tmp_path/'ledger') as db:
        for n in range(12):
            now=int(wallet.anniversary(anchor,n).timestamp())
            assert wallet.sync(db,'a',terms,now)['included']==3000
            if not n:
                wallet.reserve(db,'a','p','job',now)
                wallet.settle(db,'p','job',wallet.COSTS,now)
                assert wallet.sync(db,'a',terms,now)['included']==2600
        assert wallet.anniversary(anchor,1).day==29 and wallet.anniversary(anchor,2).day==31
        with pytest.raises(HTTPException):
            wallet.sync(db,'a',terms,int(wallet.anniversary(anchor,12).timestamp()))
        assert db.execute("SELECT SUM(amount) FROM credit_entries WHERE kind='grant'").fetchone()[0]==36000


def test_wallet_and_replay():
    with sqlite3.connect(':memory:') as db:
        wallet.setup(db)
        wallet.grant(db,'a','included',1000,1,10)
        for job,lanes,remain in [('1',tuple(wallet.COSTS),600),('2',tuple(wallet.COSTS),200),('3',['conversations'],50)]:
            wallet.reserve(db,'a','p',job,1,lanes)
            wallet.settle(db,'p',job,lanes,1)
            wallet.settle(db,'p',job,lanes,1)
            assert wallet.balance(db,'a',1)['included']==remain
        with pytest.raises(HTTPException):
            wallet.reserve(db,'a','p','4',1,['for_you'])
        for _ in range(2):
            wallet.grant(db,'a','pi_paid',1000,1)
        assert wallet.balance(db,'a',1)['purchased']==1000
        wallet.reserve(db,'a','p','5',1,purchased=True)
        wallet.settle(db,'p','5',[],11)
        assert wallet.balance(db,'a',11)==dict(included=0,held=0,purchased=1000,reset=None)


def test_race(tmp_path):
    path=tmp_path/'db'
    with sqlite3.connect(path) as db:
        wallet.setup(db)
        wallet.grant(db,'a','grant',600,1,100)
    def run(i):
        with sqlite3.connect(path) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                wallet.reserve(db,'a','p',str(i),2)
                return str(i)
            except HTTPException:
                return None
    with ThreadPoolExecutor(2) as pool:
        winners=list(filter(bool,pool.map(run,[1,2])))
    assert len(winners)==1
    with sqlite3.connect(path) as db:
        wallet.settle(db,'p',winners[0],{'competitors','for_you'},3)
        wallet.settle(db,'p',winners[0],wallet.COSTS,4)
        assert wallet.balance(db,'a',4)['included']==350


@pytest.mark.parametrize('n',[14,15,16])
def test_floor(n):
    rows={i:dict(url=f'https://x.com/account/status/{i}',original={'author':'name'},sections={'conversations':{'ranking':{'score':.9}}}) for i in range(n)}
    delivery=dict(sections={'conversations':dict(status='finished',publication_ids=list(rows)+[0])},publications=rows)
    assert bool(wallet.accepted(delivery))==(n>=15)
    assert len(delivery['publications'])==n


def test_mcp(tmp_path,monkeypatch):
    path=tmp_path/'ledger'
    calls=[]
    async def invoke(headers,name,args):
        calls.append(name)
        if name==m.START:
            if len(calls)>1: raise TimeoutError
            return {'runId':'run'}
        return dict(datasetId='out',offset=args['offset'],items=list(range(16))[args['offset']:][:args['limit']],totalItemCount=16)
    monkeypatch.setattr(m,'call',invoke)
    payload=dict(searchQueries=['customer problem'],searchType='Latest',tweetLanguage='en',excludeRetweets=True,start='2026-11-01',maxTweetsPerQuery=16)
    m.validate(m.X,payload,16,.03,32)
    with pytest.raises(ValueError):
        m.validate(m.X,{**payload,'cookies':'bad'},16,.03,32)
    run=asyncio.run(m.start({},path,'id',m.X,payload,16,.03,32))
    with sqlite3.connect(path) as db:
        db.execute("UPDATE mcp_requests SET dataset='out'")
    assert asyncio.run(m.items({},path,dict(id=run,status='SUCCEEDED',defaultDatasetId='out'),16))==list(range(16))
    with pytest.raises(ValueError):
        asyncio.run(m.items({},path,dict(id=run,status='SUCCEEDED',defaultDatasetId='other'),16))
    with pytest.raises(TimeoutError):
        asyncio.run(m.start({},path,'second',m.X,payload,16,.03,32))
    assert db.execute("SELECT status FROM mcp_requests WHERE reservation='second'").fetchone()[0]=='uncertain'
    assert calls==[m.START,m.READ,m.READ,m.START]


def test_account_contract(client,monkeypatch):
    now=datetime.now(timezone.utc)
    reply(monkeypatch,plan_id='launch',access_starts_at=now.replace(day=1,hour=0).isoformat(),
          catalogue=dict(version='1.2026.20',costs=wallet.COSTS,plans=dict(launch=dict(name='Launch',credits=3000,projects=1,renewal='monthly'))))
    h={'Authorization':'Bearer '+TOKEN}
    assert client.post('/desktop/research',headers=h,json=BRIEF).status_code==200
    assert client.post('/desktop/research',headers=h,json={**BRIEF,'name':'other'}).status_code==409
    data=client.get('/desktop/research/usage',headers=h).json()
    assert data['saved_projects']==1 and data['included']==3000


def test_scheduled_dispatch_and_deletion(client,monkeypatch):
    import app
    import desktop_research as jobs
    import schedules
    import time
    now=datetime.now(timezone.utc)
    plan=dict(name='Founding License',credits=3000,projects=3,renewal='none')
    anchor=now.replace(day=1,hour=0).isoformat()
    reply(monkeypatch,plan_id='founding',access_starts_at=anchor,
          catalogue=dict(version='1.2026.20',costs=wallet.COSTS,plans=dict(founding=plan)))
    h={'Authorization':'Bearer '+TOKEN}
    project=client.post('/desktop/research',headers=h,json=BRIEF).json()['id']
    base='/desktop/projects/'+project
    choices=dict(intervals={'conversations':7,'for_you':3},timezone='America/New_York')
    monkeypatch.delenv('OUTLOUD_SCHEDULES',raising=False)
    assert client.post(base+'/schedule',headers=h,json=choices).status_code==503
    monkeypatch.setenv('OUTLOUD_SCHEDULES','1')
    summary=client.post(base+'/schedule',headers=h,json=choices).json()
    assert not summary['purchased'] and 1500<=summary['month']<=1600
    proposal=dict(choices,intervals={'all':1})
    assert client.post(base+'/estimate',headers=h,json=proposal).json()['month']==12000
    assert client.get(base+'/schedule',headers=h).json()['intervals']==choices['intervals']
    paused=client.post(base+'/schedule',headers=h,json=dict(choices,paused=True)).json()
    assert paused['paused'] and paused['month']==0
    assert client.get(base+'/schedule',headers=h).json()['paused']
    assert not client.post(base+'/schedule',headers=h,json=choices).json()['paused']
    with app.connect() as db:
        db.execute("UPDATE research_schedule SET due=? WHERE lane='conversations'",(int(time.time()-864000),))
    calls=[]
    async def engine(data,metadata,model,deadline,update,lanes):
        calls.append(lanes)
        rows={str(i):dict(url=f'https://x.com/example/status/{i}',original={'author':'name'},
                    sections={'conversations':{'ranking':{'score':.95}}}) for i in range(16)}
        delivery=dict(sections={'conversations':dict(status='finished',publication_ids=list(rows))},publications=rows)
        update({'conversations':'complete'},delivery,'complete')
    monkeypatch.setattr(jobs,'run_engine',engine)
    monkeypatch.setattr(schedules,'authorize',lambda owner:dict(plan,access_starts_at=anchor,
                       access_ends_at='2099-11-06T00:00:00+00:00',plan_id='founding'))
    schedules.tick()
    schedules.tick()
    assert calls==[('conversations',)]
    assert client.get('/desktop/research/usage',headers=h).json()['included']==2850
    assert client.post(base+'/delete',headers=h,json={'name':'other'}).status_code==409
    assert client.post(base+'/delete',headers=h,json={'name':BRIEF['name']}).status_code==200
    assert client.get(base+'/schedule',headers=h).status_code==404
    with app.connect() as db:
        assert not db.execute("SELECT * FROM research_schedule").fetchall()
        assert not db.execute("SELECT * FROM desktop_research_jobs").fetchall()
        assert db.execute("SELECT count(*) FROM credit_entries WHERE kind='settle'").fetchone()[0]==1


def test_dst():
    from zoneinfo import ZoneInfo
    import schedules
    zone='America/New_York'
    for month,day,hours in [(3,7,23),(10,31,25)]:
        when=datetime(2026,month,day,10,tzinfo=ZoneInfo(zone)).timestamp()
        assert schedules.next_due(when,1,zone)-when==hours*3600


def test_mcp_fallback_does_not_bypass_validation(monkeypatch):
    async def outage(*args):raise ConnectionError
    monkeypatch.setattr(m,'preflight',outage)
    monkeypatch.setenv('OUTLOUD_APIFY_TRANSPORT','fallback')
    with pytest.raises(ValueError):
        asyncio.run(m.route({},'bad',{},1,.03,32))
    payload={'startUrls':['https://x.com/example/status/1234']}
    assert not asyncio.run(m.route({},m.X,payload,1,.03,32))
    monkeypatch.setenv('OUTLOUD_APIFY_TRANSPORT','mcp')
    with pytest.raises(ConnectionError):
        asyncio.run(m.route({},m.X,payload,1,.03,32))
    with pytest.raises(ValueError):
        m.validate(m.X,{'startUrls':['https://127.0.0.1/']},1,.03,32)
    with pytest.raises(KeyError):
        m.schemas([])


def test_reversal_during_hold():
    with sqlite3.connect(':memory:') as db:
        wallet.setup(db)
        wallet.grant(db,'a','payment:x',1000,1)
        wallet.reserve(db,'a','p','job',1,purchased=True)
        db.execute("INSERT INTO credit_reversals VALUES('a','payment:x',2)")
        wallet.remove_reversed(db,'a','payment:x',2)
        assert wallet.balance(db,'a',2)['purchased']==0
        wallet.settle(db,'p','job',['for_you'],3)
        assert wallet.balance(db,'a',3)['purchased']==0
        assert db.execute('SELECT spent FROM credit_review').fetchone()[0]==100


def test_preview_private_claim_without_research(client,monkeypatch):
    import app,previews
    import time
    import hashlib,json
    proof='z'*43
    digest=hashlib.sha256(proof.encode()).hexdigest()
    h={'x-outloud-preview':proof}
    now=int(time.time())
    monkeypatch.setenv('OUTLOUD_DESKTOP_APIFY_PREPAID_USD','1')
    monkeypatch.setenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','0')
    with app.connect() as db:
        previews.setup(db)
        db.execute("INSERT INTO preview_access(proof,installation,expires) VALUES(?,?,?)",(digest,'test',now+3600))
    assert client.post('/desktop/preview',headers=h,json=BRIEF).status_code==409
    monkeypatch.setenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','1000000')
    with app.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        project=previews.create(db,digest,BRIEF,now)
        delivery={'sections':{'conversations':{'status':'finished','publication_ids':[str(i) for i in range(15)]}},
                  'publications':{str(i):dict(url=f'https://x.com/example/status/{i}',original={'author':'private'},
                    sections={'conversations':{'ranking':{'score':.9}}}) for i in range(15)}}
        db.execute("INSERT INTO desktop_research_jobs VALUES(?,?,?,'partial',1,'{}','model',?,NULL,NULL)",
                   (project['id'],'preview',now+300,json.dumps(delivery)))
        db.execute("UPDATE desktop_research_jobs SET status='running',progress=? WHERE project_id=?",
                   (json.dumps({'product':'complete','audience':'private','debug':'active'}),project['id']))
    running=client.get('/desktop/preview',headers=h)
    assert running.json()['milestones']=={'product':'complete'}
    assert 'private' not in running.text and 'https' not in running.text
    with app.connect() as db:
        db.execute("UPDATE desktop_research_jobs SET status='partial' WHERE project_id=?",(project['id'],))
    result=client.get('/desktop/preview',headers=h)
    assert result.json()['credits']==0 and 'private' not in result.text and 'https' not in result.text
    assert client.get('/desktop/preview').status_code==403
    reply(monkeypatch,plan_id='founding',access_starts_at=datetime.fromtimestamp(now-60,timezone.utc).isoformat(),
          catalogue=dict(version='1.2026.20',costs=wallet.COSTS,plans=dict(founding=dict(name='Founding',credits=3000,projects=3,renewal='none'))))
    h['Authorization']='Bearer '+TOKEN
    assert client.post('/desktop/preview/claim',headers=h,json={'credits':150}).status_code==409
    for _ in range(2):
        assert client.post('/desktop/preview/claim',headers=h,json={'credits':0}).json()=={'id':project['id']}
    assert client.get('/desktop/research/usage',headers=h).json()['included']==3000
    with app.connect() as db:
        db.execute('UPDATE preview_access SET expires=?',(now-1,))
    assert client.post('/desktop/preview/claim',headers=h,json={'credits':0}).json()=={'id':project['id']}
    assert client.delete('/desktop/preview',headers=h).status_code==409
    assert client.get('/desktop/research/usage',headers=h).json()['included']==3000
    with app.connect() as db:
        assert db.execute("SELECT count(*) FROM credit_entries WHERE kind='settle'").fetchone()[0]==0
        with pytest.raises(HTTPException):
            previews.claim(db,digest,'another-account',{},150,now)


def test_verified_monthly_period_after_short_month():
    terms=dict(access_starts_at='2027-02-28T00:00:00+00:00',access_ends_at='2027-03-31T00:00:00+00:00',
               plan_id='launch',credits=3000)
    with sqlite3.connect(':memory:') as db:
        end=int(datetime.fromisoformat(terms['access_ends_at']).timestamp())
        assert wallet.sync(db,'a',terms,end-1)['included']==3000
        assert wallet.balance(db,'a',end)['included']==0


def test_backup_restore_expire_and_audit(tmp_path):
    import desktop_research as jobs
    import release_control as ops
    path=tmp_path/'restored'
    with sqlite3.connect(':memory:') as db:
        jobs.table(db)
        wallet.grant(db,'a','lot',600,1)
        wallet.reserve(db,'a','project','job',1,purchased=True)
        db.execute("INSERT INTO desktop_research_jobs VALUES('project','job',1,'running',1,'{}','model',NULL,NULL,NULL)")
        db.commit()
        with sqlite3.connect(path) as other:
            db.backup(other)
    assert ops.inspect(path)['held']==400
    for _ in range(2):
        ops.repair(path,'expire','OPS-1')
    assert ops.inspect(path)['held']==0
    with sqlite3.connect(path) as db:
        assert wallet.balance(db,'a',10)['purchased']==600
        assert db.execute('SELECT COUNT(finished) FROM support_actions').fetchone()[0]==2


def test_receipt_after_restart_and_uncertain_block(monkeypatch):
    import release_control as ops
    import provider_budget as budget
    import httpx
    from native_conversations import credential_fingerprint
    path=budget.budget_path()
    monkeypatch.setenv('APIFY_TOKEN','test')
    reservation=budget.reserve(path,'apify-test',30000)
    payload={'startUrls':['https://x.com/example/status/1234']}
    async def invoked(*args):return {'runId':'abc'}
    monkeypatch.setattr(m,'call',invoked)
    asyncio.run(m.start({},path,reservation,m.X,payload,1,.03,32,owner=credential_fingerprint()))
    with pytest.raises(ValueError):m.check_pending(path,m.X)
    def receipt(url,**kwargs):
        assert url.endswith('/actor-runs/abc')
        return httpx.Response(200,json={'data':dict(status='ABORTED',id='abc',usageTotalUsd=.005)})
    monkeypatch.setattr(httpx,'get',receipt)
    for _ in range(2):ops.repair(path,'receipts','OPS-2')
    m.check_pending(path,m.X)
    assert ops.inspect(path)['monthly_exposure_microusd']==5000
    async def timeout(*args):raise TimeoutError
    monkeypatch.setattr(m,'call',timeout)
    with pytest.raises(TimeoutError):
        asyncio.run(m.start({},path,budget.reserve(path,'apify-test',30000),m.X,payload,1,.03,32,owner=credential_fingerprint()))
    ops.repair(path,'receipts','OPS-3')
    with pytest.raises(ValueError):m.check_pending(path,m.X)
    assert ops.inspect(path)['uncertain']==1
    assert ops.inspect(path)['monthly_exposure_microusd']==35000


@pytest.mark.parametrize('platform,actor,count,useful',[('Reddit',m.REDDIT,20,14),('Instagram',m.IG,23,16)])
def test_cached_audit_direct_vs_mcp(monkeypatch,platform,actor,count,useful):
    """Replay identities and independent labels through both transports. No provider access."""
    import re
    from pathlib import Path
    from decimal import Decimal
    import httpx
    from agentic_providers import ApifyPrepaidSearch
    path=Path(__file__).resolve().parents[1]/'docs/agentic-macrofactor-usefulness-2026-12-12.md'
    records=[dict(url=url,label=label) for url,label in
             re.findall(r'\| \[\d+\]\((https://[^)]+)\) \| ([^|]+?) \|',path.read_text())
             if platform.lower()+'.com/' in url and label!='indexed only']
    assert len(records)==count and sum(r['label']=='useful' for r in records)==useful
    calls=[]
    async def preflight(*args):pass
    async def invoke(headers,name,args):
        calls.append(name)
        if name==m.START:
            assert args['callOptions']['build']==m.BUILDS[actor]
            return {'runId':'hosted'}
        return dict(datasetId='output',offset=args['offset'],totalItemCount=count,
                    items=records[args['offset']:][:args['limit']])
    monkeypatch.setattr(m,'preflight',preflight)
    monkeypatch.setattr(m,'call',invoke)
    def handle(req):
        path=req.url.path
        if path.endswith('/users/me/limits'):
            data=dict(limits=dict(maxMonthlyUsageUsd=5),current=dict(monthlyUsageUsd=0))
        elif path.endswith('/runs'):
            assert req.method=='POST'
            calls.append('direct')
            data=dict(id='direct',defaultDatasetId='output',status='SUCCEEDED',usageTotalUsd=.01)
        elif path.endswith('/actor-runs/hosted'):
            data=dict(id='hosted',defaultDatasetId='output',status='SUCCEEDED',usageTotalUsd=.01)
        elif path.endswith('/items'):
            return httpx.Response(200,json=records)
        else:
            assert path.endswith('/acts/'+actor)
            data={'pricingInfos':[dict(pricingModel='PAY_PER_EVENT',startedAt='2020-01-01T00:00:00Z')]}
        return httpx.Response(200,json={'data':data})
    async def execute(mode):
        monkeypatch.delenv('OUTLOUD_APIFY_TRANSPORT',raising=False) if mode=='mcp' else monkeypatch.setenv('OUTLOUD_APIFY_TRANSPORT',mode)
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as client:
            adapter=ApifyPrepaidSearch(client,'fixture',Decimal('.2'),unfiltered=True)
            payload=(dict(startUrls=[{'url':'https://www.reddit.com/r/fitness/new/'}],includeNSFW=False,
                         aiAnalysis=False,maxPostsCount=count,postedAfter='30 days',crawlCommentsPerPost=False)
                     if platform=='Reddit' else dict(directUrls=['https://www.instagram.com/explore/tags/calorietracking/'],
                         resultsLimit=count,resultsType='posts',onlyPostsNewerThan='90 days',addParentData=True))
            rows,raw,receipt=await adapter.run_dataset(actor,'test',.1,payload,count,platform)
            assert raw==count and adapter.usage()['outstanding_reservations_usd']==0
            return [dict(url=row['url'],label=row['label']) for row in rows]
    assert asyncio.run(execute('direct'))==asyncio.run(execute('mcp'))==records
    assert calls==['direct',m.START]+[m.READ]*((count+9)//10)


def test_browser_cannot_bypass_invitation_or_spend(client,monkeypatch):
    import app
    monkeypatch.setattr(app,'LIVE_SEARCH',True)
    monkeypatch.setattr(app,'LOCAL_TESTING',False)
    monkeypatch.setenv('OUTLOUD_LEGACY_BROWSER_SEARCH','1')
    monkeypatch.delenv('OUTLOUD_RESEARCH_CACHE_ONLY',raising=False)
    monkeypatch.setattr(app,'research_live',lambda *a,**k:pytest.fail('unexpected network research'))
    client.post('/session')
    pid=client.post('/research',json=BRIEF).json()['id']
    assert client.get('/projects/'+pid).status_code==200
    with app.connect() as db:
        assert not db.execute("SELECT 1 FROM limits WHERE key LIKE 'public-search:%'").fetchone()


def test_invitation_limit_deletion_and_expiry(client,monkeypatch):
    import app,previews,time
    now=int(time.time())
    monkeypatch.setenv('OUTLOUD_DESKTOP_APIFY_PREPAID_USD','1')
    monkeypatch.setenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','1000000')
    with app.connect() as db:
        proof=previews.invite(db,'installation-0001',now)
        with pytest.raises(sqlite3.IntegrityError):
            previews.invite(db,'installation-0001',now)
        digest=db.execute('SELECT proof FROM preview_access').fetchone()[0]
        assert digest!=proof
        project=previews.create(db,digest,BRIEF,now)
        with pytest.raises(HTTPException):
            previews.create(db,digest,{**BRIEF,'name':'Different'},now)
        with pytest.raises(HTTPException):
            previews.access(db,digest,now+48*3600)
    h={'x-outloud-preview':proof}
    assert client.delete('/desktop/preview',headers=h).status_code==409
    with app.connect() as db:
        db.execute("UPDATE complimentary_run SET reserved=0")
    assert client.delete('/desktop/preview',headers=h).json()['deleted']
    assert client.get('/desktop/preview',headers=h).status_code==403
    with app.connect() as db:
        assert not db.execute('SELECT id FROM projects WHERE id=?',(project['id'],)).fetchone()
        assert db.execute('SELECT sum(ceiling) FROM preview_access').fetchone()[0]==0


def test_sandbox_requires_loopback_and_disables_paid_execution(monkeypatch):
    from fastapi import Request
    from desktop_access import desktop_identity
    monkeypatch.setenv('OUTLOUD_LICENSE_AUTHORITY','http://127.0.0.1:48734')
    monkeypatch.setenv('OUTLOUD_TEST_LICENSING','1')
    monkeypatch.setenv('OUTLOUD_LOCAL_TESTING','1')
    for flag in ('OUTLOUD_DESKTOP_AGENTIC_LIVE','OUTLOUD_PAID_RESEARCH','OUTLOUD_LIVE_SEARCH','OUTLOUD_SCHEDULES'):
        monkeypatch.delenv(flag,raising=False)
    def make(host):
        return Request({'type':'http','client':(host,3000),'server':('127.0.0.1',48735),
                        'path':'/','headers':[(b'authorization',('Bearer '+TOKEN).encode())]})
    reply(monkeypatch,environment='test')
    assert desktop_identity(make('127.0.0.1')).startswith('desktop-test:')
    with pytest.raises(HTTPException):desktop_identity(make('192.0.2.1'))
    reply(monkeypatch,environment='live')
    with pytest.raises(HTTPException):desktop_identity(make('127.0.0.1'))
    reply(monkeypatch,environment='test')
    monkeypatch.setenv('OUTLOUD_DESKTOP_AGENTIC_LIVE','1')
    with pytest.raises(HTTPException):desktop_identity(make('127.0.0.1'))


def test_downgrade_race_preserves_all_projects(client,monkeypatch):
    import app
    h={'Authorization':'Bearer '+TOKEN}
    anchor=datetime.now(timezone.utc).replace(day=1,hour=0).isoformat()
    def plan(subject='b'*64,cap=1):
        sku='launch' if cap==1 else 'founding'
        reply(monkeypatch,license_subject=subject,plan_id=sku,access_starts_at=anchor,
              catalogue=dict(version='1.2026.20',costs=wallet.COSTS,plans={
                  sku:dict(name=sku,credits=3000,projects=cap,renewal='monthly' if cap==1 else 'none')}))
    plan(cap=3)
    bases=['/desktop/projects/'+client.post('/desktop/research',headers=h,json={**BRIEF,'name':name}).json()['id']
           for name in ('First','Second','Third')]
    choices=dict(intervals={'all':7},timezone='UTC')
    monkeypatch.setenv('OUTLOUD_SCHEDULES','1')
    import schedules
    with app.connect() as db:
        schedules.setup(db)
        schedules.configure(db,bases[0].split('/')[-1],schedules.Schedule(**choices),0)
    plan('c'*64)
    def choose(base):
        return client.post(base+'/activate',headers=h,json={}).status_code
    assert choose(bases[0])==404
    plan()
    assert client.get(bases[0]+'/schedule',headers=h).json()['choices_left']==1
    assert client.post(bases[0]+'/schedule',headers=h,json=choices).status_code==409
    with ThreadPoolExecutor(3) as workers:
        responses=list(workers.map(choose,bases))
    assert sorted(responses)==[200,409,409]
    winner=bases[responses.index(200)]
    assert choose(winner)==200
    with app.connect() as db:
        assert db.execute('SELECT COUNT(*) FROM research_schedule').fetchone()[0]==0
    for base in bases:
        status=client.get(base+'/schedule',headers=h).json()
        assert status['active']==(base==winner) and status['choices_left']==0
        if base!=winner:
            assert client.post(base+'/stream',headers={**h,'X-Outloud-Research-Contract':'1'},json={}).status_code==409
    assert len(client.get('/desktop/projects',headers=h).json())==3
    assert client.get('/desktop/research/usage',headers=h).json()['included']==3000
    assert client.post(winner+'/delete',headers=h,json={'name':('First','Second','Third')[bases.index(winner)]}).status_code==200
    assert choose(bases[responses.index(409)])==200


def test_expired_founder_to_monthly_wallet():
    start=datetime(2025,1,1,tzinfo=timezone.utc)
    end=wallet.anniversary(start,12)
    payment=dict(id='one-pack',amount=1000,state='paid')
    terms=dict(plan_id='founding',access_starts_at=start.isoformat(),access_ends_at=end.isoformat(),
               credits=3000,payments=[payment])
    with sqlite3.connect(':memory:') as db:
        now=int(end.timestamp())-10
        assert wallet.sync(db,'owner',terms,now)['purchased']==1000
        with pytest.raises(HTTPException):
            wallet.sync(db,'owner',terms,now+20)
        monthly=dict(terms,plan_id='launch',access_starts_at=end.isoformat(),
                     access_ends_at=wallet.anniversary(end,1).isoformat())
        for _ in range(2):
            funds=wallet.sync(db,'owner',monthly,now+30)
            assert funds['included']==3000 and funds['purchased']==1000
        assert db.execute("SELECT SUM(amount) FROM credit_entries WHERE kind='grant'").fetchone()[0]==40000


def test_first_project_enrollment_is_idempotent_and_bound(client,monkeypatch):
    del client.headers['origin']
    url='/desktop/preview/register'
    h={'x-outloud-preview':'a'*64}
    body={'installation':'installation-0001'}
    monkeypatch.delenv('OUTLOUD_OPEN_PREVIEWS',raising=False)
    assert client.post(url,headers=h,json=body).status_code==403
    monkeypatch.setenv('OUTLOUD_OPEN_PREVIEWS','1')
    assert client.post(url,headers=dict(h,origin='https://example.org'),json=body).status_code==403
    for _ in range(14):
        assert client.post(url,headers=h,json=body).json()=={'registered':True}
    assert client.post(url,headers=h,json={'installation':'installation-0002'}).status_code==409
    assert client.post(url,headers={'x-outloud-preview':'b'*64},json=body).status_code==409


def test_single_global_preview(client,monkeypatch):
    import app, previews, hashlib, time, json, desktop_research
    monkeypatch.setenv("OUTLOUD_OPEN_PREVIEWS","1")
    monkeypatch.setenv("OUTLOUD_DESKTOP_APIFY_PREPAID_USD","1")
    monkeypatch.setenv("OUTLOUD_PREVIEW_BUDGET_MICROUSD","5000000")
    now=int(time.time())
    path='/desktop/preview/availability'
    with app.connect() as db:
        proofs=[hashlib.sha256(previews.invite(db,'installation-number-'+str(i),now).encode()).hexdigest() for i in range(8)]
    assert all(client.get(path).json()['available'] for _ in range(3))
    def reserve(proof):
        try:
            with app.connect() as db:
                db.execute('BEGIN IMMEDIATE')
                return proof,previews.create(db,proof,BRIEF,now)['id']
        except HTTPException as e:
            assert e.status_code==409
    with ThreadPoolExecutor(8) as pool:
        results=list(filter(None,pool.map(reserve,proofs)))
    assert len(results)==1
    proof,project=results[0]
    assert not client.get(path).json()['available']
    with app.connect() as db:
        db.execute('BEGIN IMMEDIATE')
        assert previews.create(db,proof,BRIEF,now)['id']==project
        assert previews.available(db,now+301)
        other=next(p for p in proofs if p!=proof)
        second=previews.create(db,other,BRIEF,now+302)['id']
        with pytest.raises(HTTPException):
            previews.create(db,proof,BRIEF,now+303)
        db.execute("UPDATE complimentary_run SET consumed=?",(now+304,))
        previews.purge(db,other,now+305)
        assert not previews.available(db,now+999999)


@pytest.mark.parametrize('name,limit,credits',[('founding',3,3000),('launch',1,3000),('growth',3,9000),('scale',None,12000)])
def test_project_slots_by_plan(client,monkeypatch,name,limit,credits):
    plan=dict(name=name,credits=credits,projects=limit,renewal='none' if name=='founding' else 'monthly')
    reply(monkeypatch,plan_id=name,access_starts_at=datetime.now(timezone.utc).replace(day=1,hour=0).isoformat(),
          catalogue=dict(version='1.2026.20',costs=wallet.COSTS,plans={name:plan}))
    headers={'Authorization':'Bearer '+TOKEN}
    for i in range(4):
        body={**BRIEF,'name':f'Product {i}'}
        response=client.post('/desktop/research',headers=headers,json=body)
        assert response.status_code==(409 if limit and i>=limit else 200)
    usage=client.get('/desktop/research/usage',headers=headers).json()
    assert usage['project_limit']==limit and usage['saved_projects']==(limit or 4)
    assert client.post('/desktop/research',headers=headers,json={**BRIEF,'name':'Product 0'}).status_code==200


def test_mcp_accepts_only_unambiguous_json_text():
    from types import SimpleNamespace as Obj
    block=Obj(type='text',text='{"runId":"abc"}')
    result=Obj(isError=False,structuredContent=None,content=[block])
    assert m.tool_reply(result)=={'runId':'abc'}
    result.isError=True
    with pytest.raises(ValueError):
        m.tool_reply(result)
    result.isError=False
    result.content.append(block)
    with pytest.raises(ValueError):
        m.tool_reply(result)


@pytest.mark.parametrize('tool,expected',[(m.START,1),(m.READ,2)])
def test_mcp_transport_retries_only_reads(monkeypatch,tool,expected):
    from contextlib import asynccontextmanager
    from types import SimpleNamespace as Obj
    calls=[]
    async def invoke(name,args):
        calls.append(name)
        if len(calls)==1:
            raise ExceptionGroup('transport',[TimeoutError()])
        return Obj(isError=False,structuredContent={'items':[]})
    @asynccontextmanager
    async def connection(headers):
        yield Obj(call_tool=invoke)
    monkeypatch.setattr(m,'session',connection)
    if tool==m.START:
        with pytest.raises(ExceptionGroup):
            asyncio.run(m.call({},tool,{}))
    else:
        assert asyncio.run(m.call({},tool,{}))=={'items':[]}
    assert calls==[tool]*expected


def test_mcp_read_recovers_at_failed_offset_without_another_start(tmp_path,monkeypatch):
    path=tmp_path/'ledger'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE mcp_requests(run_id TEXT,dataset TEXT,status TEXT,build TEXT,reservation TEXT)')
        db.execute("INSERT INTO mcp_requests VALUES('paid','out','accepted',NULL,'hold')")
    calls=[]
    async def read(headers,name,args):
        assert name==m.READ
        start,size=args['offset'],args['limit']
        calls.append((start,size))
        if start==10 and size>1:
            raise m.ToolRejected('response too large')
        return dict(datasetId='out',offset=start,items=list(range(12))[start:start+size],totalItemCount=12)
    monkeypatch.setattr(m,'call',read)
    run=dict(id='paid',defaultDatasetId='out',status='SUCCEEDED')
    assert asyncio.run(m.items({},path,run,12))==list(range(12))
    assert calls==[(0,10),(10,2),(10,1),(11,1)]


def test_verified_mcp_session_still_checks_every_payload(monkeypatch):
    monkeypatch.setenv('OUTLOUD_APIFY_TRANSPORT','mcp')
    async def unexpected(*args):
        pytest.fail('schema already checked for this session')
    monkeypatch.setattr(m,'preflight',unexpected)
    payload={'startUrls':['https://x.com/example/status/1234']}
    assert asyncio.run(m.route({},m.X,payload,1,.03,32,schema_verified=True))
    with pytest.raises(ValueError):
        asyncio.run(m.route({},m.X,{**payload,'unsafe':True},1,.03,32,schema_verified=True))


def test_mcp_actor_queue_and_read_isolation(monkeypatch):
    from agentic_providers import ApifyPrepaidSearch,ProviderFailure
    import httpx
    from decimal import Decimal

    monkeypatch.setenv('OUTLOUD_APIFY_TRANSPORT','mcp')
    calls=[]
    async def preflight(headers):
        calls.append('schema')
    async def invoke(headers,name,args):
        if name==m.START:
            calls.append('start')
            return {'runId':'run'+str(calls.count('start'))}
        calls.append('read')
        if args['datasetId']=='run1data':
            raise m.ToolRejected('unavailable')
        return dict(datasetId=args['datasetId'],offset=0,totalItemCount=0,items=[])
    async def handler(request):
        path=request.url.path
        if path.endswith('/users/me/limits'):
            data=dict(limits=dict(maxMonthlyUsageUsd=5),current=dict(monthlyUsageUsd=0))
        else:
            rid=path.rsplit('/',1)[-1]
            await asyncio.sleep(.01)
            data=dict(id=rid,status='SUCCEEDED',defaultDatasetId=rid+'data',usageTotalUsd=.01)
        return httpx.Response(200,json={'data':data})
    monkeypatch.setattr(m,'preflight',preflight)
    monkeypatch.setattr(m,'call',invoke)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            native=ApifyPrepaidSearch(client,'fixture',Decimal('1'),unfiltered=True)
            native.slots=asyncio.Semaphore(2)
            native.verified_actor_caps.add(m.TAG)
            async def collect(topic):
                payload=dict(hashtags=[topic],keywordSearch=True,resultsType='reels',resultsLimit=1)
                return await native.run_dataset(m.TAG,'keyword',.10,payload,1,'Instagram',lane='for_you')
            first,second=await asyncio.gather(collect('food stalls'),collect('fruit suppliers'),return_exceptions=True)
            assert isinstance(first,ProviderFailure) and first.status=='mcp_dataset_unavailable'
            assert second[2]['run_id']=='run2'
            assert native.usage()['outstanding_reservations_usd']==0
            assert native.usage()['receipt_cost_usd']==.02
    asyncio.run(run())
    assert calls==['schema','start','read','start','read']


def test_mcp_audited_no_run_requires_full_release_and_no_bound_run(monkeypatch):
    import provider_budget as budget
    path=budget.budget_path()
    reservation=budget.reserve(path,'apify-test',100000)
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE mcp_requests(reservation TEXT,actor TEXT,status TEXT,run_id TEXT)')
        db.execute("INSERT INTO mcp_requests VALUES(?,?,'audit_no_matching_run',NULL)",(reservation,m.TAG))
    with pytest.raises(ValueError):
        m.check_pending(path,m.TAG)
    budget.settle_reservation(reservation,0,'audit_no_matching_run')
    m.check_pending(path,m.TAG)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE mcp_requests SET status='uncertain'")
    with pytest.raises(ValueError):
        m.check_pending(path,m.TAG)
    with sqlite3.connect(path) as db:
        db.execute("UPDATE mcp_requests SET status='audit_no_matching_run',run_id='late'")
    with pytest.raises(ValueError):
        m.check_pending(path,m.TAG)
