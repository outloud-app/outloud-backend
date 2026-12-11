"""Durable monthly reservations and provider settlement."""
import os
import re
import sqlite3
import time
import uuid
from collections import Counter
from threading import Lock
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
from functools import wraps
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from pathlib import Path


class BudgetExceeded(Exception):
    def __init__(self, message='Research spending limit reached.'):
        super().__init__(message)
        self.lane = _lane.get()
        denials = _denials.get()
        if denials is not None:
            with _denial_lock:
                denials[self.lane] += 1


class RefreshBudgetExceeded(BudgetExceeded):
    pass


_market = ContextVar('provider_market', default='unassigned')
_evaluation_hold = ContextVar('evaluation_budget_hold', default=None)
_lane = ContextVar('provider_lane', default='shared')
_audit = ContextVar('provider_audit_project', default=None)
_denials = ContextVar('provider_budget_denials', default=None)
_denial_lock = Lock()
APIFY_TERMINAL = {'SUCCEEDED', 'FAILED', 'ABORTED', 'TIMED-OUT'}


@contextmanager
def market_budget(key):
    token = _market.set(key or 'unassigned')
    try:
        yield
    finally:
        _market.reset(token)


@contextmanager
def track_budget_denials():
    denials = Counter()
    token = _denials.set(denials)
    try:
        yield denials
    finally:
        _denials.reset(token)


@contextmanager
def spend_scope(*, lane=None, audit_project=None):
    lane_token = _lane.set(lane or _lane.get())
    audit_token = _audit.set(audit_project or _audit.get())
    try:
        yield
    finally:
        _audit.reset(audit_token)
        _lane.reset(lane_token)


def project_market(project):
    if not callable(getattr(project,'model_dump',None)):
        return getattr(project,'category','') or 'unassigned'
    if getattr(project,'name','').startswith('Market ') and getattr(project,'problem',''):
        from research_retrieval import MARKET_PREFIX
        return MARKET_PREFIX+project.category+':'+project.name[7:]
    from research_retrieval import market_key
    return market_key(project)


def project_budget(function):
    @wraps(function)
    def run(project, *args, **kwargs):
        from research_retrieval import model_key
        identity=model_key(project) if callable(getattr(project,'model_dump',None)) else None
        with market_budget(project_market(project)), spend_scope(audit_project=_audit.get() or identity):
            return function(project, *args, **kwargs)
    return run


def submit(pool, function, *args):
    """Propagate the market to provider calls on a thread pool."""
    return pool.submit(copy_context().run, function, *args)


def budget_path():
    return os.environ.get('OUTLOUD_BUDGET_DB', str(Path(__file__).parent/'.data/provider-budget.sqlite3'))


def monthly_limit():
    return int(os.environ.get('OUTLOUD_MONTHLY_BUDGET_MICROUSD', '5000000'))


def market_limit():
    return int(os.environ.get('OUTLOUD_MARKET_BUDGET_MICROUSD', '2000000'))


