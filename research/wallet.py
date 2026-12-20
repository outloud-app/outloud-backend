"""Append-only customer wallet. Call inside the same write transaction as the job."""
from calendar import monthrange
from datetime import datetime, timezone
from fastapi import HTTPException
from agentic_providers import original_key
from agentic_unified_sources import media_key

COSTS = {'conversations':150,'competitors':150,'for_you':100}


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS credit_entries(
        owner TEXT NOT NULL, lot TEXT NOT NULL, expires INTEGER,
        project TEXT NOT NULL, job TEXT NOT NULL, lane TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('grant','hold','release','settle','reverse')),
        amount INTEGER NOT NULL CHECK(typeof(amount)='integer'), recorded INTEGER NOT NULL,
        PRIMARY KEY(owner,lot,project,job,lane,kind))""")
    db.execute("""CREATE TABLE IF NOT EXISTS credit_reversals(
        owner TEXT,lot TEXT,recorded INTEGER,PRIMARY KEY(owner,lot))""")
    db.execute("""CREATE TABLE IF NOT EXISTS credit_review(
        owner TEXT,lot TEXT,spent INTEGER,recorded INTEGER,PRIMARY KEY(owner,lot))""")
    for action in ('DELETE','UPDATE'):
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS immutable_credits_{action}
            BEFORE {action} ON credit_entries BEGIN SELECT RAISE(ABORT,'immutable ledger'); END""")


def anniversary(anchor,n):
    year,month=divmod(anchor.month-1+n,12)
    year+=anchor.year
    return anchor.replace(year=year,month=month+1,day=min(anchor.day,monthrange(year,month+1)[1]))


def grant(db,owner,lot,amount,now,expires=None):
    if type(amount)!=int or amount<=0:
        raise ValueError('invalid grant')
    db.execute("INSERT OR IGNORE INTO credit_entries VALUES(?,?,?,'','','','grant',?,?)",
               (owner,lot,expires,amount,now))
    prior=db.execute("SELECT amount,expires FROM credit_entries WHERE owner=? AND lot=? AND kind='grant'",
                     (owner,lot)).fetchone()
    if tuple(prior)!=(amount,expires):
        raise ValueError('conflicting grant')


def remove_reversed(db,owner,lot,now):
    if not db.execute('SELECT 1 FROM credit_reversals WHERE owner=? AND lot=?',(owner,lot)).fetchone():
        return
    remaining,spent=db.execute("""SELECT sum(amount),-sum(CASE WHEN kind='settle' THEN amount ELSE 0 END)
        FROM credit_entries WHERE owner=? AND lot=?""",(owner,lot)).fetchone()
    if remaining:
        n=db.execute("SELECT count(*) FROM credit_entries WHERE owner=? AND lot=? AND kind='reverse'",(owner,lot)).fetchone()[0]
        db.execute("INSERT INTO credit_entries VALUES(?,?,NULL,'',?,'','reverse',?,?)",
                   (owner,lot,'reverse:'+str(n),-remaining,now))
    if spent:
        db.execute("INSERT OR REPLACE INTO credit_review VALUES(?,?,?,?)",(owner,lot,spent,now))


def sync(db,owner,terms,now):
    setup(db)
    start=datetime.fromisoformat(terms['access_starts_at'])
    end=datetime.fromisoformat(terms['access_ends_at'])
    if not start.tzinfo or not end.tzinfo or not start.timestamp()<=now<end.timestamp():
        raise HTTPException(403,'Active access is required.')
    cycles=12 if terms['plan_id']=='founding' else 1
    for n in range(cycles):
        anchor=anniversary(start,n)
        limit=end if cycles==1 else min(end,anniversary(start,n+1))
        if anchor.timestamp()>now or anchor>=limit:
            break
        grant(db,owner,'cycle:'+anchor.isoformat(),terms['credits'],now,int(limit.timestamp()))
    for payment in terms.get('payments',[]):
        lot='payment:'+payment['id']
        grant(db,owner,lot,payment['amount'],now)
        if payment['state']=='reversed':
            db.execute('INSERT OR IGNORE INTO credit_reversals VALUES(?,?,?)',(owner,lot,now))
            remove_reversed(db,owner,lot,now)
    return balance(db,owner,now)


def lots(db,owner,now):
    return db.execute("""SELECT lot,expires,sum(amount) FROM credit_entries
        WHERE owner=? AND (expires IS NULL OR expires>?) GROUP BY lot,expires
        ORDER BY expires IS NULL,expires,lot""",(owner,now)).fetchall()


