#!/usr/bin/env python3
"""Measure the native pipeline with real sources and an isolated provider budget."""
import argparse
from collections import Counter
from contextlib import nullcontext
from html import escape
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import shlex
import sqlite3
import sys
import time
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'research'))
NAIROBI = ZoneInfo('Africa/Nairobi')
LANES = {'discover':'For You','competitors':'Competitors','conversations':'Conversations'}
TIERS = ('exact','adjacent','category')
FLOOR = 15
MAX_BUDGET = Decimal('15')
PROJECT_MICROUSD = 1_500_000
CASES = (
    ('Bible app','books','Finding relevant Bible passages and keeping a daily scripture reading plan',
     'A Bible study app with passage search, verse notes, bookmarks and daily scripture reading plans.',
     ['Bible study','scripture reading plan','Bible verse notes'],['YouVersion','Bible Gateway','Logos Bible Study']),
    ('Notes app','productivity','Capturing notes quickly and finding them again across devices',
     'A notes app for capturing, organizing, linking, searching and syncing personal notes.',
     ['note taking','note organization','syncing notes'],['Obsidian','Bear','Joplin']),
    ('Calorie tracker','fitness','Logging food and estimating calories without tedious manual entry',
     'A food diary for logging meals and tracking calories and macros, with photo entry and nutrition lookup.',
     ['calorie tracking','food logging','meal calorie estimate'],['MyFitnessPal','Cronometer','Lose It!']),
    ('Dating app','dating','Finding compatible local dates and starting meaningful conversations',
     'A dating app that matches people by interests and relationship goals and suggests personalized conversation starters.',
     ['dating app matches','dating conversation starters','compatible dates'],['Hinge','Bumble','Tinder']),
    ('Trading analysis app','finance','Monitoring chart setups and finding reliable technical analysis alerts',
     'A trading analysis app offering watchlists, technical chart indicators, backtesting and price alerts.',
     ['chart alerts','technical analysis','stock scanners'],['TradingView','TrendSpider','thinkorswim']),
    ('Productivity app','productivity','Organizing daily tasks and easily rescheduling unfinished work',
     'A task planner with a prioritized daily agenda, reminders and automatic rescheduling of unfinished tasks.',
     ['daily task planning','reschedule tasks','task reminders'],['Todoist','TickTick','Things']),
    ('Ceramics studio scheduler','art-design','Scheduling shared pottery kilns and managing studio member bookings',
     'A ceramics studio scheduler for reserving kiln slots, managing firing queues and booking shared pottery equipment.',
     ['kiln booking','firing queue','pottery studio scheduling'],['Kiln Fire']),
    ('Pet-sitting marketplace','lifestyle','Finding a trustworthy pet sitter and arranging reliable care',
     'A pet-sitting marketplace with verified sitter profiles, scheduling and updates during pet care visits.',
     ['pet sitter booking','finding dog sitters','pet sitting platform'],['Rover','Wag!','Pawshake']),
    ('Language-learning app','learning','Practicing speaking and remembering vocabulary in a new language',
     'A language-learning app with speaking practice, pronunciation feedback and spaced repetition vocabulary review.',
     ['language speaking practice','pronunciation feedback','vocabulary review'],['Duolingo','Babbel','Busuu']),
    ('Freelance invoicing tool','business','Sending freelance invoices and following up on overdue client payments',
     'A freelance invoicing tool for creating invoices, tracking outstanding balances and sending payment reminders.',
     ['overdue invoices','freelance invoicing','client payment reminders'],['Wave','FreshBooks','Invoice Ninja']),
)


def load_private_config():
    path = Path.home()/'.config/outloud/research.env'
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        name, sep, value = line.strip().removeprefix('export ').partition('=')
        if sep:
            parts = shlex.split(value, comments=True)
            os.environ.setdefault(name.strip(), parts[0] if parts else '')


def capture_corpus(source, target):
    if source.is_file():
        with sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True) as original, sqlite3.connect(target) as copy:
            original.backup(copy)


def spend(project):
    from provider_budget import budget_path
    if not Path(budget_path()).exists():
        return {}
    with sqlite3.connect(budget_path(), timeout=10) as db:
        spends = db.execute("""SELECT s.lane,COALESCE(a.settlement_kind,'unsettled'),SUM(s.reserved+COALESCE(a.reserved,0))
            FROM provider_spend s LEFT JOIN provider_spend a ON a.id='settled:'||s.id
            WHERE s.audit_project=? AND s.settlement_kind IS NULL
            GROUP BY s.lane,a.settlement_kind""", (project,)).fetchall()
    totals = {}
    for lane, kind, amount in spends:
        totals.setdefault(lane, {})[kind] = amount
    return totals


