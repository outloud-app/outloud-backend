"""Opt-in bounded collection with durable per-product/network schedules.
Collection stores candidates only: successful collection is NOT qualified research.
--status and --dry-run make no provider calls. --watch must be started explicitly.
"""
import argparse
import json
import os
import re
import sqlite3
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from research_retrieval import connect,cached_model,market_key,market_project,remember_market_sources,MARKET_PREFIX
from research_providers import remember_public_sources
from live_discovery import call_search, parse_results, fresh_query

CADENCE={'conversations':86400,'for_you':259200,'competitors':259200}
NETWORKS={'conversations':('Reddit','X'),'for_you':('Instagram','TikTok'),
          'competitors':('Instagram','TikTok','Reddit','X')}
LEASE_SECONDS=120


def stored_project(raw):
    """Internal publisher context is longer than the public 1200-character brief."""
    from app import Project
    data=json.loads(raw)
    description=data.get('description')
    if not isinstance(description,str) or len(description)>10000:
        raise ValueError('Invalid stored research context.')
    project=Project(**{**data,'description':description[:1200]})
    return project.model_copy(update={'description':description})


def setup(db):
    db.execute('CREATE TABLE IF NOT EXISTS collection_subscriptions(key TEXT PRIMARY KEY,project TEXT,cursor INTEGER DEFAULT 0,updated REAL DEFAULT 0)')
    if 'market_project' not in {row[1] for row in db.execute('PRAGMA table_info(collection_subscriptions)')}:
        try:
            db.execute('ALTER TABLE collection_subscriptions ADD COLUMN market_project TEXT')
        except sqlite3.OperationalError as error:
            if 'duplicate column' not in str(error):raise
    db.execute("""CREATE TABLE IF NOT EXISTS collection_checks(
      key TEXT,lane TEXT,platform TEXT,cursor INTEGER NOT NULL DEFAULT 0,
      next_due REAL NOT NULL DEFAULT 0,last_attempt REAL,last_success REAL,
      failures INTEGER NOT NULL DEFAULT 0,error_type TEXT,collected INTEGER NOT NULL DEFAULT 0,
      lease TEXT,lease_until REAL NOT NULL DEFAULT 0,PRIMARY KEY(key,lane,platform))""")


def subscribe(project):
    model=cached_model(project) or {}
    key=market_key(project,model)
    scope=json.dumps(market_project(project,model).model_dump())
    with connect() as db:
        setup(db)
        db.execute('INSERT OR IGNORE INTO collection_subscriptions(key,project,market_project) VALUES(?,?,?)',
                   (key,json.dumps(project.model_dump()),scope))
        db.execute('UPDATE collection_subscriptions SET market_project=? WHERE key=? AND market_project IS NULL',
                   (scope,key))
        for lane,platforms in NETWORKS.items():
            for platform in platforms:
                db.execute('INSERT OR IGNORE INTO collection_checks(key,lane,platform) VALUES(?,?,?)',(key,lane,platform))
    return key


def migrate_subscriptions():
    with connect() as db:
        setup(db)
        rows=db.execute('SELECT key,project FROM collection_subscriptions WHERE key NOT LIKE ? ORDER BY key',
                        (MARKET_PREFIX+'%',)).fetchall()
    for old_key,raw in rows:
        project=stored_project(raw)
        key=market_key(project)
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT OR IGNORE INTO collection_subscriptions(key,project) VALUES(?,?)',(key,raw))
            db.execute("""INSERT OR IGNORE INTO collection_checks SELECT ?,lane,platform,cursor,next_due,
                last_attempt,last_success,failures,error_type,collected,lease,lease_until
                FROM collection_checks WHERE key=?""",(key,old_key))
            db.execute('DELETE FROM collection_checks WHERE key=?',(old_key,))
            db.execute('DELETE FROM collection_subscriptions WHERE key=?',(old_key,))
        subscribe(project)


