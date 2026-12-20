"""Durable delivery of the specialized research engine to authenticated desktop clients."""
import asyncio
from contextlib import closing
from decimal import Decimal, InvalidOperation
import json
import logging
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import wallet
import schedules
import project_access
import time

from fastapi import HTTPException
import httpx

from agentic_providers import (DEFAULT_MODEL, ApifyPrepaidSearch, OpenRouterFreeModel, ProviderFailure,
                               hosted_exa_remaining)
from agentic_unified import SECTIONS, experimental_delivery_snapshot
from agentic_unified_sources import UnifiedSources
from agentic_workers import DesktopLimits, RESEARCH_WINDOW_SECONDS, SpecializedResearchSession
from product_profile import research_project
from provider_budget import (BudgetExceeded, budget_path, check_capacity, micros, monthly_limit, setup)

MODELS = {DEFAULT_MODEL: {'id': DEFAULT_MODEL, 'label': 'Nemotron 3.5 Super VL', 'free': True}}
FAILURE = 'Research was interrupted. Your project and available results are saved.'
DEADLINE = 'Research reached its time limit. Your available results are saved.'
MILESTONES = ('product', 'audience', *SECTIONS, 'organization')


def model_registry():
    return {'default_model': DEFAULT_MODEL, 'models': list(MODELS.values())}


