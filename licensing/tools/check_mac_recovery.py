"""Signed, local Debug Mac check using private disposable databases and fixture results."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import uuid
import uvicorn

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tests'),str(ROOT.parent/'research')]


def run(binary,tmp):
    for name in ('APIFY_TOKEN','OPENROUTER_API_KEY','GEMINI_API_KEY','OUTLOUD_LOCAL_DESKTOP',
                 'OUTLOUD_PAID_RESEARCH','OUTLOUD_SCHEDULES','OUTLOUD_LIVE_SEARCH','OUTLOUD_DESKTOP_AGENTIC_LIVE'):
        os.environ.pop(name,None)
    os.environ.update(TRIAL_DB=str(tmp/'research.sqlite'),OUTLOUD_BUDGET_DB=str(tmp/'provider.sqlite'),
                      OUTLOUD_LOCAL_TESTING='1',OUTLOUD_TEST_LICENSING='1',
                      OUTLOUD_LICENSE_AUTHORITY='http://127.0.0.1:48734',
                      OUTLOUD_DESKTOP_APIFY_PREPAID_USD='0.01',OUTLOUD_PREVIEW_BUDGET_MICROUSD='10000')
    from test_licensing import Binding,m
    import app,desktop_research,previews
    from test_desktop_access import BRIEF
    env=SimpleNamespace(DB=Binding(),PAYMENT_MODE='test',LICENSE_ISSUER_V1=secrets.token_hex(32),
                        STRIPE_SECRET_KEY='sk_test_fixture')
    m.api.state.env=env
    db=env.DB.db
    db.executescript((ROOT/'migrations/2026-12-16-release.sql').read_text())
    sid='cs_test_'+uuid.uuid4().hex
    now=int(time.time())
    key=m.key_for(sid,env.LICENSE_ISSUER_V1)
    db.execute("UPDATE release_slots SET session_id=? WHERE slot=1",(sid,))
    db.execute("INSERT INTO licenses VALUES(?,?,?,NULL,'active',?,0,?,?)",
               (sid,m.digest(key),'qa@example.com',m.iso(now),m.iso(now),m.year_after(m.iso(now))))
    db.commit()
    draft=str(uuid.uuid4())
    with app.connect() as research:
        desktop_research.table(research)
        proof=previews.invite(research,draft,now)
        project=previews.create(research,m.digest(proof),{**BRIEF,'name':'QA preview'},now)
        publications={str(i):dict(url=f'https://x.com/example/status/{i}',original={'author':'example'},
            sections={'conversations':{'ranking':{'score':.9}}}) for i in range(15)}
        delivery=dict(publications=publications,sections={'conversations':dict(status='finished',publication_ids=list(publications))})
        research.execute("INSERT INTO desktop_research_jobs VALUES(?,?,?,'partial',1,'{}','fixture',?,NULL,NULL)",
                         (project['id'],'preview',now,json.dumps(delivery)))
    services=[]
    try:
        for api,port in [(m.api,48734),(app.app,48735)]:
            server=uvicorn.Server(uvicorn.Config(api,host='127.0.0.1',port=port,proxy_headers=False,access_log=False,log_level='warning'))
            threading.Thread(target=server.run,daemon=True).start()
            services.append(server)
            for _ in range(100):
                if server.started:break
                time.sleep(.05)
            else:raise RuntimeError('Cannot start isolated test service')
        for phase in ['activate','recover']:
            settings={k:v for k,v in os.environ.items() if k in ('PATH','HOME','USER','LOGNAME','TMPDIR','LANG')}
            settings.update(OUTLOUD_QA_MODE='1',OUTLOUD_RELEASE_CHECK=phase,OUTLOUD_TEST_LICENSING='1',
                            OUTLOUD_LICENSE_API_URL='http://127.0.0.1:48734',
                            OUTLOUD_RESEARCH_API_URL='http://127.0.0.1:48735',OUTLOUD_QA_DRAFT=draft)
            if phase=='activate':settings.update(OUTLOUD_QA_KEY=key,OUTLOUD_QA_PROOF=proof)
            result=subprocess.run([binary],env=settings,text=True,capture_output=True,timeout=45)
            lines=[l for l in result.stdout.splitlines() if 'release check' in l]
            print(phase,result.returncode,lines,flush=True)
            if result.returncode or 'PASS release check '+phase not in lines:raise RuntimeError('Mac check failed')
            with app.connect() as research:
                if research.execute("SELECT COUNT(*) FROM credit_entries WHERE kind='settle'").fetchone()[0]!=0:
                    raise RuntimeError('Complimentary unlock charged credits')
                research.execute('UPDATE preview_access SET expires=?',(now-1,))
        if db.execute("SELECT count(*) FROM activations").fetchone()[0]:raise RuntimeError('Revocation failed')
    finally:
        for service in services:service.should_exit=True


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('binary',type=Path)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:run(args.binary,Path(folder))
