"""Durable candidate inbox. Queueing is local; evaluation is explicitly opt-in.

The provider's reservation ledger still authorizes every request. No watch loop
enables paid evaluation implicitly, and unavailable decisions never publish.
"""
import json
import os
import time
import uuid
from research_retrieval import connect,model_key
from research_providers import cached_evaluations,evaluation_key,evaluation_product,evaluate
from collect_public import stored_project

LEASE_SECONDS=300


def setup(db):
    db.execute('''CREATE TABLE IF NOT EXISTS evaluation_jobs(
      key TEXT PRIMARY KEY,product_key TEXT NOT NULL,url TEXT NOT NULL,
      project TEXT NOT NULL,source TEXT NOT NULL,state TEXT NOT NULL,
      created REAL NOT NULL,next_due REAL NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,
      error_type TEXT,lease TEXT,lease_until REAL NOT NULL DEFAULT 0,completed REAL)''')
    db.execute('CREATE INDEX IF NOT EXISTS evaluation_due ON evaluation_jobs(state,next_due)')


def bounded(value,maximum,label):
    if isinstance(value,bool) or not isinstance(value,int) or not 1<=value<=maximum:
        raise ValueError(label)


def enqueue(project,sources,limit=90,now=None,*,retry_at=0):
    """Canonical originals only. Drop supplied verdicts, then check exact cache keys."""
    from live_discovery import post_identity,publication,merge_candidates,balanced_candidates
    bounded(limit,100,'Queue one to one hundred candidates per product.')
    now=time.time() if now is None else now
    candidates=[]
    for item in sources:
        identity=post_identity(item.get('url',''))
        if not identity or identity[0]!=item.get('platform'):continue
        if not all(isinstance(item.get(k),str) and item[k].strip() for k in ('id','title')):continue
        _,age=publication(item.get('published_at'))
        if age is not None and not -2<=age<=365:continue
        record={k:v for k,v in item.items() if k not in ('evaluation','semantic_verified','intent','match_reason','match_level','retrieval_score')}
        record['url']=identity[1]
        candidates.append(record)
    candidates=merge_candidates(candidates)
    checked=cached_evaluations(project,candidates)
    cached={s['url'] for s in checked}
    candidates=balanced_candidates(project,[s for s in candidates if s['url'] not in cached],limit=limit)
    model=os.environ.get('OUTLOUD_GEMINI_MODEL','gemini-3.5-flash-lite')
    product=model_key(project);inserted=0
    with connect() as db:
        setup(db)
        product_context=evaluation_product(project,db)
        for source in checked:
            db.execute("UPDATE evaluation_jobs SET state='complete',completed=?,error_type=NULL WHERE key=? AND lease_until<=?",
                       (now,evaluation_key(project,source,model,product=product_context),now))
        for source in candidates:
            key=evaluation_key(project,source,model,product=product_context)
            # A revised post/brief/policy needs its own decision. Pending obsolete
            # text must not compete with that revision for a worker slot.
            db.execute("UPDATE evaluation_jobs SET state='superseded',lease=NULL,lease_until=0 WHERE product_key=? AND url=? AND key!=? AND state IN ('pending','retry')",
                       (product,source['url'],key))
            inserted+=db.execute('INSERT OR IGNORE INTO evaluation_jobs(key,product_key,url,project,source,state,created,next_due,completed) VALUES(?,?,?,?,?,?,?,?,?)',
                (key,product,source['url'],json.dumps(project.model_dump()),json.dumps(source),'pending',now,max(now,retry_at),None)).rowcount
    return {'queued':inserted,'candidates':len(candidates),'cached':len(cached),'provider_calls':0}


def enqueue_subscriptions(limit=20):
    """Queue one market-scoped semantic review per original, without provider calls."""
    from research_retrieval import market_project, market_sources
    from collect_public import migrate_subscriptions
    bounded(limit,100,'Inspect at most one hundred subscribed markets.')
    migrate_subscriptions()
    with connect() as db:
        rows=db.execute('SELECT key,project,market_project FROM collection_subscriptions ORDER BY updated,key LIMIT ?', (limit,)).fetchall()
    queued=0
    for key,raw,scope in rows:
        project=stored_project(scope) if scope else market_project(stored_project(raw))
        queued+=enqueue(project,market_sources(key))['queued']
        with connect() as db:
            db.execute('UPDATE collection_subscriptions SET updated=? WHERE key=?',(time.time(),key))
    return {'markets':len(rows),'queued':queued,'provider_calls':0}


def status(now=None):
    now=time.time() if now is None else now
    with connect() as db:
        setup(db)
        counts=dict(db.execute('SELECT state,COUNT(*) FROM evaluation_jobs GROUP BY state').fetchall())
        due=db.execute("SELECT COUNT(*) FROM evaluation_jobs WHERE (state IN ('pending','retry') AND next_due<=?) OR (state='running' AND lease_until<=?)",(now,now)).fetchone()[0]
        errors=dict(db.execute('SELECT error_type,COUNT(*) FROM evaluation_jobs WHERE error_type IS NOT NULL GROUP BY error_type').fetchall())
    return {'states':counts,'due':due,'errors':errors,'provider_calls':0,
            'execution_enabled':os.environ.get('OUTLOUD_EVALUATION_WORKER_ALLOWED')=='1',
            'note':'Queued candidates are not accepted recommendations.'}