def apify_capacity_blocked(report):
    retrieval=report.get('retrieval',{})
    probe=retrieval.get('x_canary') or {}
    return (report.get('acquisition_blocker')=='apify_monthly_capacity'
            or any(item.get('reason')=='NativeCapacityUnavailable' for item in [probe,*probe.get('earlier_probes',[])])
            or any(item.get('error_type')=='NativeCapacityUnavailable' for item in retrieval.get('native_collections',[]))
            or any(item.get('reason')=='NativeCapacityUnavailable'
                   for item in retrieval.get('competitor_accounts',{}).get('unavailable',[])))


def stopped_record(name, blocker='apify_monthly_capacity'):
    from research_providers import gemini_limits
    message={'apify_monthly_capacity':'Apify monthly account allowance reached.',
             'gemini_daily_quota':'Configured Gemini models reached their daily evaluation quotas.'}[blocker]
    return {'name':name, 'report':{'acquisition_blocker':blocker}, 'error':message,
            'spend':{}, 'gemini':{}, 'gemini_limits':gemini_limits(),
            'conversation_evidence':[], 'accepted_conversations':{}}


def preflight():
    from native_conversations import canary
    from provider_budget import refresh_audit_apify_receipts, spend_scope
    name='Shared native capacity check'
    with spend_scope(audit_project=name):
        outcome=canary()
        refresh_audit_apify_receipts()
    return {'x_canary':outcome,'spend':spend(name)}


def measure(case, *, x_health=None, full_evidence=False):
    from app import Project
    from live_discovery import ResearchUnavailable, research_live
    from provider_budget import refresh_audit_apify_receipts, spend_scope, track_budget_denials
    from research_providers import gemini_limits, gemini_run_metrics, review_evidence
    name,category,problem,description,keywords,competitors = case
    project = Project(name=name, category=category, problem=problem, description=description, keywords=keywords,
                      competitors=competitors, platform='Web', status='launched')
    accepted={}
    published=[]
    started=time.monotonic()
    first_useful=None
    def progress(snapshot):
        nonlocal first_useful
        if first_useful is None and (snapshot.get('discover') or snapshot.get('conversations')):
            first_useful=round(time.monotonic()-started,2)
    with spend_scope(audit_project=name), track_budget_denials() as denials, gemini_run_metrics() as gemini, review_evidence(full_evidence or name=='Calorie tracker',all_lanes=full_evidence) as trace:
        try:
            output = research_live(project,on_progress=progress,x_health=x_health)
            report = output['quality_report']
            accepted={row['url']:row['match_tier'] for row in output['conversations']}
            published=[row for lane in ('discover','conversations') for row in output[lane]]
            if published:
                progress(output)
            error = None
        except ResearchUnavailable as failure:
            report = failure.quality_report
            error = str(failure)
        except Exception as failure:
            report = {}
            error = type(failure).__name__
        if os.getenv('OUTLOUD_RESEARCH_FORCE_LIVE')=='1':
            refresh_audit_apify_receipts()
    samples={}
    for row in sorted(published,key=lambda row:row['url']):
        lane=row['intent']
        if len(samples.setdefault(lane,[]))<4:
            samples[lane].append({'url':row['url'],'tier':row['match_tier'],'platform':row['platform'],
                'evidence':(row.get('evaluation') or {}).get('evidence_quote','')})
    return {'name':name, 'report':report, 'error':error, 'spend':spend(name), 'budget_denials':dict(denials),
            'gemini':gemini, 'gemini_limits':gemini_limits(),
            'conversation_evidence':[row for row in trace.values() if row['platform'] in ('Reddit','X')],
            **({'review_evidence':list(trace.values()),'published':[
                {field:row[field] for field in ('id','url','intent','match_tier','platform')} for row in published]}
                if full_evidence else {}),
            'accepted_conversations':accepted,'samples':samples,'elapsed_seconds':round(time.monotonic()-started,2),
            'first_useful_seconds':first_useful}


def currency(amount):
    return f'${amount/1_000_000:.4f}'


def rate(numerator, denominator):
    return f'{numerator}/{denominator} ({numerator/denominator:.1%})' if denominator else '—'


def cost_cell(spend_by_kind):
    return ' / '.join(currency(spend_by_kind.get(kind,0)) for kind in ('apify_receipt','gemini_usage','x_api_usage','unsettled'))


def table_text(value):
    return escape(' '.join(str(value or '').split()),quote=False).replace('|','&#124;').replace('[','&#91;').replace(']','&#93;')