GENERIC_QUERY_WORDS={'mac','macos','ios','android','windows','mobile','desktop','native','apple','productivity',
                     'application','applications','app','apps','software','platform','platforms','tools','tool',
                     'tips','best','help','ideas','management','solution','solutions','recommendations','workflow','workflows'}


def problem_query(phrase):
    from product_profile import terms
    return isinstance(phrase,str) and bool(terms(phrase)-GENERIC_QUERY_WORDS)


def query_key(query):
    return ' '.join(re.sub(r'\b(?:site|after|before):\S+','',query,flags=re.I).casefold().split())


def rank_queries(key,lane,platform,queries):
    if not queries:return []
    lane='discover' if lane=='for_you' else lane
    with connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='market_query_yield'").fetchone():return queries
        history={query:(runs,accepted) for query,runs,accepted in db.execute(
            'SELECT query,runs,accepted FROM market_query_yield WHERE market_key=? AND lane=? AND platform=?',
            (key,lane,platform))}
    def score(query):
        runs,accepted=history.get(query_key(query),(0,0))
        return accepted/runs if runs else .25
    return sorted([query for query in queries if history.get(query_key(query),(0,0))[0]<3 or score(query)>=.25],
                  key=score,reverse=True)


def record_query_yield(key,collections,checked,selected):
    checked_ids={row['id'] for row in checked}
    accepted={lane:{row['id'] for row in selected if row['intent']==lane}
              for lane in ('discover','competitors','conversations')}
    rows={}
    for item in collections:
        query=item.get('query')
        ids=set(item.get('source_ids',[]))
        lane=item['lane']
        if (not query or lane not in accepted or item['status']!='completed'
                or (not ids and item['returned']) or (ids and not ids<=checked_ids)):
            continue
        rows[(key,lane,item['platform'],query_key(query))]=len(ids&accepted[lane])
    if not rows:return
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS market_query_yield(
            market_key TEXT,lane TEXT,platform TEXT,query TEXT,runs INTEGER,accepted INTEGER,
            PRIMARY KEY(market_key,lane,platform,query))""")
        db.executemany("""INSERT INTO market_query_yield VALUES(?,?,?,?,1,?) ON CONFLICT DO UPDATE SET
            runs=runs+1,accepted=accepted+excluded.accepted""", [(*identity,count) for identity,count in rows.items()])


def plan_queries(project,model,lane,platform,include_feeds=True):
    domains={'Reddit':'reddit.com','X':'x.com','Instagram':'instagram.com','TikTok':'tiktok.com'}
    phrases=model.get(lane,[])
    queries=[]
    if lane=='conversations' and platform=='Reddit' and include_feeds:
        queries.extend('community-feed:'+s for s in model.get('subreddits',[])[:30])
    for index,phrase in enumerate(phrases):
        if not problem_query(phrase):continue
        known=project.competitors
        competitor=known[index]+' ' if lane=='competitors' and index<len(known) else ''
        queries.append('site:'+domains[platform]+' '+competitor+phrase)
    for topic in model.get('adjacent_topics',[])[:8]:
        if problem_query(topic):
            focus=topic.strip()[:100]
            if lane!='for_you':
                from research_retrieval import market_cluster
                focus=market_cluster(project,model)+' '+focus
            queries.append('site:'+domains[platform]+' '+focus)
    return rank_queries(market_key(project,model),lane,platform,list(dict.fromkeys(queries)))


def status(now=None):
    now=time.time() if now is None else now
    migrate_subscriptions()
    with connect() as db:
        rows=db.execute('SELECT key,lane,platform,next_due,last_attempt,last_success,failures,error_type,collected,lease_until FROM collection_checks ORDER BY key,lane,platform').fetchall()
    checks=[]
    for key,lane,platform,due,attempt,success,failures,error,count,lease_until in rows:
        state='running' if lease_until>now else 'retry_wait' if failures and due>now else 'due' if due<=now else 'scheduled'
        checks.append(dict(market_key=key,lane=lane,platform=platform,state=state,next_due=due,
          last_attempt=attempt,last_success=success,error_type=error,consecutive_failures=failures,
          last_collected=count,overdue=success is None or now-success>CADENCE[lane]))
    return {'checks':checks,'due':sum(c['state']=='due' for c in checks),
            'overdue':sum(c['overdue'] for c in checks),'note':'Collection health only; counts are candidates, not accepted matches.'}


def claim(max_queries,now,include_feeds,native=False):
    migrate_subscriptions()
    tasks=[]
    with connect() as db:
        rows=db.execute("""SELECT c.key,s.project,s.market_project,c.lane,c.platform,c.cursor,c.failures
          FROM collection_checks c JOIN collection_subscriptions s ON c.key=s.key
          WHERE c.next_due<=? AND c.lease_until<=?
          ORDER BY c.next_due,COALESCE(c.last_attempt,0),c.key,c.lane,c.platform""",(now,now)).fetchall()
        for key,raw,scope,lane,platform,cursor,failures in rows:
            representative=stored_project(raw)
            model=cached_model(representative)
            if not model:continue
            project=stored_project(scope) if scope else market_project(representative,model)
            if native:
                from native_collection import queries as native_queries
                queries=native_queries(project,model,lane,platform)
            else:queries=plan_queries(project,model,lane,platform,include_feeds)
            queries=rank_queries(key,lane,platform,queries)
            if native and lane=='competitors' and platform in ('Instagram','TikTok','X'):
                from research_quality import market_matches, top_market_accounts
                if (os.environ.get('OUTLOUD_MEDIA_START_ALLOWED')=='1'
                    and os.environ.get('OUTLOUD_MEDIA_SEARCH_ALLOWED')=='1'
                    and (platform!='X' or os.environ.get('OUTLOUD_X_COLLECTOR','atomus')=='raven')
                    and (platform!='TikTok' or os.environ.get('OUTLOUD_TIKTOK_EVALUATION_APPROVED')=='1')):
                    accounts=sorted(handle for network,handle,_ in top_market_accounts(market_matches(representative))
                                    if network==platform and re.fullmatch(r'[\w.]{1,40}',handle))
                    queries.extend({'handle':handle} for handle in dict.fromkeys(accounts))
            if not queries:continue
            query=queries[cursor%len(queries)]
            if not native and not query.startswith('community-feed:'):query=fresh_query(platform,query,lane=lane)
            lease=uuid.uuid4().hex
            claimed=db.execute('''UPDATE collection_checks SET lease=?,lease_until=?,last_attempt=?
                 WHERE key=? AND lane=? AND platform=? AND next_due<=? AND lease_until<=? AND cursor=?''',
                (lease,now+LEASE_SECONDS,now,key,lane,platform,now,now,cursor)).rowcount
            db.commit()
            if not claimed:continue
            tasks.append(dict(key=key,project=project,lane=lane,platform=platform,query=query,query_count=len(queries),lease=lease,failures=failures))
            if len(tasks)>=max_queries:break
    return tasks


def collect_once(max_queries=4,search=call_search,now=None):
    if isinstance(max_queries,bool) or not isinstance(max_queries,int) or not 1<=max_queries<=4:
        raise ValueError('A collection tick allows one to four queries.')
    from app import connect as app_connect,consume,SEARCH_DAILY_LIMIT
    fixed_clock=now is not None
    now=time.time() if now is None else now
    native=search is call_search
    tasks=claim(max_queries,now,False,native=native)
    def fetch(task):
        try:
            # Consume immediately before the attempt. A rejected quota does not
            # become a successful zero-result check or roll back other attempts.
            with app_connect() as db:
                db.execute('BEGIN IMMEDIATE')
                consume(db,'public-search:'+time.strftime('%Y-%m-%d',time.gmtime(now)),SEARCH_DAILY_LIMIT)
            query=task['query'];project=task['project']
            if native:
                from native_collection import collect
                from provider_budget import market_budget, project_market
                with market_budget(project_market(project)):
                    rows=collect(task)
            elif query.startswith('community-feed:'):
                from community_feeds import fetch_recent
                rows=fetch_recent(query.split(':',1)[1])
            else:
                objective=('Find original public posts for this customer problem: '+(project.problem or project.description)+'. '
                  +('Find unresolved audience questions and frustrations from the last 30 days. Exclude product promotion and resolved stories.' if task['lane']=='conversations' else
                    'Find posts from actual competing products solving the same customer job.' if task['lane']=='competitors' else
                    'Find inspiring, entertaining or useful creative posts for this audience; exclude competing product pitches.')
                  +' Preserve original publication dates, text and links. Never invent counts or media.')
                rows=[s for s in parse_results(search(query,objective),project) if s['platform']==task['platform']]
            remember_public_sources(rows)
            remember_market_sources(task['key'],rows)
            return task,len(rows),None
        except Exception as error:
            # Store only the exception class, never provider tokens or raw bodies.
            return task,0,type(error).__name__
    with ThreadPoolExecutor(max_workers=2) as pool:output=list(pool.map(fetch,tasks))
    with connect() as db:
        for task,count,error in output:
            finished=now if fixed_clock else time.time()
            failures=task['failures']+1 if error else 0
            # Rotate through the whole query plan within the refresh window.
            # Previously eighteen phrases meant eighteen DAYS for Conversations
            # (and six creative phrases took eighteen days). Each tick and the
            # shared daily allowance still enforce the same acquisition bounds.
            delay=min(86400,3600*2**min(failures-1,5)) if error else max(1800,CADENCE[task['lane']]/task['query_count'])
            db.execute("""UPDATE collection_checks SET next_due=?,failures=?,error_type=?,collected=?,
              last_success=CASE WHEN ? IS NULL THEN ? ELSE last_success END,
              cursor=cursor+CASE WHEN ? IS NULL THEN 1 ELSE 0 END,lease=NULL,lease_until=0
              WHERE key=? AND lane=? AND platform=? AND lease=?""",
              (finished+delay,failures,error,count,error,finished,error,task['key'],task['lane'],task['platform'],task['lease']))
    return {'queries':len(tasks),'collected':sum(count for _,count,_ in output),
            'succeeded':sum(error is None for _,_,error in output),'failed':sum(error is not None for _,_,error in output)}


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for flag in ('watch','once','status','dry-run','refresh-cached','queue-evaluations','evaluate-once'):parser.add_argument('--'+flag,action='store_true')
    args=parser.parse_args()
    if args.status or args.dry_run:
        from evaluation_worker import status as evaluation_status
        print(json.dumps({**status(),'evaluation_queue':evaluation_status()}),flush=True)
    elif args.queue_evaluations:
        from evaluation_worker import enqueue_subscriptions
        print(json.dumps(enqueue_subscriptions()),flush=True)
    elif args.evaluate_once:
        from evaluation_worker import run_once
        from workspace_refresh import publish_saved
        result=run_once()
        result['workspace_refresh']=publish_saved()
        print(json.dumps(result),flush=True)
    elif args.refresh_cached:
        from workspace_refresh import publish_saved
        print(json.dumps(publish_saved()),flush=True)
    else:
        next_collection=0
        while True:
            try:
                if time.monotonic()>=next_collection:
                    next_collection=time.monotonic()+1800
                    result=collect_once()
                    from evaluation_worker import enqueue_subscriptions
                    result['evaluation_queue']=enqueue_subscriptions()
                    from workspace_refresh import publish_saved
                    result['workspace_refresh']=publish_saved()
                    print(json.dumps(result),flush=True)
                if os.environ.get('OUTLOUD_EVALUATION_WORKER_ALLOWED')=='1':
                    from evaluation_worker import run_once
                    tick=run_once()
                    if tick['state']=='processed':
                        from workspace_refresh import publish_saved
                        tick['workspace_refresh']=publish_saved()
                        print(json.dumps(tick),flush=True)
            except Exception as error:print(json.dumps({'status':'paused','reason':type(error).__name__}),flush=True)
            if not args.watch:break
            time.sleep(30)
