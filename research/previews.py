"""One pre-authorised preview per installation. No public endpoint issues invitations."""
import hashlib
import json
import os
import re
import time

from fastapi import HTTPException
from provider_budget import micros
import wallet


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS preview_access(
        proof TEXT PRIMARY KEY, installation TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL,
        project TEXT UNIQUE, ceiling INTEGER, claimed TEXT, deleted INTEGER)""")


def token(request):
    key=request.headers.get('x-outloud-preview','')
    if not re.fullmatch('[a-zA-Z0-9_-]{43,128}',key):
        raise HTTPException(403,'Save your draft and activate a license to continue.')
    return hashlib.sha256(key.encode()).hexdigest()


def access(db,proof,now):
    row=db.execute('SELECT * FROM preview_access WHERE proof=? AND expires>? AND deleted IS NULL',
                   (proof,now)).fetchone()
    if not row:
        raise HTTPException(403,'Preview unavailable. Save your draft and activate a license.')
    return row


def create(db,proof,brief,now):
    from desktop_research import approved_cap
    row=access(db,proof,now)
    owner='preview:'+proof
    if row['claimed']:
        raise HTTPException(409,'Preview already unlocked.')
    if row['project']:
        prior=db.execute('SELECT data FROM projects WHERE id=? AND owner=?',(row['project'],owner)).fetchone()
        if not prior or json.loads(prior['data'])!=brief:
            raise HTTPException(409,'This invitation belongs to a different saved draft.')
    if not row['project']:
        cap=approved_cap()
        pool=int(os.getenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','0'))
        used=db.execute('SELECT coalesce(sum(ceiling),0) FROM preview_access').fetchone()[0]
        if not cap or used+micros(cap)>pool:
            raise HTTPException(403,'Preview unavailable. Save your draft and activate a license.')
        import secrets
        project=secrets.token_urlsafe(16)
        db.execute('UPDATE preview_access SET project=?,ceiling=? WHERE proof=?',(project,micros(cap),proof))
        db.execute("INSERT INTO projects(id,owner,data,results,created) VALUES(?,?,?,'{}',?)",
                   (project,owner,json.dumps(brief),now))
    return db.execute('SELECT * FROM projects WHERE owner=?',(owner,)).fetchone()


def summary(db,proof,now):
    from desktop_research import read,expire
    row=access(db,proof,now)
    if row['claimed']:
        raise HTTPException(409,'Preview already unlocked.')
    job=expire(db,read(db,row['project']))
    if not job:
        return {'status':'pending','credits':0,'sections':[]}
    passed=wallet.accepted(json.loads(job['delivery'] or 'null')) if job['status'] in ('complete','partial') else set()
    return {'status':job['status'],'credits':sum(wallet.COSTS[l] for l in passed),
            'sections':sorted(passed),'expires':row['expires']}


def claim(db,proof,owner,terms,confirmed,now):
    # The invitation expires. A completed transfer is a permanent owner-scoped
    # receipt, so a lost response can be recovered even after that deadline.
    prior=db.execute('''SELECT p.id FROM preview_access a JOIN projects p ON p.id=a.project
        WHERE a.proof=? AND a.claimed=? AND p.owner=?''',(proof,owner,owner)).fetchone()
    if prior:
        return {'id':prior['id']}
    row=access(db,proof,now)
    project=row['project']
    report=summary(db,proof,now)
    if not report['credits'] or report['status'] not in ('complete','partial') or report['credits']!=confirmed:
        raise HTTPException(409,'Review the completed sections and confirm their cost.')
    count=db.execute('SELECT count(*) FROM projects WHERE owner=?',(owner,)).fetchone()[0]
    if terms['projects'] is not None and count>=terms['projects']:
        raise HTTPException(409,'Your saved project limit has been reached.')
    wallet.sync(db,owner,terms,now)
    if confirmed:
        job='unlock:'+project
        wallet.reserve(db,owner,project,job,now,report['sections'],purchased=True)
        wallet.settle(db,project,job,report['sections'],now)
    if db.execute('UPDATE projects SET owner=? WHERE id=? AND owner=?',(owner,project,'preview:'+proof)).rowcount!=1:
        raise HTTPException(409,'Preview unavailable.')
    db.execute('UPDATE preview_access SET claimed=? WHERE proof=?',(owner,proof))
    db.execute('DELETE FROM desktop_research_usage WHERE project_id=?',(project,))
    return {'id':project}


def purge(db,proof,now):
    if db.execute("SELECT 1 FROM preview_access WHERE proof=? AND claimed IS NOT NULL",(proof,)).fetchone():
        raise HTTPException(409,'This preview was unlocked. Recover the project before deleting it.')
    row=db.execute('SELECT project FROM preview_access WHERE proof=? AND claimed IS NULL',(proof,)).fetchone()
    if row:
        db.execute('DELETE FROM desktop_research_usage WHERE project_id=?',(row['project'],))
        db.execute('DELETE FROM desktop_research_jobs WHERE project_id=?',(row['project'],))
        db.execute('DELETE FROM projects WHERE id=? AND owner=?',(row['project'],'preview:'+proof))
        db.execute('UPDATE preview_access SET deleted=? WHERE proof=?',(now,proof))


def invite(db,installation,now):
    """Issue a single opaque proof for a pre-approved installation, without starting work."""
    import secrets
    from desktop_research import approved_cap
    if not re.fullmatch(r'[A-Za-z0-9-]{16,128}',installation):
        raise ValueError('An installation identifier is required.')
    setup(db)
    cap=approved_cap()
    pool=int(os.getenv('OUTLOUD_PREVIEW_BUDGET_MICROUSD','0'))
    if not cap or pool<micros(cap):
        raise ValueError('No approved preview budget.')
    proof=secrets.token_urlsafe(32)
    db.execute("INSERT INTO preview_access(proof,installation,expires) VALUES(?,?,?)",
               (hashlib.sha256(proof.encode()).hexdigest(),hashlib.sha256(installation.encode()).hexdigest(),now+48*3600))
    return proof


if __name__=='__main__':
    import argparse
    from app import connect
    parser=argparse.ArgumentParser(description='Prepare a private 48-hour preview invitation. No research starts.')
    parser.add_argument('--installation',required=True)
    parser.add_argument('--output',required=True)
    args=parser.parse_args()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        proof=invite(db,args.installation,int(time.time()))
        with os.fdopen(os.open(args.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as file:
            file.write(proof)