def render_funnel(report):
    retrieval=report.get('retrieval',{})
    lines=[]
    if context:=report.get('product_context'):
        lines.extend([
            f'Customer problem ({table_text(context["problem_source"])}) · {table_text(context["customer_problem"])}',
            f'Customer job · {table_text(context["product_job"])}',
            'Supported capabilities · '+(', '.join(map(table_text,context['features'])) or 'none evidenced'),
            'Problem groups · '+(', '.join(map(table_text,context['problem_groups']+context['secondary_problems'])) or 'none evidenced'),
        ])
        if uncertain:=context.get('uncertain'):
            lines.append('Unverified inferences · '+table_text(', '.join(value for values in uncertain.values() for value in values)))
    if provider:=report.get('provider_configuration'):
        lines.append('Provider configuration · '+', '.join(f'{key}={str(value).lower()}' for key,value in provider.items())+'.')
    if stop:=report.get('stopping_condition'):
        lines.append('Stopping condition · '+table_text(stop)+'.')
    if corpus:=retrieval.get('corpus'):
        lines.append('Corpus · '+', '.join(f'{key.replace("_"," ")} {value}' for key,value in corpus.items())+'.')
    if funnel:=retrieval.get('lane_funnel'):
        lines.extend(['','| Lane | Raw rows | Normalized rows | Unique originals | Initial shortlist | Completed reviews | Missing | Queued | Qualified | Published |',
                    '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|'])
        for lane,data in funnel.items():
            verdicts=report.get('missing_verdicts',{}).get('lanes',{}).get(lane,{})
            raw=data['raw_rows'] if data['raw_rows'] is not None else '—'
            if data['responses_without_raw_count']:
                raw=f'{raw} ({data["responses_without_raw_count"]} responses uncounted)'
            cells=[LANES[lane],raw,data['normalized_rows'],data['unique_originals'],data['shortlisted'],
                   verdicts.get('completed',0),verdicts.get('missing',0),verdicts.get('queued',0),data['qualified'],data['published']]
            lines.append('| '+' | '.join(map(str,cells))+' |')
        for lane,data in funnel.items():
            for gate,reasons in data['rejections'].items():
                if reasons:
                    lines.append(f'- {LANES[lane]} {gate} rejections · '+', '.join(
                        f'{table_text(reason).rstrip(".")} ({count})' for reason,count in sorted(reasons.items(),key=lambda item:-item[1]))+'.')
    if retrieval:
        lines.extend(['','Suggested communities · '+(', '.join(map(table_text,retrieval.get('suggested_communities',[]))) or 'none')+'.',
                      'Attempted communities · '+(', '.join(map(table_text,retrieval.get('searched_communities',[]))) or 'none')+'.'])
    accounts=retrieval.get('competitor_accounts',{})
    collections=retrieval.get('native_collections',[])
    names=list(dict.fromkeys([*accounts.get('competitors_given',[]),*accounts.get('competitors_discovered',[]),
        *(name for row in collections for name in row.get('competitors_identified',[]))]))
    verified=[*accounts.get('accounts_verified',[]),*(account for row in collections for account in row.get('accounts_verified',[]))]
    if names:
        lines.append('Competitors considered · '+', '.join(map(table_text,names))+'.')
    if verified:
        lines.append('Verified accounts · '+', '.join(dict.fromkeys(
            f'{table_text(item["competitor"])} / {table_text(item["platform"])} / @{table_text(item["handle"])}'
            for item in verified))+'.')
    for query in retrieval.get('source_discovery',{}).get('executed_queries',[]):
        lines.append(f'- Source discovery · {table_text(query)}')
    for attempt in collections:
        query=(', '.join(attempt.get('phrases') or []) or attempt.get('query') or attempt.get('seed_url') or attempt.get('competitor') or '')
        if query or attempt.get('error_type'):
            label=LANES.get(attempt.get('lane'), 'Shared')
            status=table_text(attempt.get('error_type') or attempt['status'])
            lines.append(f'- {label} / {table_text(attempt["platform"])} · {table_text(query)} · {status}, {attempt["returned"]} accepted by normalization.')
    failures=Counter()
    for failure in report.get('evaluation_failures',[]):
        lanes=failure.get('lanes') or {failure.get('lane','shared'):failure.get('sources',0)}
        for lane,count in lanes.items():
            failures[lane,failure['type']]+=count
    for (lane,kind),count in sorted(failures.items()):
        lines.append(f'- {LANES.get(lane,lane)} evaluation · {table_text(kind)} ({count} candidate reviews).')
    return lines