def table(db):
    wallet.setup(db)
    db.execute("""CREATE TABLE IF NOT EXISTS desktop_research_jobs (
        project_id TEXT PRIMARY KEY, attempt TEXT NOT NULL, deadline REAL NOT NULL,
        status TEXT NOT NULL, revision INTEGER NOT NULL, progress TEXT NOT NULL, model TEXT NOT NULL,
        delivery TEXT, previous TEXT, error TEXT
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS desktop_research_usage (
        owner TEXT NOT NULL, project_id TEXT NOT NULL, attempt TEXT NOT NULL,
        started REAL NOT NULL, model TEXT NOT NULL, PRIMARY KEY(owner,project_id,attempt)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS desktop_research_usage_owner_date ON desktop_research_usage(owner,started)")


def read(db, project_id):
    return db.execute('SELECT * FROM desktop_research_jobs WHERE project_id=?', (project_id,)).fetchone()


def closed_progress(progress):
    return {name: 'partial' if state in ('pending', 'active') else state for name, state in progress.items()}


def close_sections(delivery):
    if delivery:
        for state in delivery['sections'].values():
            if state['status'] in ('pending', 'active'):
                state['status'] = 'partial'
    return delivery


def expire(db, job):
    if job and job['status']=='running' and job['deadline']<=time.time():
        wallet.settle(db,job['project_id'],job['attempt'],set(),int(time.time()))
        progress = closed_progress(json.loads(job['progress']))
        delivery = close_sections(json.loads(job['delivery'] or 'null'))
        db.execute("""UPDATE desktop_research_jobs SET status='partial', revision=revision+1, progress=?, delivery=?, error=?
            WHERE project_id=?""", (
                                     json.dumps(progress), json.dumps(delivery) if delivery else None,
                                     DEADLINE, job['project_id']))
        return read(db, job['project_id'])
    return job


def available_delivery(job):
    delivery = json.loads(job['delivery'] or 'null')
    if job['previous'] and (job['status']!='complete' or (delivery and len(delivery['sections'])<3)):
        previous = json.loads(job['previous'])
        if delivery is None:
            return previous
        for ident, publication in previous['publications'].items():
            if ident not in delivery['publications']:
                delivery['publications'][ident] = publication
                continue
            current = delivery['publications'][ident]
            current['original'] = current['original'] or publication['original']
            current['indexed'] = current['indexed'] or publication['indexed']
            current['sections'] = {**publication['sections'], **current['sections']}
        for lane, older in previous['sections'].items():
            if lane not in delivery['sections']:
                delivery['sections'][lane] = older
                continue
            section = delivery['sections'][lane]
            section['publication_ids'] = list(dict.fromkeys(section['publication_ids']+older['publication_ids']))
        delivery['competitors'] = {**previous.get('competitors', {}), **delivery.get('competitors', {})}
    return delivery


def response(project, job):
    if not job:
        return {'status':'not_started', 'revision':0, 'milestones':{name:'pending' for name in MILESTONES}}
    delivery = available_delivery(job)
    workspace = None
    if delivery:
        workspace = {'id':project['id'], 'project':json.loads(project['data']),
                     'results': {'delivery':delivery, 'notice':job['error']}}
    return {'status':job['status'], 'revision':job['revision'], 'milestones':json.loads(job['progress']),
            'model':job['model'], 'workspace':workspace, 'error':job['error']}


def status(project):
    from app import connect
    with connect() as db:
        table(db)
        db.execute('BEGIN IMMEDIATE')
        return response(project, expire(db, read(db, project['id'])))


def start(project, model, retry, seconds, request_id, terms=None, *, lanes=SECTIONS, occurrence=None, revalidate=None):
    from app import connect
    model = model or DEFAULT_MODEL
    if model not in MODELS:
        raise HTTPException(422, 'That research model is unavailable. Choose an approved model in Settings.')
    project_id = project['id']
    with connect() as db:
        table(db)
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM projects WHERE id=? AND owner=?",(project_id,project['owner'])).fetchone():
            raise HTTPException(404,'Project unavailable.')
        project_access.require_active(db,project['owner'],project_id,terms)
        if project['owner'].startswith('preview:'):
            from previews import access
            row=access(db,project['owner'][8:],int(time.time()))
            if not approved_cap() or micros(approved_cap())>row['ceiling'] or int(os.getenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','0'))<=0:
                raise HTTPException(403,'Previews are paused.')
        previous = expire(db, read(db, project_id))
        if occurrence and previous and previous['status']=='running':
            raise HTTPException(409,'Waiting for current research to finish.')
        if previous and (previous['status']=='running' or previous['attempt']==request_id or not retry):
            return response(project, previous)
        # SQLite, rather than an in-process mutex, deduplicates starts across server workers.
        if db.execute("SELECT 1 FROM desktop_research_jobs WHERE status='running' AND deadline>? LIMIT 1",
                      (time.time(),)).fetchone():
            raise HTTPException(429, 'Another workspace is being prepared. Your project is saved. Try again shortly.')
        attempt = request_id or secrets.token_urlsafe(16)
        started = time.time()
        if terms:
            if not request_id:
                raise HTTPException(422,'A unique request is required.')
            if previous and previous['deadline']>started and schedules.fixture_authority is None:
                raise HTTPException(429,'Please wait until the current research window closes.')
            wallet.sync(db,project['owner'],terms,int(started))
            purchased=True
            if occurrence:
                row=db.execute("SELECT * FROM research_schedule WHERE project NOT IN (SELECT project FROM paused_schedules) AND project=? AND lane=? AND due=?",occurrence).fetchone()
                if not row or not schedules.enabled():
                    raise HTTPException(409,'Schedule changed.')
                purchased=bool(row['purchased'])
                due=schedules.next_due(started,row['days'],row['zone'])
                db.execute("UPDATE research_schedule SET due=?,reason=NULL WHERE project=? AND lane=? AND due=?",(due,*occurrence))
            wallet.reserve(db,project['owner'],project_id,attempt,int(started),lanes,purchased=purchased)
        deadline = started+min(RESEARCH_WINDOW_SECONDS,seconds)
        progress = dict.fromkeys(MILESTONES, 'pending') | {'product':'active'}
        revision = (previous['revision'] if previous else 0)+1
        prior = available_delivery(previous) if previous else None
        db.execute('INSERT OR REPLACE INTO desktop_research_jobs VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (project_id, attempt, deadline, 'running', revision, json.dumps(progress), model,
                    None, json.dumps(prior) if prior else None, None))
        db.execute('INSERT OR IGNORE INTO desktop_research_usage VALUES (?,?,?,?,?)',
                   (project['owner'], project_id, attempt, started, model))
        initial = response(project, read(db, project_id))

    def run():
        def update(milestones, delivery=None, state='running', error=None):
            with connect() as db:
                db.execute('BEGIN IMMEDIATE')
                current=read(db,project_id)
                if not current or current['attempt']!=attempt or current['status']!='running':
                    return
                if time.time()>=deadline:
                    expire(db,current)
                    return
                if (project['owner'].startswith('preview:') and state in ('complete','partial')
                        and wallet.accepted(delivery)):
                    db.execute("UPDATE complimentary_run SET consumed=? WHERE proof=? AND consumed IS NULL",
                               (int(time.time()),project['owner'][8:]))
                if terms and state!='running':
                    passed=wallet.accepted(delivery) if state in ('complete','partial') else set()
                    if state=='complete' and not set(lanes)<=passed:
                        state='partial'
                    if delivery:
                        milestones={**milestones,**states(delivery)}
                    wallet.settle(db,project_id,attempt,passed,int(time.time()))
                db.execute("""UPDATE desktop_research_jobs SET revision=revision+1, progress=?,
                    deadline=CASE WHEN ?='running' THEN deadline ELSE MIN(deadline,?) END,
                    delivery=COALESCE(?,delivery), status=?, error=?
                    WHERE project_id=? AND attempt=? AND status='running'""",
                    (json.dumps(milestones), state, started+300, json.dumps(delivery) if delivery is not None else None,
                     state, error, project_id, attempt))

        try:
            if revalidate and not revalidate():
                raise HTTPException(403,'Access changed.')
            if occurrence:
                if schedules.authorize(project['owner'])!=terms:
                    raise HTTPException(403,'Access changed.')
                with connect() as db:
                    if not schedules.enabled() or not db.execute(
                            'SELECT 1 FROM research_schedule WHERE project NOT IN (SELECT project FROM paused_schedules) AND project=? AND lane=? AND due=? AND purchased=?',
                            (project_id,occurrence[1],due,int(purchased))).fetchone():
                        raise HTTPException(409,'Schedule changed.')
            with connect() as db:
                project_access.require_active(db,project['owner'],project_id,terms)
                current=read(db,project_id)
                if (not current or current['attempt']!=attempt or current['status']!='running'
                        or time.time()>=deadline or not db.execute(
                            'SELECT 1 FROM projects WHERE id=? AND owner=? AND data=?',
                            (project_id,project['owner'],project['data'])).fetchone()):
                    raise HTTPException(409,'Project changed.')
                data=json.loads(project['data'])
                row=db.execute('SELECT data FROM metadata_cache WHERE url=? AND created>?',
                               (data.get('url'), time.time()-21600)).fetchone()
            asyncio.run(run_engine(data, json.loads(row['data']) if row else {}, model, deadline, update, **({} if lanes==SECTIONS else {"lanes":lanes})))
        except Exception as error:
            logging.getLogger(__name__).warning('Desktop research ended early (%s)', type(error).__name__)
            with connect() as db:
                current=read(db, project_id)
                if not current or current['attempt']!=attempt: return
                payload=close_sections(json.loads(current['delivery'] or 'null'))
                remaining=closed_progress(json.loads(current['progress']))
            update(remaining, payload, state='partial' if payload and payload['publications'] else 'failed', error=FAILURE)

    if occurrence:
        run()
    else:
        threading.Thread(target=run, name='outloud-desktop-agentic', daemon=True).start()
    return initial


def snapshot(session, *, final=None):
    elapsed = session.seconds()
    report = {'results':session.rows_for('conversations'),
              'sections':session.section_report(elapsed, 'in_progress'),
              'verified_competitors':list(session.products.values()),
              'competitor_targets':session.competitor_target_report()}
    if final:
        report.update(final)
    for lane, state in report['sections'].items():
        if final is None and lane not in session.worker_state:
            state.update(status='active', completion_seconds=None)
        elif state['status']=='finished' and state['verified_originals'] < wallet.MIN_ORIGINALS:
            state['status']='partial'
    delivery=experimental_delivery_snapshot(report)
    for lane in set(SECTIONS)-set(getattr(session,'active_sections',SECTIONS)):
        delivery['sections'].pop(lane,None)
    wallet.accepted(delivery)
    return delivery


def states(delivery):
    milestones = {}
    for lane, entry in delivery['sections'].items():
        current = entry['status']
        milestones[lane] = {'finished':'complete', 'active':'active', 'pending':'pending',
                            'blocked':'failed'}.get(current, 'partial')
    return milestones


def approved_cap():
    try:
        cap = Decimal(os.environ.get('OUTLOUD_DESKTOP_APIFY_PREPAID_USD', '0'))
        return cap if cap.is_finite() and 0 < cap <= 5 else None
    except InvalidOperation:
        return None


def within_budget(cap):
    path = Path(budget_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=2)) as connection, connection:
        setup(connection)
        # This check is read-only with respect to provider obligations. Every
        # subsequent Actor start still reserves atomically against the same ledger.
        check_capacity(connection, micros(cap), 'unassigned', monthly_limit())


async def run_engine(data, metadata, model_id, deadline, update, lanes=SECTIONS):
    from app import project_from_record

    progress = dict.fromkeys(MILESTONES, 'pending')
    project = research_project(project_from_record(data), metadata).model_dump(mode='json')
    progress.update(product='complete', audience='complete')
    update(progress)
    cap = approved_cap()
    model_key, token = os.getenv('OPENROUTER_API_KEY'), os.getenv('APIFY_TOKEN')
    allowed = os.getenv('OUTLOUD_DESKTOP_AGENTIC_LIVE') == '1' and os.getenv('OUTLOUD_TEST_LICENSING')!='1'
    if not (allowed and cap and model_key and token):
        update(closed_progress(progress), state='failed',
               error='Live research is unavailable in this build. You can open your saved workspace.')
        return
    try:
        await asyncio.to_thread(within_budget, cap)
    except BudgetExceeded:
        update(closed_progress(progress), state='failed',
               error='This month’s research allowance is reserved or spent. Your project is saved.')
        return

    loop = asyncio.get_running_loop()
    cutoff = loop.time()+max(0, deadline-time.time())
    allowance = Path(os.environ.get('OUTLOUD_OPENROUTER_ALLOWANCE_DB',
                                    Path.home()/'.config/outloud/openrouter-requests.sqlite3'))
    allowance.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as client:
        model = OpenRouterFreeModel(client, model_key, model_id, allowance, brief_strategy=True)
        native = ApifyPrepaidSearch(client, token, cap, unfiltered=True)
        native.verified_x_adapter = 'memo23'
        native.x_search_adapters = ['memo23']
        native.experimental_x_only = True
        native.slots = asyncio.Semaphore(2)
        native.reddit_actor_seconds = 40
        try:
            async with asyncio.timeout_at(min(cutoff-8, loop.time()+20)):
                inference, acquisition, _ = await asyncio.gather(
                    model.preflight(), native.preflight(), asyncio.to_thread(hosted_exa_remaining))
        except (ProviderFailure, httpx.HTTPError, ValueError, TimeoutError):
            update(closed_progress(progress), state='failed',
                   error='Research providers are temporarily unavailable. Your project is saved.')
            return
        requests = min(inference['local_daily_remaining'], 40)
        if requests < 12 or acquisition['account_remaining_usd'] < float(cap):
            update(closed_progress(progress), state='failed',
                   error='There isn’t enough provider capacity for all three research sections. Your project is saved.')
            return
        seconds = cutoff-loop.time()-8
        if seconds <= 0:
            update(closed_progress(progress), state='failed', error=DEADLINE)
            return
        sources = UnifiedSources(client, native, exa_limit=16)
        # Desktop opt-in must not activate the legacy discovery endpoints.
        # Explicit provider switches still take precedence, including a pause.
        if os.getenv('OUTLOUD_DESKTOP_MEDIA')=='1':
            sources.media_start_allowed=os.getenv('OUTLOUD_MEDIA_START_ALLOWED','1')=='1'
            sources.media_search_allowed=os.getenv('OUTLOUD_MEDIA_SEARCH_ALLOWED','1')=='1'
        last = 0.0

        def publish(event):
            nonlocal last, progress
            if not event.get('ranking_revision') and loop.time()-last<.35 and event.get('record'):
                return
            last = loop.time()
            delivery = snapshot(session)
            progress = {**progress, **states(delivery)}
            update(progress, delivery)

        session = SpecializedResearchSession(project, model, sources,
                    DesktopLimits(duration=seconds, model_requests=requests), on_progress=publish)
        if lanes!=SECTIONS:
            session.active_sections=lanes
            session.inference.active=set(lanes)
            native.lane_floors={k:v for k,v in native.lane_floors.items() if k in lanes}
        progress.update({lane:'active' for lane in lanes})
        update(progress)
        try:
            report = await session.run()
            delivery = snapshot(session, final=report)
            progress = {**progress, **states(delivery), 'organization':'active'}
            update(progress, delivery)
        finally:
            # Even interrupted sessions can have billable, completed actor runs.
            # Only read known run IDs. Never replay an ambiguous submission.
            try:
                async with asyncio.timeout_at(cutoff):
                    await native.reconcile()
            except (TimeoutError, ProviderFailure, httpx.HTTPError):
                logging.getLogger("uvicorn.research").info('Provider reconciliation deferred to the existing ledger')
            usage = native.usage()
            logging.getLogger("uvicorn.research").info('Desktop research cost %s USD, outstanding %s USD',
                        usage['receipt_cost_usd'], usage['outstanding_reservations_usd'])
        for lane in lanes:
            stats = report['sections'][lane]
            # No project text, social handles, queries or provider payloads in operational logs.
            reason = stats.get('stop_reason')
            if reason not in {'submitted','no_strategy_progress','no_available_tools','deadline',
                              'project_tool_limit','operations_reserved_for_other_workers','workers_finished'}:
                reason = 'other'
            logging.getLogger("uvicorn.research").info(
                'Research section=%s stop=%s distinct=%s verified=%s unranked=%s errors=%s delivery=%s',
                lane, reason, stats.get('distinct'), stats.get('verified_originals'), stats.get('unranked'),
                sum(stats.get('errors',{}).values()), delivery['sections'][lane]['status'])
        originals = any(row.get('original') for row in delivery['publications'].values())
        complete = originals and all(progress.get(lane)=='complete' for lane in lanes)
        result = 'complete' if complete else 'partial' if originals or report['stop_reason']=='deadline' else 'failed'
        notice = None if complete else DEADLINE if report['stop_reason']=='deadline' else (
            'Some research sections are incomplete. The workspace contains the results available so far.'
            if originals else 'Research didn’t find any original posts this time. Your project is saved.')
        progress['organization'] = 'complete' if result!='failed' else 'partial'
        update(progress, delivery, state=result, error=notice)
