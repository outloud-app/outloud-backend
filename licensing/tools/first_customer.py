"""Disposable, loopback-only fixture for recording the real Mac application."""
import asyncio
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import uuid
import uvicorn
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'tests'), str(ROOT.parent/'research')]


def run(folder):
    for name in list(os.environ):
        if name.startswith(('OUTLOUD_', 'STRIPE_', 'APIFY_', 'OPENROUTER_', 'EXA_', 'GEMINI_')):
            del os.environ[name]
    os.environ.update(TRIAL_DB=str(folder/'research.sqlite'), OUTLOUD_BUDGET_DB=str(folder/'budget.sqlite'),
        OUTLOUD_LOCAL_TESTING='1', OUTLOUD_TEST_LICENSING='1', OUTLOUD_OPEN_PREVIEWS='1',
        OUTLOUD_LICENSE_AUTHORITY='http://127.0.0.1:48734', OUTLOUD_DESKTOP_APIFY_PREPAID_USD='0.01',
        OUTLOUD_PREVIEW_BUDGET_MICROUSD='10000', OUTLOUD_RESEARCH_CACHE_ONLY='1')
    from test_licensing import Binding, m
    import app, desktop_research, desktop_access
    from customer_lab import fixture
    env = SimpleNamespace(DB=Binding(), PAYMENT_MODE='test', LICENSE_ISSUER_V1=secrets.token_hex(32),
                          STRIPE_SECRET_KEY='sk_test_fixture')
    m.api.state.env = env
    db = env.DB.db
    db.executescript((ROOT/'migrations/2026-12-16-release.sql').read_text())
    sid = 'cs_test_'+secrets.token_hex(12)
    now = int(time.time())
    key = m.key_for(sid,env.LICENSE_ISSUER_V1)
    db.execute("UPDATE release_slots SET session_id=?,customer='cus_fixture' WHERE slot=1",(sid,))
    db.execute("INSERT INTO licenses VALUES(?,?,?,NULL,'active',?,0,?,?)",
               (sid,m.digest(key),'qa@example.com',m.iso(now),m.iso(now),m.year_after(m.iso(now))))
    for state in (('paid','expired') if '--receipts' in sys.argv else ()):
        operation=str(uuid.uuid4()).upper()
        (folder/state).write_text(operation)
        db.execute("""INSERT INTO billing_orders
            (id,owner_session,plan,price,pence,terms,accepted,customer,environment,session,state,payment)
            VALUES(?,?,'topup','price_fixture',1000,?,?,'cus_fixture','test',?,?,?)""",
            (m.digest(sid+':'+operation),sid,m.VERSION,now,'cs_test_'+state,state,
             'pi_fixture' if state=='paid' else None))
    db.commit()
    def check(url,json,**kwargs):
        assert url=='http://127.0.0.1:48734/v1/licenses/check'
        return TestClient(m.api).post('/v1/licenses/check',json=json)
    desktop_access.httpx = SimpleNamespace(post=check, HTTPError=Exception)
    async def simulate(data, metadata, model, deadline, update, lanes=None):
        print("Local research fixture started",flush=True)
        await asyncio.sleep(2)
        progress=dict.fromkeys(desktop_research.MILESTONES,'pending')
        progress.update(product='complete', audience='complete')
        update(progress)
        await asyncio.sleep(2)
        return await fixture(data, metadata, model, deadline, update, lanes)
    desktop_research.run_engine=simulate
    (folder/'key').write_text(key)
    print('Disposable fixture directory',folder,flush=True)
    threading.Thread(target=uvicorn.run,args=(m.api,),kwargs=dict(host='127.0.0.1',port=48744,proxy_headers=False),daemon=True).start()
    uvicorn.run(app.app,host='127.0.0.1',port=48745,proxy_headers=False)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