def calorie_evidence(record):
    report=record['report']
    accepted=record['accepted_conversations']
    reasons={}
    for rejection in report.get('rejected',[]):
        reasons.setdefault(rejection['id'],set()).add(rejection['reason'])
    retrieval=report.get('retrieval',{})
    queries=retrieval.get('conversation_source_queries',{})
    canary=retrieval.get('x_canary') or {}
    stats=Counter()
    table=[]
    for row in sorted(record['conversation_evidence'],key=lambda row:(not bool(row['verdict']),row['url'])):
        verdict=row['verdict'] or {}
        why=sorted(reasons.get(row['id'],()))
        if tier:=accepted.get(row['url']):
            label='Accepted '+tier
            group='Published'
            why=[]
        elif not verdict:
            label='Pending'
            group='Missing verdict'
            why=['No usable verdict after the review attempts.']
        elif verdict.get('intent')=='irrelevant':
            label='Rejected'
            group='Problem mismatch'
            why=why or ['The semantic reviewer found no relevant problem match.']
        elif verdict.get('intent')!='audience_problem':
            label='Outside Conversations'
            group='Different intent'
        elif why:
            label='Rejected'
            group='Publication gate'
        elif row.get('platform')=='X' and canary and canary['status']!='healthy':
            label='Excluded from Reddit-only result'
            group='X unavailable'
            why=['X originals from the corpus are outside this rerun’s Conversations results.']
        else:
            label='Reviewed'
            group='Unpublished without a recorded rejection'
            why=['The run recorded no individual publication decision for this result.']
        stats[group]+=1
        notes=' '.join(dict.fromkeys([*why,verdict.get('reason') or ''])).strip()
        source=', '.join(query for query,ids in queries.items() if row['id'] in ids) or 'Corpus or unrecorded query'
        table.append(f"| [{table_text(row['title'])}](<{row['url']}>) | {table_text(source)} | {label} | {table_text(notes)} |")
    return [
        '## Calorie tracker Conversations diagnosis','',
        'The previous audit reported 4 accepted Conversations, 30 reviewed Conversation-routed posts, and 26 semantic problem-match rejections across the run. '
        'That report preserved aggregate counts. Its temporary database was deleted, so the 26 individual decisions and their lane assignments cannot be recovered. '
        'The table records the originals and decisions from this rerun.', '',
        *[f'- {name} · {count}' for name,count in sorted(stats.items())], '',
        '| Original post | Acquisition query | Decision | Recorded reason |',
        '|---|---|---|---|', *table, ''
    ]


