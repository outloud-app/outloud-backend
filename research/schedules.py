"""Owner-scoped calendar schedules. Run with python research/schedules.py from one timer."""
from datetime import datetime, timedelta
import os
import time
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from wallet import COSTS


# Only the isolated loopback launcher installs an entitlement verifier for fixtures.
fixture_authority = None


def enabled():
    return os.getenv('OUTLOUD_SCHEDULES')=='1' or fixture_authority is not None


class Schedule(BaseModel):
    model_config=ConfigDict(extra='forbid')
    intervals:dict[str,int]
    timezone:str=Field(min_length=1,max_length=80)
    purchased:StrictBool=False
    paused:StrictBool=False


def setup(db):
    db.execute("CREATE TABLE IF NOT EXISTS paused_schedules(project TEXT PRIMARY KEY)")
    db.execute("""CREATE TABLE IF NOT EXISTS research_schedule(
      project TEXT, lane TEXT, days INTEGER, zone TEXT, purchased INTEGER,
      due INTEGER, reason TEXT, PRIMARY KEY(project,lane))""")


def next_due(now,days,zone):
    here=datetime.fromtimestamp(now,ZoneInfo(zone))
    return int((here+timedelta(days=days)).timestamp())


def configure(db,project,settings,now):
    intervals=settings.intervals
    try:
        ZoneInfo(settings.timezone)
    except (ValueError,ZoneInfoNotFoundError):
        raise HTTPException(422,'Choose a valid timezone.')
    if (not (set(intervals)=={'all'} or set(intervals)<=COSTS.keys())
            or any(n not in (1,2,3,7) for n in intervals.values())):
        raise HTTPException(422,'Choose one schedule or separate section intervals.')
    saved={r['lane']:r for r in db.execute('SELECT * FROM research_schedule WHERE project=?',(project,))}
    db.execute('DELETE FROM research_schedule WHERE project=?',(project,))
    db.execute('DELETE FROM paused_schedules WHERE project=?',(project,))
    if settings.paused and intervals:
        db.execute('INSERT INTO paused_schedules VALUES(?)',(project,))
    for lane,days in intervals.items():
        prior=saved.get(lane)
        due=prior['due'] if prior and prior['due']>now and prior['days']==days and prior['zone']==settings.timezone else next_due(now,days,settings.timezone)
        db.execute('INSERT INTO research_schedule VALUES(?,?,?,?,?,?,NULL)',
                   (project,lane,days,settings.timezone,int(settings.purchased),due))


def summary(db,owner,project,now,reset):
    result=dict(intervals={},purchased=False,timezone='',next_runs={},month=0,until_reset=0,reason=None,
                enabled=enabled(),paused=False,project_month=0,project_until=0)
    paused={r[0] for r in db.execute('SELECT project FROM paused_schedules')}
    for row in db.execute("""SELECT s.* FROM research_schedule s JOIN projects p ON s.project=p.id
                              WHERE p.owner=?""",(owner,)):
        lane=row['lane']
        if row['project']==project:
            result['intervals'][lane]=row['days']
            result['next_runs'][lane]=row['due']
            result.update(purchased=bool(row['purchased']),timezone=row['zone'],reason=row['reason'] or result['reason'])
            result['paused']=project in paused
        if row['project'] in paused:
            continue
        when=max(now,row['due'])
        price=sum(COSTS.values()) if lane=='all' else COSTS[lane]
        while when<max(reset,now+30*86400+1):
            if when<reset: result['until_reset']+=price
            if when<=now+30*86400: result['month']+=price
            if row['project']==project:
                if when<reset: result['project_until']+=price
                if when<=now+30*86400: result['project_month']+=price
            when=next_due(when,row['days'],row['zone'])
    return result


def authorize(owner):
    if fixture_authority is not None:
        return fixture_authority(owner)
    secret=os.getenv('OUTLOUD_RESEARCH_SERVICE_SECRET')
    endpoint=os.getenv('OUTLOUD_LICENSE_AUTHORITY','').rstrip('/')
    parsed=urlsplit(endpoint)
    if (not secret or parsed.scheme!='https' or not parsed.hostname or parsed.path or parsed.username
            or parsed.query or parsed.fragment or parsed.port not in (None,443)):
        raise HTTPException(503,'Automatic research is unavailable.')
    subject=owner.removeprefix('desktop:')
    with httpx.Client(timeout=8,follow_redirects=False,trust_env=False) as client:
        response=client.post(endpoint+'/internal/research/access',json={'subject':subject},
                             headers={'Authorization':'Bearer '+secret})
    if response.status_code!=200:
        raise HTTPException(403,'Check your license in Settings.')
    data=response.json()
    catalogue=data['catalogue']
    if (data['license_subject']!=subject or data['environment']!='live' or data['unlocked'] is not True
            or catalogue['costs']!=COSTS or catalogue['version']!='1.2026.20'):
        raise HTTPException(403,'Check your license in Settings.')
    return dict(catalogue['plans'][data['plan_id']],plan_id=data['plan_id'],payments=data.get('payments',[]),
                access_starts_at=data['access_starts_at'],access_ends_at=data['access_ends_at'])


def tick():
    from app import connect
    import desktop_research as jobs
    import previews
    now=int(time.time())
    with connect() as db:
        jobs.table(db)
        previews.setup(db)
        setup(db)
        db.execute('BEGIN IMMEDIATE')
        previews.reconcile(db,now)
        for row in db.execute("SELECT proof FROM preview_access WHERE claimed IS NULL AND deleted IS NULL AND expires<=?",(now,)).fetchall():
            previews.purge(db,row['proof'],now)
        for job in db.execute("SELECT * FROM desktop_research_jobs WHERE status='running' AND deadline<=?",(now,)).fetchall():
            jobs.expire(db,job)
        if not enabled():
            return
        pending=db.execute("""SELECT p.*,s.lane,s.due,s.purchased FROM research_schedule s
            JOIN projects p ON p.id=s.project WHERE due<=? AND project NOT IN (SELECT project FROM paused_schedules) ORDER BY due LIMIT 1""",(now,)).fetchone()
    if not pending:
        return
    key=(pending['id'],pending['lane'],pending['due'])
    try:
        terms=authorize(pending['owner'])
        lanes=tuple(COSTS) if pending['lane']=='all' else (pending['lane'],)
        jobs.start(pending,None,True,jobs.RESEARCH_WINDOW_SECONDS,'schedule:%s:%s:%s'%key,terms,lanes=lanes,occurrence=key)
    except (HTTPException,httpx.HTTPError,KeyError,ValueError) as exc:
        reason=exc.detail if isinstance(exc,HTTPException) else 'License verification unavailable.'
        with connect() as db:
            db.execute('UPDATE research_schedule SET reason=?,due=? WHERE project=? AND lane=? AND due=?',
                       (reason,now+900,*key))


if __name__=='__main__':
    tick()