def month_start():
    return datetime.now(timezone.utc).strftime('%Y-%m-01')


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS provider_spend(
        id TEXT PRIMARY KEY, provider TEXT, reserved INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP,
        market TEXT NOT NULL DEFAULT 'unassigned', settlement_kind TEXT, lane TEXT NOT NULL DEFAULT 'shared', audit_project TEXT)""")
    columns = {row[1] for row in db.execute('PRAGMA table_info(provider_spend)')}
    if 'market' not in columns:
        db.execute("ALTER TABLE provider_spend ADD COLUMN market TEXT NOT NULL DEFAULT 'unassigned'")
    if 'lane' not in columns:
        db.execute("ALTER TABLE provider_spend ADD COLUMN lane TEXT NOT NULL DEFAULT 'shared'")
    if 'audit_project' not in columns:
        db.execute('ALTER TABLE provider_spend ADD COLUMN audit_project TEXT')
    if 'settlement_kind' not in columns:
        db.execute('ALTER TABLE provider_spend ADD COLUMN settlement_kind TEXT')
    db.execute("""CREATE TABLE IF NOT EXISTS evaluation_budget_holds(
        id TEXT PRIMARY KEY, market TEXT NOT NULL, remaining INTEGER NOT NULL, expires REAL NOT NULL, audit_project TEXT)""")
    if 'audit_project' not in {row[1] for row in db.execute('PRAGMA table_info(evaluation_budget_holds)')}:
        db.execute('ALTER TABLE evaluation_budget_holds ADD COLUMN audit_project TEXT')
    db.execute("""CREATE TABLE IF NOT EXISTS apify_budget_runs(
        run_id TEXT PRIMARY KEY, reservation TEXT UNIQUE NOT NULL, owner TEXT NOT NULL, actual INTEGER)""")


def month_used(db, market=None):
    # Historical corrections can have been entered in a different month from
    # their original reservation. Attribute them to the original call.
    return db.execute("""SELECT COALESCE(SUM(s.reserved),0) FROM provider_spend s
        LEFT JOIN provider_spend origin ON origin.id=substr(s.id,9) AND s.id LIKE 'settled:%'
        WHERE COALESCE(origin.created,s.created)>=?
        AND (? IS NULL OR COALESCE(origin.market,s.market)=?)""", (month_start(), market, market)).fetchone()[0]


def check_capacity(db, amount, market, monthly):
    now = time.time()
    db.execute('DELETE FROM evaluation_budget_holds WHERE expires<=?', (now,))
    held, market_held = db.execute("""SELECT COALESCE(SUM(remaining),0),
        COALESCE(SUM(CASE WHEN market=? THEN remaining ELSE 0 END),0)
        FROM evaluation_budget_holds""", (market,)).fetchone()
    if month_used(db) + held + amount > monthly:
        raise BudgetExceeded('The monthly research budget is reserved or spent.')
    if market != 'unassigned' and month_used(db, market) + market_held + amount > market_limit():
        raise BudgetExceeded('This market reached its monthly research budget.')
    audit_project = _audit.get()
    ceiling = os.environ.get('OUTLOUD_AUDIT_PROJECT_MICROUSD')
    if audit_project and ceiling is not None:
        spent = db.execute('SELECT COALESCE(SUM(reserved),0) FROM provider_spend WHERE audit_project=?',
                           (audit_project,)).fetchone()[0]
        earmarked = db.execute('SELECT COALESCE(SUM(remaining),0) FROM evaluation_budget_holds WHERE audit_project=?',
                                (audit_project,)).fetchone()[0]
        if spent + earmarked + amount > int(ceiling):
            raise RefreshBudgetExceeded('This audit project reached its spend limit.')
    # A bounded audit can impose another cap on provider calls across markets.
    window = os.environ.get('OUTLOUD_RESERVATION_START_ROWID')
    maximum = os.environ.get('OUTLOUD_GROSS_RESERVATION_MICROUSD')
    if window is not None or maximum is not None:
        if window is None or maximum is None or not window.isdecimal() or not maximum.isdecimal():
            raise RefreshBudgetExceeded('The refresh reservation limit is unavailable.')
        gross = db.execute("""SELECT COALESCE(SUM(reserved),0) FROM provider_spend
            WHERE rowid>? AND reserved>0 AND settlement_kind IS NULL""", (int(window),)).fetchone()[0]
        if gross + held + amount > int(maximum):
            raise RefreshBudgetExceeded('The refresh reservation limit has been reached.')


@contextmanager
def hold_evaluation(amount):
    """Earmark initial review capacity atomically before collection starts."""
    path = budget_path()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    identifier = uuid.uuid4().hex
    with sqlite3.connect(path, timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        setup(db)
        check_capacity(db, amount, _market.get(), monthly_limit())
        db.execute('INSERT INTO evaluation_budget_holds(id,market,remaining,expires,audit_project) VALUES(?,?,?,?,?)',
                   (identifier, _market.get(), amount, time.time()+1800, _audit.get()))
    token = _evaluation_hold.set(identifier)
    try:
        yield
    finally:
        _evaluation_hold.reset(token)
        with sqlite3.connect(path, timeout=10) as db:
            db.execute('DELETE FROM evaluation_budget_holds WHERE id=?', (identifier,))


def reserve(path, provider, maximum_microusd, ceiling_microusd=None):
    if type(maximum_microusd) is not int or maximum_microusd <= 0:
        raise ValueError('Invalid reservation')
    monthly = monthly_limit() if ceiling_microusd is None else ceiling_microusd
    market = _market.get()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path, timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        setup(db)
        if provider == 'gemini' and _evaluation_hold.get():
            hold = db.execute('SELECT remaining FROM evaluation_budget_holds WHERE id=? AND market=? AND expires>?',
                              (_evaluation_hold.get(), market, time.time())).fetchone()
            if hold:
                consumed = min(hold[0], maximum_microusd)
                db.execute('UPDATE evaluation_budget_holds SET remaining=remaining-? WHERE id=?',
                           (consumed, _evaluation_hold.get()))
        if provider == 'x-api-search':
            project=_audit.get()
            if not project:
                raise BudgetExceeded('Official X reads require a project spend scope.')
            used=db.execute("""SELECT COALESCE(SUM(reserved),0) FROM provider_spend
                WHERE audit_project=? AND provider IN ('x-api-search','x-api-search-settlement') AND created>=?""",
                (project,month_start())).fetchone()[0]
            x_cap=int(os.getenv('OUTLOUD_X_PROJECT_BUDGET_MICROUSD','200000'))
            if used+maximum_microusd>x_cap:
                raise BudgetExceeded('The project reached its official X search budget.')
        check_capacity(db, maximum_microusd, market, monthly)
        identifier = uuid.uuid4().hex
        db.execute('INSERT INTO provider_spend(id,provider,reserved,market,lane,audit_project) VALUES(?,?,?,?,?,?)',
                   (identifier, provider, maximum_microusd, market, _lane.get(), _audit.get()))
        return identifier


def bind_run(reservation, run_id, owner):
    if reservation:
        with sqlite3.connect(budget_path(), timeout=10) as db:
            db.execute('BEGIN IMMEDIATE')
            setup(db)
            db.execute('INSERT INTO apify_budget_runs(run_id,reservation,owner) VALUES(?,?,?)',
                       (run_id, reservation, owner))


def record_settlement(db, reservation, actual, kind):
    # Keep the original reservation for gross audit caps. A receipt larger
    # than the reserve is still a debit and can block future authorizations.
    db.execute("""INSERT OR IGNORE INTO provider_spend(id,provider,reserved,created,market,settlement_kind,lane,audit_project)
        SELECT 'settled:'||id,provider||'-settlement',?-reserved,created,market,?,lane,audit_project
        FROM provider_spend WHERE id=?""", (actual, kind, reservation))


def settle_reservation(reservation, actual, kind):
    if not reservation or type(actual) is not int or actual < 0:
        return
    with sqlite3.connect(budget_path(), timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        setup(db)
        record_settlement(db, reservation, actual, kind)


def release(reservation):
    settle_reservation(reservation, 0, 'released')


def micros(dollars):
    return int((dollars * 1_000_000).to_integral_value(rounding=ROUND_CEILING))


def settle_run(run_id, owner, receipt, *, refresh=False):
    value = receipt.get('usageTotalUsd')
    if (receipt.get('status') not in APIFY_TERMINAL or receipt.get('id') != run_id
            or type(value) not in (int, float)):
        return
    cost = Decimal(str(value))
    if not cost.is_finite() or cost < 0:
        return
    actual = micros(cost)
    with sqlite3.connect(budget_path(), timeout=10) as db:
        db.execute('BEGIN IMMEDIATE')
        setup(db)
        run = db.execute('SELECT reservation,actual FROM apify_budget_runs WHERE run_id=? AND owner=?',
                         (run_id, owner)).fetchone()
        if not run:
            return
        reservation, previous = run
        if previous is None:
            record_settlement(db, reservation, actual, 'apify_receipt')
        elif refresh and actual > previous:
            # Delayed metering can revise a terminal receipt upward. Retain its original time and attribution.
            db.execute("UPDATE provider_spend SET reserved=reserved+? WHERE id=? AND settlement_kind='apify_receipt'",
                       (actual-previous, 'settled:'+reservation))
        else:
            return
        db.execute('UPDATE apify_budget_runs SET actual=? WHERE run_id=?', (actual, run_id))


def refresh_audit_apify_receipts():
    """Refresh linked receipts for this audit brief without starting any actors."""
    project = _audit.get()
    token = os.environ.get('APIFY_TOKEN')
    if not project or not token or not Path(budget_path()).is_file():
        return
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    from native_conversations import credential_fingerprint

    owner = credential_fingerprint()
    with sqlite3.connect(budget_path(), timeout=10) as db:
        setup(db)
        runs = db.execute("""SELECT r.run_id FROM apify_budget_runs r
            JOIN provider_spend s ON r.reservation=s.id
            WHERE r.owner=? AND r.actual IS NULL AND s.audit_project=?
            ORDER BY s.reserved DESC LIMIT 20""", (owner, project)).fetchall()

    def read(run_id):
        if not re.fullmatch(r'[A-Za-z0-9]+', run_id):
            return
        try:
            response = httpx.get('https://api.apify.com/v2/actor-runs/'+run_id,
                                 headers={'Authorization':'Bearer '+token}, timeout=5, follow_redirects=False)
            response.raise_for_status()
            receipt = response.json().get('data')
        except (httpx.HTTPError, ValueError, AttributeError):
            return
        if isinstance(receipt, dict):
            settle_run(run_id, owner, receipt)

    if runs:
        with ThreadPoolExecutor(max_workers=4) as workers:
            list(workers.map(read, (row[0] for row in runs)))


def gemini_rates(model):
    """Standard text rates in USD per million tokens (input, cached input, output)."""
    if model == 'gemini-3.8-flash':
        rates = ('0.75', '0.075', '3.75') if month_start() < '2027-01-01' else ('1.50', '0.15', '7.50')
    else:
        rates = {
            'gemini-3.1-flash-lite': ('0.25', '0.025', '1.50'),
            'gemini-3.5-flash-lite': ('0.30', '0.03', '2.50'),
            'gemini-embedding-001': ('0.15', '0.15', '0'),
        }.get(model)
    return tuple(map(Decimal, rates)) if rates else None


def settle_gemini(reservation, model, data):
    # Google reports tokens. Standard list-rate cost excludes account-specific
    # free tier, negotiated rates and credits; keep the provenance in the ledger.
    rates = gemini_rates(model)
    usage = data.get('usageMetadata') if isinstance(data, dict) else None
    if not reservation or not rates or not isinstance(data,dict):
        return
    feedback = data.get('promptFeedback') or {}
    candidates = data.get('candidates') or []
    finish = candidates[0].get('finishReason') if candidates and isinstance(candidates[0],dict) else None
    if (not candidates and isinstance(feedback,dict) and feedback.get('blockReason')
            or finish and finish not in ('STOP','MAX_TOKENS','CONTINUATION','SAFETY')):
        release(reservation)
        return
    if not isinstance(usage,dict) or 'promptTokenCount' not in usage:
        return
    prompt, cached, output, thoughts, tools = (
        usage.get(key, 0) for key in ('promptTokenCount', 'cachedContentTokenCount',
            'candidatesTokenCount', 'thoughtsTokenCount', 'toolUsePromptTokenCount')
    )
    if any(type(count) is not int or count < 0 for count in (prompt, cached, output, thoughts, tools)) or cached > prompt:
        return
    if 'totalTokenCount' in usage and usage['totalTokenCount'] != prompt + output + thoughts + tools:
        return
    if finish=='SAFETY':output=thoughts=0
    actual = (prompt - cached + tools) * rates[0] + cached * rates[1] + (output + thoughts) * rates[2]
    settle_reservation(reservation, int(actual.to_integral_value(rounding=ROUND_CEILING)), 'gemini_usage')