def render(records, *, day, live, budget, prior_bound, finished, total_cases=len(CASES),cold_start=False,
           shared_preflight=None, per_project=None):
    totals = {}
    for record in records:
        for lane in record['spend'].values():
            for kind,value in lane.items():
                totals[kind] = totals.get(kind,0)+value
    if shared_preflight:
        for lane in shared_preflight['spend'].values():
            for kind,value in lane.items():
                totals[kind]=totals.get(kind,0)+value
    preflight_blocked=bool(shared_preflight and apify_capacity_blocked({'retrieval':shared_preflight}))
    if per_project is None:
        per_project=budget//total_cases if cold_start else min(PROJECT_MICROUSD,budget//total_cases)
    blocked=[record['name'] for record in records if apify_capacity_blocked(record['report'])]
    unmeasured=[record['name'] for record in records if record['error'] and 'tier_counts' not in record['report']]
    capacity_unmeasured=[name for name in unmeasured if name in blocked]
    lines = [f'# Research volume verification · {day}', '',
        f'Apify account allowance reached · {len(capacity_unmeasured)} briefs without a result.' if finished and blocked else
        f'{"Completed" if finished else "In progress"} · {len(records)}/{total_cases} project outcomes recorded.',
        '', ('The shared provider check stopped the audit before any project collection or evaluation.'
             if preflight_blocked else 'The verifier used the application research entry point. '
             + ('Each project used its own empty provider store.' if cold_start else 'The run used an isolated copy of the local corpus.')
             + (' New collection and evaluation were enabled.' if live else ' Paid execution was disabled.')),
        '', f'Total incremental spend · {currency(totals.get("apify_receipt",0))} Apify receipts, '
        f'{currency(totals.get("gemini_usage",0))} Gemini token usage at standard rates, '
        f'{currency(totals.get("x_api_usage",0))} official X usage at published rates, '
        f'{currency(totals.get("unsettled",0))} outstanding reservations. Maximum authorized for this run was {currency(budget)}.',
        '', (f'An earlier partial audit used up to {currency(prior_bound)}, including outstanding reservations. '
             f'The combined conservative authorization is {currency(budget+prior_bound)}.' if prior_bound else ''),
        '', f'Each live project had a {currency(per_project)} allowance and one initial review batch reserved before search. '
        'Competitors and Conversations have first access to the acquisition budget. '
        'The audit starts up to three scoped Conversations searches and one initial Competitors search per media platform. '
        'The audit measured one refresh per brief under these acquisition limits.'
        if live and not preflight_blocked else '',
        '', 'Missing verdicts cover originals submitted for review, grouped by acquisition lane or initial routing. '
        'When an X canary fails in a live audit, published Conversations use Reddit only. '
        'Canary outcomes are reported by project. '
        'Lane spend shows Apify receipts / Gemini metered usage / official X metered usage / outstanding reservations. Shared planning and evaluation appear below each table. '
        '[Apify run receipts](https://docs.apify.com/api/v2/actor-run-get) · '
        '[Official X pricing](https://docs.x.com/x-api/getting-started/pricing) · '
        '[Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) · '
        '[Gemini billing and failed requests](https://ai.google.dev/gemini-api/docs/billing#am-i-charged-for-failed-requests).',
        '']
    if shared_preflight:
        outcome=shared_preflight['x_canary']
        for probe in [*outcome.get('earlier_probes',[]),outcome]:
            reason=f' ({probe["reason"]})' if probe.get('reason') else ''
            lines.append(f'Shared X capacity check · {probe["adapter"]} {probe["status"]}{reason}.')
        lines.append('')
    successes={lane:[] for lane in LANES}
    misses={lane:[] for lane in LANES}
    for record in records:
        name,report = record['name'],record['report']
        retrieval = report.get('retrieval',{})
        collections = retrieval.get('native_collections',[])
        probe=retrieval.get('x_canary') or {}
        status=('X available ('+probe['adapter']+')' if probe.get('status')=='healthy'
                else 'X unavailable' if probe else 'X untested')

        lines.extend([f'## {name}', '', '| Lane | Exact | Adjacent | Category | Total | Missing verdicts | X status | Spend (USD) |',
            '|---|---:|---:|---:|---:|---|---|---|'])
        for lane,label in LANES.items():
            tiers=report.get('tier_counts',{}).get(lane,{})
            counts=[tiers.get(tier,0) for tier in TIERS]
            total=sum(counts)
            counts_cell=' | '.join(map(str,(*counts,total))) if name not in unmeasured else '— | — | — | —'
            if name not in unmeasured:
                (successes if total>=FLOOR else misses)[lane].append(name)
            missing=report.get('missing_verdicts',{}).get('lanes',{}).get(lane,{})
            lines.append(f'| {label} | {counts_cell} | '
                f'{rate(missing.get("pending",0),missing.get("attempted",0))} | {('X unavailable · untested' if name in unmeasured else status) if lane=='conversations' else '—'} | '
                f'{cost_cell(record["spend"].get(lane,{}))} |')
        shared=record['spend'].get('shared',{})
        missing=report.get('missing_verdicts',{})
        lines.extend(['',f'Shared spend · {cost_cell(shared)}. All reviewed originals missing a verdict · '
            f'{rate(missing.get("pending",0),missing.get("attempted",0))}.'])
        probe=retrieval.get('x_canary') or {}
        if probe:
            lines.append(f'X canary · {probe["adapter"]} {probe["status"]}'
                         + (f' ({probe["reason"]}).' if probe.get('reason') else '.'))
        rpm,tpm=record['gemini_limits']
        lines.append(f'Gemini client limits per model · {rpm} requests/min, {tpm:,} estimated input tokens/min.')
        if record['gemini']:lines.append('')
        for model,observed in sorted(record['gemini'].items()):
            limits=', '.join(f'{key}={value if value is not None else "undisclosed"}' for key,value in
                             sorted(observed['observed_limits'].items())) or 'undisclosed'
            statuses=', '.join(f'{count} HTTP {status}' for status,count in sorted(observed.get('http_statuses',{}).items()))
            lines.append(f'- {model} · {observed["requests"]} responses, {statuses or str(observed["429s"])+" HTTP 429s"}, '
                         f'provider limits {limits}, maximum retry delay {observed["retry_after_seconds"]}s.')
        if not record['gemini']:
            lines.append('Gemini returned no responses.')
        if record.get('budget_denials'):
            lines.append('')
            lines.append('Budget denials by lane · '+', '.join(
                f'{LANES.get(lane,"Shared planning or review")} ({count})'
                for lane,count in sorted(record['budget_denials'].items()))+'.')
        if record.get('earlier_spend'):
            lines.append(f'Earlier spend deducted from the project allowance · {currency(record["earlier_spend"])}.')
        if record['error']:
            lines.append(f'Run outcome · {record["error"]}')
        if 'elapsed_seconds' in record:
            first=record['first_useful_seconds']
            lines.append(f'Research duration · {record["elapsed_seconds"]:.2f}s. First useful result · '
                         +(f'{first:.2f}s.' if first is not None else 'none.'))
        platforms=report.get('conversation_platform_counts',{})
        if platforms:
            lines.append('Published Conversations · '+', '.join(f'{name} {count}' for name,count in platforms.items())+'.')
        lines.append('')
        lines.extend(render_funnel(report))
        for lane,samples in record.get('samples',{}).items():
            lines.extend(f'- {LANES[lane]} / {item["tier"]} · {table_text(item["evidence"])} '
                         f'[Original {item["platform"]} post]({item["url"]})' for item in samples)
        lines.append('')
        rejected=Counter(reason for _,reason in {(row['id'],row['reason']) for row in report.get('rejected',[])})
        for lane,label in LANES.items():
            if name not in misses[lane]:
                continue
            attempts=[row for row in collections if row.get('lane')==lane]
            returned=sum(row['returned'] for row in attempts if row['status']=='completed')
            failures=Counter(row.get('error_type') or row['status'] for row in attempts if row['status']!='completed')
            pending=missing.get('lanes',{}).get(lane,{}).get('pending',0)
            detail=f'{returned} reported source rows from completed lane acquisitions'
            if pending:detail+=f', {pending} pending reviews'
            if failures:detail+=', unsuccessful acquisition '+', '.join(f'{kind} ({count})' for kind,count in failures.items())
            if not attempts and record['error']:detail+=', run did not deliver lane acquisition diagnostics'
            lines.append(f'- {label} below 15 · {detail}. The published selection is limited to posts that passed the current checks.')
        if rejected:
            lines.append('')
            lines.append('Most frequent rejections across the run · '+', '.join(f'{text.rstrip(".")} ({count})' for text,count in rejected.most_common(3))+'.')
        issues=list(dict.fromkeys(report.get('research_issues',[])))
        if issues:lines.extend(['','Reported issues · '+' '.join(issues[:6])])
        lines.append('')
    if calorie:=next((record for record in records if record['name']=='Calorie tracker'),None):
        lines.extend(calorie_evidence(calorie))
        if apify_capacity_blocked(calorie['report']) and not calorie['conversation_evidence']:
            lines.extend(['The Apify account allowance stopped this brief before any post reached review. No new per-post diagnosis is available.', ''])
    lines.extend(['## Coverage across projects',''])
    if unmeasured:
        lines.extend(['Blocked before lane counts · '+', '.join(unmeasured)+'.',''])
    for lane,label in LANES.items():
        lines.append(f'- **{label}** · {len(successes[lane])}/{len(records)-len(unmeasured)} with lane counts hit 15. '
            f'Hit · {", ".join(successes[lane]) or "none"}. Missed · {", ".join(misses[lane]) or "none"}.')
    if finished:
        lines.append('')
        if unmeasured:
            lines.append('Some selected briefs did not reach a measured result.')
        elif any(misses.values()):
            lines.append('The 15-item floor failed on at least one project in this sample.')
        else:
            lines.append('All three lanes reached at least 15 on every measured brief. The sample covers one run per brief.')
    return '\n'.join(lines)+'\n'


