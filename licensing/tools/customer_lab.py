"""Loopback only. Restore one verified QA purchase, keep actual test payments and use fixture research."""
import asyncio
import json
import os
from pathlib import Path
import secrets
import sqlite3
import sys
import threading
import time
from types import SimpleNamespace
import httpx
import uvicorn
from fastapi import HTTPException

ROOT=Path(__file__).resolve().parents[1]
HOME=Path.home()/'Library/Application Support/Outloud Sandbox'
os.umask(0o077)
HOME.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(ROOT/'tests'),str(ROOT.parent/'research')]
from release_sandbox import sandbox
import main as m
from test_licensing import Statement

class LocalDB:
    def __init__(self):
        self.db=sqlite3.connect(HOME/'licenses.sqlite',check_same_thread=False)
        self.db.row_factory=sqlite3.Row
        for file in ('schema.sql','inventory.sql','migrations/2026-12-16-release.sql'):
            self.db.executescript((ROOT/file).read_text())

    def separate_fixture(self,sid):
        # Only this local SQLite file has an eleventh place. The QA customer
        # keeps its original license, payment history and subject identifier.
        with self.db as db:
            row=db.execute("SELECT slot FROM release_slots WHERE session_id=? AND issued_at IS NOT NULL",(sid,)).fetchone()
            if not row or row[0]!=1:
                raise RuntimeError("Missing verified QA place")
            schema=db.execute("SELECT sql FROM sqlite_master WHERE name='release_slots'").fetchone()[0]
            if "BETWEEN 1 AND 10" in schema:
                db.execute("BEGIN IMMEDIATE")
                db.execute("CREATE TEMP TABLE saved_slots AS SELECT * FROM release_slots")
                db.execute("DROP TABLE release_slots")
                db.execute(schema.replace("BETWEEN 1 AND 10","BETWEEN 1 AND 11"))
                db.execute("INSERT INTO release_slots SELECT * FROM saved_slots")
                db.execute("DROP TABLE saved_slots")
            db.execute("INSERT OR IGNORE INTO release_slots(slot) VALUES(11)")
            db.execute("CREATE TEMP VIEW public_inventory AS SELECT * FROM release_slots WHERE slot<>1")

    def prepare(self,sql):
        if "count(*)" in sql.lower():
            sql=sql.replace("FROM release_slots WHERE issued_at", "FROM public_inventory WHERE issued_at")
            if "AS remaining FROM release_slots" in sql:
                sql=sql.replace("AS remaining FROM release_slots","AS remaining FROM public_inventory")
        return Statement(self.db,sql)


def config(name):
    return {k:json.loads(v) for k,v in (line.split('=',1) for line in (ROOT/name).read_text().splitlines()
                                      if line.startswith('STRIPE_') and '=' in line)}


def secret(name):
    path=HOME/name
    if not path.exists():
        with path.open('x') as file:
            file.write(secrets.token_hex(32))
    return path.read_text()


def bootstrap(env):
    db=env.DB.db
    row=db.execute('SELECT session_id FROM licenses JOIN release_slots USING(session_id) WHERE livemode=0 AND slot=1').fetchone()
    if not row:
        client=sandbox()
        sessions=client.get('checkout/sessions',params={'limit':100}).raise_for_status().json()['data']
        session=next(s for s in sessions if s.get('livemode') is False and s['payment_status']=='paid'
                     and s['metadata'].get('outloud_offer')==m.OFFER and s['metadata'].get('terms_version')==m.VERSION
                     and s['customer_details']['email']=='outloud-qa@example.com')
        sid=session['id']
        pi=client.get('payment_intents/'+session['payment_intent']+'?expand[]=latest_charge').raise_for_status().json()
        if pi['livemode'] or pi['status']!='succeeded' or pi['latest_charge']['amount_refunded'] or pi['latest_charge']['disputed']:
            raise RuntimeError('QA payment needs review')
        client.close()
        claim=session['client_reference_id']
        db.execute('INSERT OR IGNORE INTO checkout_claims VALUES(?,?,0)',(claim,sid))
        db.execute('UPDATE release_slots SET claim_hash=?,session_id=?,price_id=?,terms=? WHERE slot=1',
                   (claim,sid,env.STRIPE_FOUNDING_PRICE,m.VERSION))
        db.commit()
        asyncio.run(m.fulfill(m.DB(env.DB),env,session))
    else:
        sid=row[0]
    env.DB.separate_fixture(sid)
    (HOME/'Founding License.txt').write_text(m.key_for(sid,env.LICENSE_ISSUER_V1)+'\n')


