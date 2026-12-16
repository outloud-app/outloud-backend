"""Local operations. Default mode is aggregate-only and opens existing files read-only."""
import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import closing
import httpx
import provider_budget as budget


def inspect(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        tables={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def scalar(sql):
            return db.execute(sql).fetchone()[0]
        result={'integrity':scalar('PRAGMA quick_check')}
        if 'desktop_research_jobs' in tables:
            result['latest_by_project']=dict(db.execute('SELECT status,count(*) FROM desktop_research_jobs GROUP BY status'))
            result['expired_jobs']=scalar("SELECT count(*) FROM desktop_research_jobs WHERE status='running' AND deadline<=unixepoch()")
            result['oldest_active_seconds']=scalar("""SELECT coalesce(max(unixepoch()-u.started),0)
                FROM desktop_research_jobs j JOIN desktop_research_usage u USING(project_id,attempt)
                WHERE j.status='running'""")
        if 'credit_entries' in tables:
            result['held']=scalar("SELECT coalesce(-sum(amount),0) FROM credit_entries WHERE kind IN ('hold','release')")
            result['credit_reviews']=scalar('SELECT count(*) FROM credit_review')
            result['negative_lots']=scalar('SELECT count(*) FROM (SELECT owner,lot FROM credit_entries GROUP BY owner,lot HAVING sum(amount)<0)')
        if 'provider_spend' in tables:
            result['monthly_exposure_microusd']=budget.month_used(db)
            result['remaining_local_microusd']=budget.monthly_limit()-result['monthly_exposure_microusd']
            result['missing_receipts']=scalar("SELECT count(*) FROM apify_budget_runs WHERE actual IS NULL")
        if 'mcp_requests' in tables:
            result['uncertain']=scalar("SELECT count(*) FROM mcp_requests WHERE status='uncertain'")
        if 'release_slots' in tables:
            result['review']=scalar("SELECT count(*) FROM payment_review WHERE resolved IS NULL")
            result['unprocessed']=scalar("SELECT count(*) FROM payment_inbox LEFT JOIN events ON event=events.id WHERE events.id IS NULL")
            result['missing_license']=scalar("SELECT count(*) FROM release_slots LEFT JOIN licenses USING(session_id) WHERE issued_at IS NOT NULL AND licenses.session_id IS NULL")
            result['undelivered']=scalar("SELECT count(*) FROM release_slots LEFT JOIN delivery_claims USING(session_id) WHERE issued_at IS NOT NULL AND delivery_claims.session_id IS NULL")
            result['uncertain_orders']=scalar("SELECT count(*) FROM release_slots WHERE claim_hash IS NOT NULL AND session_id IS NULL")
        return result


def repair(path,action,ticket):
    if not re.fullmatch(r'[A-Z]+-[0-9]{1,10}',ticket or ''):
        raise ValueError('Supply a ticket reference such as OPS-42')
    if action not in ('expire','receipts') or not Path(path).is_file():
        raise ValueError('Select an existing ledger')
    if action=='receipts' and (not Path(path).samefile(budget.budget_path()) or not os.getenv('APIFY_TOKEN')):
        raise ValueError('Check provider ledger and credentials')
    with closing(sqlite3.connect(path,timeout=10)) as db:
        db.row_factory=sqlite3.Row
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS support_actions(ticket TEXT,action TEXT,started INTEGER,finished INTEGER)')
            audit=db.execute('INSERT INTO support_actions VALUES(?,?,unixepoch(),NULL)',(ticket,action)).lastrowid
        with db:
            if action=='expire':
                from desktop_research import expire
                db.execute('BEGIN IMMEDIATE')
                for row in db.execute("SELECT * FROM desktop_research_jobs WHERE status='running' AND deadline<=?",(time.time(),)).fetchall():
                    expire(db,row)
            else:
                from native_conversations import credential_fingerprint
                owner=credential_fingerprint()
                runs=db.execute("""SELECT run_id FROM apify_budget_runs r JOIN provider_spend s
                    ON s.id=r.reservation WHERE actual IS NULL AND owner=? ORDER BY s.created LIMIT 50""",(owner,)).fetchall()
                for run, in runs:
                    if not re.fullmatch('[a-zA-Z0-9]+',run):
                        continue
                    response=httpx.get('https://api.apify.com/v2/actor-runs/'+run,
                        headers={'Authorization':'Bearer '+os.environ['APIFY_TOKEN']},
                        trust_env=False,follow_redirects=False,timeout=6)
                    if response.status_code!=200:
                        continue
                    budget.settle_run(run,owner,response.json()['data'])
            db.execute('UPDATE support_actions SET finished=unixepoch() WHERE rowid=?',(audit,))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger',type=Path)
    parser.add_argument('--repair',choices=['expire','receipts'])
    parser.add_argument('--ticket')
    args=parser.parse_args()
    if args.repair:
        repair(args.ledger,args.repair,args.ticket)
    print(json.dumps(inspect(args.ledger),indent=2))