def load_briefs(path):
    from app import Project
    data=json.loads(path.read_text())
    if not isinstance(data,list) or len(data)!=3:
        raise ValueError('Supply a frozen list of three briefs.')
    projects=[]
    for row in data:
        if not isinstance(row,dict) or set(row)!={'name','category','problem','description'}:
            raise ValueError('Each brief must contain name, category, problem and description.')
        project=Project(**row,platform='Web',status='launched')
        if not project.problem:
            raise ValueError('Each brief must state a concrete customer problem.')
        projects.append((project.name,project.category,project.problem,project.description,[],[]))
    if len({row[0].casefold() for row in projects})!=3 or len({row[1] for row in projects})!=3:
        raise ValueError('Brief names and markets must be distinct.')
    return projects


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true',help='Allow bounded provider spend.')
    parser.add_argument('--budget',type=Decimal,default=MAX_BUDGET,help='Incremental USD budget, up to 15 including any prior bound.')
    parser.add_argument('--confirm-spend',action='store_true',help='Required for paid live runs.')
    parser.add_argument('--prior-bound',type=Decimal,default=Decimal('0'),help='Maximum earlier spend to count against the same $15 limit.')
    parser.add_argument('--pause-between-projects',type=int,default=10,help='Seconds between project starts.')
    parser.add_argument('--retry-window',type=int,default=90,help='Seconds to drain the current project’s evaluation queue.')
    parser.add_argument('--briefs',type=Path,help='Use a frozen JSON file of three unfamiliar product briefs.')
    parser.add_argument('--cold-start',action='store_true',help='Start without existing corpus, cached verdicts or publisher accounts.')
    parser.add_argument('--case',action='append',metavar='BRIEF',
                        help='Run only the named brief from --briefs or the built-in cases. Repeat to select multiple briefs.')
    parser.add_argument('--project-prior',action='append',default=[],metavar='BRIEF=USD',
                        help='Earlier spend against a selected brief’s allowance.')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--evidence-output',type=Path,help='Save per-original review evidence and the measured provider outcome as JSON.')
    parser.add_argument('--state-dir',type=Path,help='Keep the audit ledger, collected sources and pending evaluation jobs in a new private directory.')
    args=parser.parse_args()
    if (not args.budget.is_finite() or not args.prior_bound.is_finite()
            or args.prior_bound<0 or args.budget<=0 or args.budget+args.prior_bound>MAX_BUDGET):
        parser.error('--budget must be positive and the combined budget and prior bound must be at most $15.')
    if not 0<=args.pause_between_projects<=3600 or not 0<=args.retry_window<=3600:
        parser.error('Pauses and retry windows must be between 0 and 3600 seconds.')
    try:
        briefs=load_briefs(args.briefs) if args.briefs else CASES
    except (OSError,ValueError) as error:
        parser.error(str(error))
    names={brief[0] for brief in briefs}
    if unknown:=set(args.case or ())-names:
        parser.error('Unknown brief: '+', '.join(sorted(unknown)))
    selected=[brief for brief in briefs if not args.case or brief[0] in args.case]
    prior_per_project={}
    if args.project_prior and not args.prior_bound:
        parser.error('--project-prior requires --prior-bound.')
    for value in args.project_prior:
        name,sep,amount=value.rpartition('=')
        try:
            earlier=Decimal(amount)
            if not sep or name not in {case[0] for case in selected} or not earlier.is_finite() or earlier<0 or name in prior_per_project:
                raise ValueError
        except (ValueError,ArithmeticError):
            parser.error('--project-prior requires one selected brief name and a nonnegative amount.')
        prior_per_project[name]=int((earlier*1_000_000).to_integral_value(rounding='ROUND_CEILING'))
    if sum(prior_per_project.values())>int(args.prior_bound*1_000_000):
        parser.error('Per-project earlier spend exceeds the combined prior bound.')
    if args.live and not args.confirm_spend:
        parser.error('--live requires --confirm-spend.')
    budget=int(args.budget*1_000_000) if args.live else 0
    prior_bound=int(args.prior_bound*1_000_000)
    load_private_config()
    if args.live and not all(os.environ.get(key) for key in ('APIFY_TOKEN','GEMINI_API_KEY')):
        parser.error('Live mode requires the existing Apify and Gemini credentials.')
    day=datetime.now(NAIROBI).date().isoformat()
    suffix=f'-{args.briefs.stem}' if args.briefs else ''
    output=args.output or ROOT/'docs'/f'volume-verification-{day}{suffix}.md'
    if args.evidence_output and args.evidence_output.resolve()==output.resolve():
        parser.error('The Markdown report and JSON evidence must have separate output paths.')
    original=Path(os.environ.get('OUTLOUD_PROVIDER_CACHE',ROOT/'research/.data/provider-media.sqlite3'))
    if args.state_dir:
        try:
            args.state_dir.mkdir(mode=0o700)
        except OSError as error:
            parser.error(f'Cannot create audit state directory: {error}')
    storage=nullcontext(args.state_dir) if args.state_dir else TemporaryDirectory(prefix='outloud-volume-')
    with storage as folder:
        scratch=Path(folder)
        provider_cache=scratch/'provider-cache.sqlite3'
        if not args.cold_start:
            capture_corpus(original,provider_cache)
        per_project=budget//len(selected) if args.cold_start else min(PROJECT_MICROUSD,budget//len(selected))
        os.environ.update(
            OUTLOUD_PROVIDER_CACHE=str(provider_cache), OUTLOUD_BUDGET_DB=str(scratch/'provider-budget.sqlite3'),
            OUTLOUD_MONTHLY_BUDGET_MICROUSD=str(budget), OUTLOUD_MARKET_BUDGET_MICROUSD=str(per_project),
            OUTLOUD_AUDIT_PROJECT_MICROUSD=str(per_project), OUTLOUD_PAID_RESEARCH='1' if args.live else '0',
            OUTLOUD_RESEARCH_CACHE_ONLY='0' if args.live else '1', OUTLOUD_RETRIEVAL_MODE='native',
            OUTLOUD_MEDIA_START_ALLOWED='1' if args.live else '0', OUTLOUD_MEDIA_SEARCH_ALLOWED='1' if args.live else '0',
            OUTLOUD_CONVERSATION_START_ALLOWED='1' if args.live else '0', OUTLOUD_TIKTOK_EVALUATION_APPROVED='1' if args.live else '0',
            OUTLOUD_SOURCE_DISCOVERY='1' if args.live else '0', OUTLOUD_NATIVE_CONVERSATION_QUERY_LIMIT='3',
            OUTLOUD_INITIAL_EVALUATION_BATCHES='1', OUTLOUD_RESEARCH_FORCE_LIVE='1' if args.live else '0',
            OUTLOUD_X_PROJECT_BUDGET_MICROUSD='200000', OUTLOUD_RESEARCH_AUDIT_EVIDENCE='1' if args.live else '0',
            OUTLOUD_EVALUATION_WORKER_ALLOWED='1' if args.live else '0',
            OUTLOUD_RESEARCH_FOREGROUND_RETRY_SECONDS=str(args.retry_window if args.live else 0),
        )
        for key in ('OUTLOUD_RESERVATION_START_ROWID','OUTLOUD_GROSS_RESERVATION_MICROUSD'):
            os.environ.pop(key,None)
        if args.live:
            from research_providers import evaluation_models, gemini_reservation
            one_batch=gemini_reservation(evaluation_models()[0],160_000,4096)
            if any(500_000+one_batch>per_project-prior_per_project.get(case[0],0) for case in selected):
                parser.error('The per-project allowance must fit a TikTok start and one evaluation batch.')
        import app
        app.DB=scratch/'workspace.sqlite3'
        # Initialize the spend ledger before workers open independent connections.
        from provider_budget import setup
        with sqlite3.connect(scratch/'provider-budget.sqlite3') as db:
            setup(db)
        pause=args.pause_between_projects if args.live else 0
        records=[]
        shared_preflight=preflight() if args.live and args.cold_start else None
        if shared_preflight:
            spent=sum(sum(lane.values()) for lane in shared_preflight['spend'].values())
            per_project=(budget-spent)//len(selected)
            os.environ['OUTLOUD_MARKET_BUDGET_MICROUSD']=str(per_project)
        def write_outputs():
            output.write_text(render(records,day=day,live=args.live,budget=budget,prior_bound=prior_bound,
                 finished=len(records)==len(selected),total_cases=len(selected),cold_start=args.cold_start,
                 shared_preflight=shared_preflight,per_project=per_project))
            if args.evidence_output:
                args.evidence_output.write_text(json.dumps({'day':day,'live':args.live,'cold_start':args.cold_start,
                    'budget_microusd':budget,'shared_preflight':shared_preflight,'projects':records},indent=2)+'\n')
        if shared_preflight and apify_capacity_blocked({'retrieval':shared_preflight}):
            records.extend(stopped_record(case[0]) for case in selected)
            write_outputs()
            print('Stopped before project collection. Apify reported its monthly account allowance.',flush=True)
            return
        for index,case in enumerate(selected):
            if index and pause:time.sleep(pause)
            if args.cold_start:
                os.environ['OUTLOUD_PROVIDER_CACHE']=str(scratch/f'provider-cache-{index}.sqlite3')
            os.environ['OUTLOUD_AUDIT_PROJECT_MICROUSD']=str(per_project-prior_per_project.get(case[0],0))
            record=measure(case,x_health=shared_preflight['x_canary'] if shared_preflight else None,
                           full_evidence=bool(args.evidence_output))
            if args.cold_start and not args.live:
                record['report'].pop('tier_counts',None)
                record['error']='Cold-start dry run. Live qualification was not measured.'
            record['earlier_spend']=prior_per_project.get(case[0],0)
            records.append(record)
            blocked=apify_capacity_blocked(record['report'])
            if blocked:
                records.extend(stopped_record(remaining[0]) for remaining in selected[index+1:])
            quota=record['report'].get('acquisition_blocker')=='gemini_daily_quota'
            if quota and not blocked:
                records.extend(stopped_record(remaining[0],'gemini_daily_quota') for remaining in selected[index+1:])
            write_outputs()
            print(f'{index+1}/{len(selected)} {record["name"]}',flush=True)
            if blocked:
                print('Stopped paid verification after Apify reported its monthly account allowance.',flush=True)
                break
            if quota:
                print('Stopped additional collection after all configured Gemini models reached their daily evaluation quotas.',flush=True)
                break



if __name__=='__main__':
    main()
