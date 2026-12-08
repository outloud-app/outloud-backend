"""Conservative lifetime spend reservations. Failed/uncertain calls keep their reservation."""
import os
import sqlite3
import uuid
from pathlib import Path

class BudgetExceeded(Exception):pass

class RefreshBudgetExceeded(BudgetExceeded):pass

# Approved 21 November: native validation may reserve up to $100 in total.
# Per-process configuration may impose a lower ceiling, never a higher one.
APPROVED_CEILING_MICROUSD=100_000_000

def reserve(path,provider,maximum_microusd,ceiling_microusd=5_000_000):
    if not isinstance(maximum_microusd,int) or maximum_microusd<=0:raise ValueError('Invalid reservation')
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path,timeout=10) as db:
        db.execute('CREATE TABLE IF NOT EXISTS provider_spend(id TEXT PRIMARY KEY,provider TEXT,reserved INTEGER,created TEXT DEFAULT CURRENT_TIMESTAMP)')
        db.execute('BEGIN IMMEDIATE')
        used=db.execute('SELECT COALESCE(SUM(reserved),0) FROM provider_spend').fetchone()[0]
        if used+maximum_microusd>min(ceiling_microusd,APPROVED_CEILING_MICROUSD):raise BudgetExceeded('The approved evaluation budget is reserved or spent. Paid research is paused.')
        # A bounded validation run may recycle confirmed Actor savings while retaining
        # a separate, hard maximum on its gross reservations, including concurrent calls.
        window = os.environ.get('OUTLOUD_RESERVATION_START_ROWID')
        maximum = os.environ.get('OUTLOUD_GROSS_RESERVATION_MICROUSD')
        if window is not None or maximum is not None:
            if window is None or maximum is None or not window.isdecimal() or not maximum.isdecimal():
                raise RefreshBudgetExceeded('The refresh reservation limit is unavailable.')
            gross = db.execute('SELECT COALESCE(SUM(reserved),0) FROM provider_spend '
                               'WHERE rowid>? AND reserved>0', (int(window),)).fetchone()[0]
            if gross + maximum_microusd > int(maximum):
                raise RefreshBudgetExceeded('The refresh reservation limit has been reached.')
        identifier=uuid.uuid4().hex
        db.execute('INSERT INTO provider_spend(id,provider,reserved) VALUES(?,?,?)',(identifier,provider,maximum_microusd))
        return identifier


def budget_path():
    return os.environ.get('OUTLOUD_BUDGET_DB', str(Path(__file__).parent/'.data/provider-budget.sqlite3'))


def bind_run(reservation, run_id, owner):
    """Bind the start response to its local reservation before later polling."""
    if not reservation:
        return
    with sqlite3.connect(budget_path(), timeout=10) as db:
        db.execute('CREATE TABLE IF NOT EXISTS apify_budget_runs('
                   'run_id TEXT PRIMARY KEY,reservation TEXT UNIQUE NOT NULL,owner TEXT NOT NULL,actual INTEGER)')
        db.execute('INSERT INTO apify_budget_runs(run_id,reservation,owner) VALUES(?,?,?)',
                   (run_id, reservation, owner))


def settle_run(run_id, owner, receipt):
    from decimal import Decimal, ROUND_CEILING
    value = receipt.get('usageTotalUsd')
    if (receipt.get('status') != 'SUCCEEDED' or receipt.get('id') != run_id
            or isinstance(value, bool) or not isinstance(value, (int, float))):
        return
    cost = Decimal(str(value))
    if not cost.is_finite() or cost < 0:
        return
    actual = int((cost * 1_000_000).to_integral_value(rounding=ROUND_CEILING))
    with sqlite3.connect(budget_path(), timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='apify_budget_runs'").fetchone():
            return
        run = db.execute('SELECT s.id,s.reserved,s.provider FROM apify_budget_runs r JOIN provider_spend s '
                         'ON s.id=r.reservation WHERE r.run_id=? AND r.owner=? AND r.actual IS NULL',
                         (run_id, owner)).fetchone()
        if not run or actual > run[1]:
            return
        db.execute('UPDATE apify_budget_runs SET actual=? WHERE run_id=?', (actual, run_id))
        if actual < run[1]:
            db.execute('INSERT INTO provider_spend(id,provider,reserved) VALUES(?,?,?)',
                       ('settled:'+run[0], run[2]+'-settlement', actual-run[1]))