async def fixture(data,metadata,model,deadline,update,lanes=None):
    from desktop_research import MILESTONES,SECTIONS
    await asyncio.sleep(1)
    delivery=dict(version=1,sections={},publications={},competitors={})
    for lane in lanes or SECTIONS:
        ids=[]
        for n in range(16):
            ident=str(900000000000000000+100*list(SECTIONS).index(lane)+n)
            ids.append(ident)
            membership=dict(retrieval_status='verified_original',ranking=dict(score=.9,reason='Sandbox fixture'))
            if lane=='competitors':
                membership['attribution']=[dict(competitor_id='fixture',publisher_role='founder',
                    attribution_evidence=['https://example.com/fixture'])]
                delivery['competitors']['fixture']=dict(id='fixture',title='Example Studio')
            delivery['publications'][ident]=dict(id=ident,url='https://x.com/example/status/'+ident,
                platform='X',indexed=None,sections={lane:membership},
                original=dict(kind='Post',title=f"Sandbox · {lane.replace('_',' ').title()} {n+1}",
                    summary='Controlled test record for '+data['name']+' · '+time.strftime('%H:%M:%S UTC',time.gmtime()),
                    author='Example Studio',metrics=dict(likes=20+n)))
        delivery['sections'][lane]=dict(status='finished',publication_ids=ids)
    update(dict.fromkeys(MILESTONES,'complete'),delivery,'complete')