def balance(db,owner,now):
    funds=lots(db,owner,now)
    held=db.execute("""SELECT coalesce(-sum(h.amount),0) FROM credit_entries h WHERE owner=? AND kind='hold'
        AND NOT EXISTS(SELECT 1 FROM credit_entries r WHERE (r.owner,r.lot,r.project,r.job,r.lane)=
        (h.owner,h.lot,h.project,h.job,h.lane) AND r.kind='release')""",(owner,)).fetchone()[0]
    return dict(included=sum(n for _,exp,n in funds if exp), purchased=sum(n for _,exp,n in funds if not exp),
                held=held, reset=next((exp for _,exp,_ in funds if exp),None))


def reserve(db,owner,project,job,now,lanes=tuple(COSTS),purchased=False):
    if not db.in_transaction or not lanes or len(set(lanes))!=len(lanes):
        raise ValueError('invalid reservation')
    if db.execute("SELECT 1 FROM credit_entries WHERE owner=? AND job=? AND kind='hold'",(owner,job)).fetchone():
        raise HTTPException(409,'This request has already been processed.')
    funds=[[lot,exp,n] for lot,exp,n in lots(db,owner,now) if exp or purchased]
    if sum(n for _,_,n in funds)<sum(COSTS[lane] for lane in lanes):
        raise HTTPException(409,'Not enough eligible credits. Check Credits in Settings.')
    for lane in lanes:
        remaining=COSTS[lane]
        for fund in funds:
            amount=min(fund[2],remaining)
            if amount>0:
                db.execute("INSERT INTO credit_entries VALUES(?,?,?,?,?,?,'hold',?,?)",
                           (owner,fund[0],fund[1],project,job,lane,-amount,now))
                fund[2]-=amount
                remaining-=amount


def settle(db,project,job,success,now):
    # A release closes a hold forever. A successful lane also gets one debit per funding lot.
    holds=db.execute("""SELECT owner,lot,expires,lane,amount FROM credit_entries
        WHERE project=? AND job=? AND kind='hold'""",(project,job)).fetchall()
    for owner,lot,exp,lane,amount in holds:
        key=(owner,lot,exp,project,job,lane)
        released=db.execute("INSERT OR IGNORE INTO credit_entries VALUES(?,?,?,?,?,?,'release',?,?)",
                            (*key,-amount,now))
        if released.rowcount and lane in success:
            db.execute("INSERT INTO credit_entries VALUES(?,?,?,?,?,?,'settle',?,?)",(*key,amount,now))
        if not exp:
            remove_reversed(db,owner,lot,now)


MIN_ORIGINALS = 15


def qualifying_identity(lane, url, original, ranking, attribution):
    if not original:
        return None
    if lane=='competitors' and not any(x.get('competitor_id') and x.get('attribution_evidence')
                                       for x in attribution):
        return None
    if lane=='for_you' and not any(type(n)==int and n>0 for n in
                                   (original.get('metrics') or {}).values()):
        return None
    score=(ranking or {}).get('score')
    if type(score) not in (int,float) or not .5<=score<=1:
        return None
    return original_key(url) or media_key(url)


def accepted(delivery):
    result=set()
    if not delivery:
        return result
    for lane,section in delivery['sections'].items():
        if section['status']!='finished':
            continue
        identities=set()
        for key in section['publication_ids']:
            row=delivery['publications'].get(key)
            if not row or not row.get('original') or lane not in row['sections']:
                continue
            member=row['sections'][lane]
            identity=qualifying_identity(lane,row['url'],row['original'],member.get('ranking'),
                                         member.get('attribution',[]))
            if identity:
                identities.add(identity)
        if len(identities)>=MIN_ORIGINALS:
            result.add(lane)
        else:
            section['status']='partial'
    return result


def report(db, owner, terms, now):
    """Use the same anniversary anchors as grants. Group split funding lots by action."""
    import json
    start = datetime.fromisoformat(terms['access_starts_at'])
    if terms['plan_id'] == 'founding':
        start = max(anniversary(start, n) for n in range(12) if anniversary(start, n).timestamp() <= now)
    names = {p: json.loads(data)['name'] for p,data in db.execute(
        'SELECT id,data FROM projects WHERE owner=?', (owner,))}
    rows = db.execute("""SELECT project,lane,job,sum(amount),recorded FROM credit_entries
        WHERE owner=? AND recorded>=? AND kind='settle'
        GROUP BY project,lane,job,recorded ORDER BY recorded DESC""", (owner,int(start.timestamp())))
    activity = [dict(project=p,name=names.get(p,'Deleted project'),lane=lane,amount=amount,recorded=t,
                     scheduled=job.startswith('schedule:')) for p,lane,job,amount,t in rows]
    count = db.execute('SELECT count(*) FROM desktop_research_usage WHERE owner=? AND started>=?',
                       (owner,int(start.timestamp()))).fetchone()[0]
    return dict(activity=activity,period_start=start.isoformat(),recorded_sessions=count,
                access_starts_at=terms['access_starts_at'],costs=COSTS,spent=-sum(a['amount'] for a in activity))