def claim(limit,now,*,only_product=None,preferred_lanes=()):
    bounded(limit,4,'Evaluate one to four candidates per tick.')
    model=os.environ.get('OUTLOUD_GEMINI_MODEL','gemini-3.5-flash-lite')
    tasks=[];product=None;identifiers=set();contexts={}
    with connect() as db:
        setup(db);db.execute('BEGIN IMMEDIATE')
        rows=db.execute("SELECT key,product_key,project,source FROM evaluation_jobs WHERE ((state IN ('pending','retry') AND next_due<=?) OR (state='running' AND lease_until<=?)) AND (? IS NULL OR product_key=?) ORDER BY next_due,created,key LIMIT 500",(now,now,only_product,only_product)).fetchall()
        if only_product and preferred_lanes:
            from research_providers import evaluation_lane
            ranking={lane:index for index,lane in enumerate(preferred_lanes)}
            rows.sort(key=lambda row:ranking.get(evaluation_lane(json.loads(row[3])),len(ranking)))
        for key,product_key,raw,source_json in rows:
            if product is not None and product_key!=product:continue
            project=stored_project(raw);source=json.loads(source_json)
            if product_key not in contexts:
                contexts[product_key]=evaluation_product(project,db)
            if evaluation_key(project,source,model,product=contexts[product_key])!=key:
                db.execute("UPDATE evaluation_jobs SET state='superseded',lease=NULL,lease_until=0 WHERE key=?",(key,))
                continue
            if source['id'] in identifiers:continue
            product=product_key;identifiers.add(source['id']);lease=uuid.uuid4().hex
            db.execute("UPDATE evaluation_jobs SET state='running',lease=?,lease_until=?,attempts=attempts+1 WHERE key=?",(lease,now+LEASE_SECONDS,key))
            tasks.append({'key':key,'project':project,'source':source,'lease':lease})
            if len(tasks)>=limit:break
    return tasks


def run_once(limit=4,evaluator=None,now=None,*,only_product=None,preferred_lanes=()):
    """An explicit switch plus provider budget authorization precede paid work."""
    bounded(limit,4,'Evaluate one to four candidates per tick.')
    if os.environ.get('OUTLOUD_EVALUATION_WORKER_ALLOWED')!='1':
        return {'state':'disabled','evaluated':0,'completed':0,'failed':0,'provider_calls':0}
    fixed=now is not None;now=time.time() if now is None else now
    tasks=claim(limit,now,only_product=only_product,preferred_lanes=preferred_lanes)
    if not tasks:return {'state':'idle','evaluated':0,'completed':0,'failed':0,'provider_calls':0}
    results={};error=None;retry_at=0
    try:
        # evaluate() rechecks its exact cache, reserves each model batch, and
        # persists validated decisions. It also reports partial batch failures.
        from provider_budget import market_budget, project_market
        project = tasks[0]['project']
        with market_budget(project_market(project)):
            sources=[task['source'] for task in tasks]
            results=evaluator(project,sources) if evaluator else evaluate(project,sources,queue_missing=False)
    except Exception as failure:
        error=type(failure).__name__
        failures=getattr(failure,'failure_reasons',[])
        retry_at=getattr(failure,'retry_at',0)
    else:
        failures=getattr(results,'failure_reasons',[])
    retry_at=max(retry_at,max((entry.get('retry_at',0) for entry in failures),default=0))
    transient={'ConnectError','ReadError','ConnectTimeout','ReadTimeout','PoolTimeout','WriteTimeout','IncompleteVerdicts'}
    quick_retry=(error in transient or any(entry['type'] in transient or (entry.get('status') or 0)>=500 for entry in failures))
    budget_blocked=any('BudgetExceeded' in kind for kind in [*(entry['type'] for entry in failures),error or ''])
    completed=0;failed=0;finished=now if fixed else time.time()
    completed_sources=[]
    with connect() as db:
        for task in tasks:
            success=task['source']['id'] in results
            reason=None if success else error or 'DecisionUnavailable'
            row=db.execute('SELECT attempts FROM evaluation_jobs WHERE key=?',(task['key'],)).fetchone()
            attempts=row[0]
            base=20 if quick_retry and not budget_blocked and attempts<4 else 3600
            delay=max(1,retry_at-finished) if retry_at else min(86400,base*2**min(attempts-1,5))
            changed=db.execute('''UPDATE evaluation_jobs SET state=?,error_type=?,next_due=?,completed=?,lease=NULL,lease_until=0
              WHERE key=? AND lease=?''',('complete' if success else 'retry',reason,finished+delay,finished if success else None,task['key'],task['lease'])).rowcount
            if changed:
                if success:
                    completed+=1
                    completed_sources.append(task['source'])
                else:failed+=1
    return {'state':'processed','evaluated':len(tasks),'completed':completed,'failed':failed,
            'errors':{error or 'DecisionUnavailable':failed} if failed else {},
            **({'completed_sources': completed_sources} if only_product else {})}

def retry_project(project,seconds,*,preferred_lanes=()):
    """One foreground verification drain, restricted to the current project."""
    product=model_key(project)
    deadline=time.time()+seconds
    recovered=[]
    while time.time()<deadline:
        outcome=run_once(only_product=product,preferred_lanes=preferred_lanes)
        recovered.extend(outcome.get('completed_sources',[]))
        if outcome['state']=='disabled':
            break
        if outcome['state']=='idle':
            with connect() as db:
                due=db.execute("SELECT MIN(next_due) FROM evaluation_jobs WHERE product_key=? AND state IN ('pending','retry')",
                               (product,)).fetchone()[0]
            if due is None or due>=deadline:break
            time.sleep(min(1,max(0,due-time.time())))
    return cached_evaluations(project,recovered) if recovered else []