def run():
    for key in list(os.environ):
        if key.startswith(('OUTLOUD_','APIFY_','EXA_','OPENROUTER_','GEMINI_','STRIPE_')):
            del os.environ[key]
    authority='http://127.0.0.1:48734'
    os.environ.update(OUTLOUD_LOCAL_TESTING='1',OUTLOUD_TEST_LICENSING='1',OUTLOUD_OPEN_PREVIEWS='1',
                      OUTLOUD_DESKTOP_APIFY_PREPAID_USD='0.01',OUTLOUD_PREVIEW_BUDGET_MICROUSD='100000',TRIAL_DB=str(HOME/'research.sqlite'),
                      OUTLOUD_LICENSE_AUTHORITY=authority,OUTLOUD_RESEARCH_CACHE_ONLY='1')
    import app,desktop_research,schedules
    prices=config('.dev.vars.release-test')
    key=config('.dev.vars')['STRIPE_SECRET_KEY']
    if not key.startswith(('sk_test_','rk_test_')):
        raise RuntimeError('Test credentials required')
    env=SimpleNamespace(DB=LocalDB(),PAYMENT_MODE='test',LICENSE_ISSUER_V1=secret('issuer'),
                        STRIPE_SECRET_KEY=key,OUTLOUD_SANDBOX_BILLING='1',SITE_URL=authority,
                        LEGACY_SITE_URL='http://127.0.0.1:4321',OUTLOUD_SANDBOX_CHECKOUT='1',GATEWAY_SECRET=secrets.token_hex(32),
                        RESEARCH_SERVICE_SECRET=secret('service'),**prices)
    m.api.state.env=env
    bootstrap(env)
    from fastapi.responses import HTMLResponse
    @m.api.get('/lab-ready')
    def readiness():return {'sandbox':True}

    @m.api.get('/faqs/')
    @m.api.get('/')
    def returned():
        return HTMLResponse('<title>Outloud sandbox</title><main style="font:18px system-ui;margin:12%"><h1>Outloud · Test mode</h1>Return to Billing in Outloud to verify the payment or resume checkout.</main>')

    from fastapi.responses import RedirectResponse, Response
    from fastapi.staticfiles import StaticFiles
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from fastapi import FastAPI, Request
    for api in (m.api,app.app):
        api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])

    @m.api.get('/billing/return/')
    def credit_return(cancelled:bool=False):
        return RedirectResponse(env.LEGACY_SITE_URL+'/billing/return/'+('?cancelled=1' if cancelled else ''))

    @m.api.get('/buy')
    def buy():
        return RedirectResponse(env.LEGACY_SITE_URL+'/checkout/#mac')

    site=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    site.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1"])

    @site.api_route('/api/purchase/{action}',methods=['GET','POST'])
    async def proxy(action:str,request:Request):
        if action not in ('availability','pricing','start','license','cancel'):
            raise HTTPException(404)
        if request.method=='POST' and request.headers.get('origin')!=env.LEGACY_SITE_URL:
            raise HTTPException(403)
        # Local HTTP cannot use production __Host- cookies. Only bridge QA claims.
        headers={'x-outloud-gateway':env.GATEWAY_SECRET,'origin':env.LEGACY_SITE_URL,
                 'content-type':'application/json'}
        if 'x-outloud-return' in request.headers:
            headers['x-outloud-return']=request.headers['x-outloud-return']
        cookies={name:request.cookies['qa-'+name[7:]] for name in (m.COOKIE,'__Host-outloud-delivery')
                 if 'qa-'+name[7:] in request.cookies}
        async with httpx.AsyncClient(trust_env=False,timeout=30,cookies=cookies) as client:
            result=await client.request(request.method,authority+'/api/purchase/'+action,
                params=request.query_params,headers=headers,content=await request.body())
        response=Response(result.content,result.status_code,media_type='application/json',
                          headers={'Cache-Control':'no-store'})
        for cookie in result.headers.get_list('set-cookie'):
            if cookie.startswith('__Host-outloud-'):
                response.headers.append('set-cookie',cookie.replace('__Host-','qa-',1).replace('; Secure',''))
        return response

    servers=[(m.api,48734),(app.app,48735)]
    if (HOME/'site/index.html').exists():
        site.mount('/',StaticFiles(directory=HOME/'site',html=True))
        servers.append((site,4321))

    def authorize(owner):
        if not owner.startswith('desktop-test:'):
            raise HTTPException(403,'Sandbox account required.')
        result=httpx.post(authority+'/internal/research/access',json={'subject':owner.split(':')[1]},
                          headers={'Authorization':'Bearer '+env.RESEARCH_SERVICE_SECRET},trust_env=False)
        if result.status_code!=200 or result.json()['environment']!='test':
            raise HTTPException(403,'Check your test license.')
        info=result.json()
        return dict(info['catalogue']['plans'][info['plan_id']],plan_id=info['plan_id'],
                    access_starts_at=info['access_starts_at'],access_ends_at=info['access_ends_at'],payments=info['payments'])

    desktop_research.run_engine=fixture
    schedules.fixture_authority=authorize
    for api,port in servers:
        server=uvicorn.Server(uvicorn.Config(api,host='127.0.0.1',port=port,proxy_headers=False,access_log=False,log_level='warning'))
        threading.Thread(target=server.run,daemon=True).start()
        for _ in range(120):
            if server.started:break
            time.sleep(.05)
        else:raise RuntimeError('Local port unavailable')
    print('Sandbox ready. License in',HOME,flush=True)
    while True:
        schedules.tick()
        time.sleep(10)


if __name__=='__main__':
    if sys.argv[1:]==['--due']:
        with sqlite3.connect(HOME/'research.sqlite') as db:
            db.execute('UPDATE research_schedule SET due=? WHERE project NOT IN (SELECT project FROM paused_schedules)',(int(time.time()),))
    else:
        run()
