#!/usr/bin/env python3
"""Run the experimental Conversations researcher against a public product brief."""
import argparse
import asyncio
from decimal import Decimal, InvalidOperation
from getpass import getpass
import json
import os
import re
from pathlib import Path
import shlex
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
import time

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'research'))

from agentic_providers import (ApifyPrepaidSearch, DEFAULT_MODEL, OpenRouterFreeModel,
                               ProviderFailure, PublicConversationSources)
from agentic_research import Limits, ResearchSession, TOOL_DEFINITIONS, tool
from app import Project
from product_profile import research_project


CONFIG = Path.home()/'.config/outloud/research.env'
DESKTOP_FIELDS = {'name', 'platform', 'status', 'url', 'description', 'category', 'audience',
                  'keywords', 'competitors', 'followed_sources'}


def desktop_research_context(payload, publisher=None):
    if set(payload) != DESKTOP_FIELDS:
        raise ValueError('Expected precisely the macOS ResearchBrief fields.')
    project = Project.model_validate(payload)
    if not project.audience or not project.keywords:
        raise ValueError('Ordinary desktop onboarding requires an audience and research keywords.')
    if publisher and (project.status != 'launched' or publisher['source_url'] != project.url):
        raise ValueError('Publisher metadata must belong to this launched desktop project.')
    return research_project(project, publisher['metadata'] if publisher else None).model_dump(mode='json')


def private_config():
    path = CONFIG
    return dict(line.strip().removeprefix('export ').split('=', 1) for line in path.read_text().splitlines()
                if line.strip() and not line.lstrip().startswith('#') and '=' in line) if path.is_file() else {}


def setting(name, configuration, default=''):
    if name in os.environ:
        return os.environ[name]
    values = shlex.split(configuration.get(name, ''), comments=True)
    return values[0] if values else default


def write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile('w', dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(text)
            stream.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_report(path, report):
    write_private(path, json.dumps(report, indent=2, ensure_ascii=False)+'\n')


def configure_credentials():
    if not sys.stdin.isatty():
        raise ValueError('Run credential setup in an interactive terminal.')
    secrets = {
        'OPENROUTER_API_KEY': (r'sk-or-v1-[A-Za-z0-9_-]{32,}', getpass('OpenRouter research key (Enter to skip): ').strip()),
        'APIFY_TOKEN': (r'apify_api_[A-Za-z0-9_-]{20,}', getpass('Dahir Maalim Apify token (Enter to skip): ').strip()),
    }
    changes = {name: value for name, (pattern, value) in secrets.items() if value and re.fullmatch(pattern, value)}
    if len(changes) != sum(bool(value) for _, value in secrets.values()):
        raise ValueError('The credential format was invalid. No settings were written.')
    if changes:
        lines = CONFIG.read_text().splitlines() if CONFIG.is_file() else []
        kept = [line for line in lines if line.strip().removeprefix('export ').partition('=')[0].strip() not in changes]
        write_private(CONFIG, '\n'.join([*kept, *(f'{name}={value}' for name, value in changes.items())])+'\n')
        print('Saved '+', '.join(changes)+' to the private Outloud configuration.')


def cached_baseline(project):
    from live_discovery import research_live
    with TemporaryDirectory(prefix='outloud-agent-baseline-') as scratch:
        os.environ.update(
            OUTLOUD_PROVIDER_CACHE=str(Path(scratch)/'corpus.sqlite3'),
            OUTLOUD_BUDGET_DB=str(Path(scratch)/'budget.sqlite3'),
            OUTLOUD_RETRIEVAL_MODE='native', OUTLOUD_RESEARCH_CACHE_ONLY='1',
            OUTLOUD_PAID_RESEARCH='0', OUTLOUD_CONVERSATION_START_ALLOWED='0',
            OUTLOUD_MEDIA_START_ALLOWED='0', OUTLOUD_MEDIA_SEARCH_ALLOWED='0',
        )
        started = time.monotonic()
        snapshot = research_live(Project.model_validate(project))
        return {'mode': 'volume_v2_cold_cache_only', 'conversations': len(snapshot['conversations']),
                'duration_seconds': round(time.monotonic()-started, 3), 'cost_usd': 0,
                'results': snapshot['conversations'], 'provider_searches': 0}


async def main(args, api_key, model_name, project, apify_token, evaluator_name=None, *, exa_api_key=None):
    async with httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as client:
        model = OpenRouterFreeModel(client, api_key, model_name, args.allowance_db, brief_strategy=args.strategy_reasoning == 'off' and not args.probe)
        preflight = await model.preflight()
        if args.unfiltered and not model.remaining():
            return {'mode': 'unfiltered_conversations', 'status': 'blocked', 'reason': 'openrouter: local_daily_limit',
                    'preflight': preflight, 'model_requests': 0, 'provider_searches': 0, 'acquisition_cost_usd': 0}
        minimum_requests = getattr(args, 'minimum_free_requests', None)
        if minimum_requests and model.remaining() < minimum_requests:
            return {'mode':'unified_unfiltered', 'status':'blocked', 'reason':'openrouter: insufficient_free_capacity',
                    'preflight':preflight, 'minimum_free_requests':minimum_requests, 'model_requests':0,
                    'provider_searches':0, 'acquisition_cost_usd':0}
        if args.probe:
            answer = await model.complete(
                [{'role': 'user', 'content': 'Call search_reddit about tools for scheduling pottery classes. Use the scope for a global search.'}],
                [tool('search_reddit', *TOOL_DEFINITIONS['search_reddit'])], forced_tool='search_reddit')
            calls = answer.get('tool_calls') or []
            if len(calls) != 1 or calls[0]['function']['name'] != 'search_reddit':
                raise ProviderFailure('openrouter', 'tool_probe_failed')
            arguments = TOOL_DEFINITIONS['search_reddit'][0].model_validate_json(calls[0]['function']['arguments'])
            return {'mode': 'live_model_probe', 'preflight': preflight, 'arguments': arguments.model_dump(),
                    'model_usage': model.usage, 'provider_searches': 0}
        evaluator = None
        if not args.unfiltered and evaluator_name and evaluator_name != model_name:
            evaluator = OpenRouterFreeModel(client, api_key, evaluator_name, args.allowance_db)
            preflight['evaluation_model'] = await evaluator.preflight()
        native = (ApifyPrepaidSearch(client, apify_token, args.apify_prepaid_usd, unfiltered=args.unfiltered)
                  if args.apify_prepaid_usd else None)
        if native:
            preflight['apify'] = await native.preflight()
            if args.unified:
                native.verified_x_adapter = getattr(args, 'verified_x_adapter', None)
                native.x_search_adapters = [native.verified_x_adapter] if native.verified_x_adapter else []
                native.experimental_x_only = True
                native.slots = asyncio.Semaphore(2)
                native.reddit_actor_seconds = 40
                if args.competitors_only and args.validation_monthly_ceiling_usd is not None:
                    from provider_budget import micros
                    native.monthly_ceiling = micros(args.validation_monthly_ceiling_usd)
        exa_options = {'exa_limit':args.exa_searches, 'exa_api_key':exa_api_key if args.exa_credit_usd else None,
                       'exa_credit_cap':args.exa_credit_usd}
        if args.unified:
            from agentic_providers import hosted_exa_remaining
            from agentic_unified_sources import UnifiedSources
            from agentic_workers import FiveMinuteLimits, SpecializedResearchSession

            sources = UnifiedSources(client,native,**exa_options)
            if not args.exa_credit_usd:
                preflight['exa_hosted_local_remaining'] = await asyncio.to_thread(hosted_exa_remaining)
            deadline = args.session_deadline
            research_time = deadline-time.monotonic()-8
            if research_time <= 0:
                raise ProviderFailure('experiment','insufficient_time_after_onboarding')
            limits = FiveMinuteLimits(duration=research_time, model_requests=args.requests)
        else:
            sources = PublicConversationSources(client,native,unfiltered=args.unfiltered,**exa_options)
            limits = Limits(duration=args.seconds, model_requests=args.requests)
        if args.unfiltered:
            from agentic_unfiltered import UnfilteredResearchSession

            session_type = SpecializedResearchSession if args.unified else UnfilteredResearchSession
            options = {'competitors_only':args.competitors_only} if args.unified else {}
            session = session_type(project, model, sources, limits, **options,
                on_progress=lambda event: print(json.dumps(event), file=sys.stderr, flush=True))
            if args.competitors_only:
                session.seed_competitor_evidence(*(json.loads(path.read_text()) for path in args.saved_competitor_evidence))
            report = await session.run()
            report['exa_searches'] = sources.exa_searches
            report['exa_usage'] = sources.exa_usage()
            if native:
                if args.unified:
                    try:
                        async with asyncio.timeout_at(asyncio.get_running_loop().time()+
                                                      max(0,deadline-time.monotonic())):
                            reconciled = await native.reconcile()
                    except TimeoutError:
                        reconciled = {**native.usage(),'reconciliation_interrupted':True}
                else:
                    reconciled = await native.reconcile()
                report['provider_usage_after_reconciliation'] = reconciled
                report['acquisition_cost_usd'] = reconciled['receipt_cost_usd']
                report['outstanding_reservations_usd'] = reconciled['outstanding_reservations_usd']
                if args.competitors_only:
                    report['competitor_actor_operations'] = native.competitor_actor_operations
                if args.unified:
                    report['sections'] = session.section_report(report['duration_seconds'], report['stop_reason'])
            if args.unified:
                from agentic_unified import experimental_delivery_snapshot
                report['delivery'] = experimental_delivery_snapshot(report)
            return {'mode': 'unified_unfiltered' if args.unified else 'unfiltered_conversations',
                    'preflight': preflight, **report}
        session = ResearchSession(project, model, sources, limits,
                                  review_on_acquisition=not args.discovery_only, evaluator=evaluator,
                                  intent_driven=True, discovery_only=args.discovery_only,
                                  on_progress=lambda event: print(json.dumps(event), file=sys.stderr, flush=True))
        report = await session.run()
        if native:
            reconciled = await native.reconcile()
            report['provider_usage_after_reconciliation'] = reconciled
            report['acquisition_quality']['reconciled_cost_per_qualified_usd'] = session.rate(
                reconciled['receipt_cost_usd'], report['qualified_count'])
        if session.candidates:
            originals = args.output.with_name(args.output.stem+'-originals.json')
            write_report(originals, [{**source, 'acquisition_provenance': session.source_provenance[key]}
                                     for key, source in session.candidates.items()])
            report['originals_artifact'] = str(originals)
        return {'mode': 'keyless_discovery_only' if args.discovery_only else 'live_conversations',
                'preflight': preflight, **report}


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--diagnose-exa', action='store_true', help='Run free search controls without model inference.')
    mode.add_argument('--diagnose-apify', nargs=2, metavar=('REDDIT_URL', 'X_URL'),
                      help='Run the separately approved prepaid search and one-post controls.')
    mode.add_argument('--recover-corpus', nargs=4, type=Path, metavar=('RUN1', 'ORIGINALS1', 'RUN2', 'ORIGINALS2'))
    mode.add_argument('--replay-unfiltered', nargs=2, type=Path, metavar=('DISCOVERY', 'ORIGINAL_AUDIT'),
                      help='Export every saved indexed discovery and join its previously retrieved original.')
    mode.add_argument('--evaluate-sample', type=Path, help='Evaluate labeled saved originals without social acquisition.')
    mode.add_argument('--probe', action='store_true', help='Test one real OpenRouter function call without collection.')
    mode.add_argument('--public-brief', type=Path, help='Run the agent using an explicitly public product brief.')
    mode.add_argument('--cached-baseline', type=Path, help='Run Volume V2 against the same public brief in an empty cache.')
    mode.add_argument('--configure-credentials', action='store_true', help='Enter keys privately into the local provider configuration.')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--markdown', type=Path, help='Also write a readable unfiltered evidence report.')
    parser.add_argument('--recovery-brief', type=Path)
    parser.add_argument('--allowance-db', type=Path, default=Path.home()/'.config/outloud/openrouter-requests.sqlite3')
    parser.add_argument('--apify-prepaid-usd', type=Decimal, default=Decimal(0),
                        help='Opt into confirmed unused Apify Free-plan capacity, up to $1.')
    parser.add_argument('--discovery-only', action='store_true',
                        help='Run intent-driven keyless Exa discovery without social retrieval.')
    parser.add_argument('--unfiltered', action='store_true',
                        help='Expose all eligible Conversations search evidence with automatic original retrieval.')
    parser.add_argument('--unified', action='store_true', help='Run the experimental three-section controller.')
    parser.add_argument('--competitors-only', action='store_true', help='Run only the Competitors worker and shared ranking.')
    parser.add_argument('--saved-competitor-evidence', type=Path, action='append', default=[],
                        help='Recover known leads or originals in a focused validation.')
    parser.add_argument('--validation-monthly-ceiling-usd', type=Decimal,
                        help='Explicitly authorized temporary ceiling on the existing shared ledger for this validation process.')
    parser.add_argument('--desktop-brief', action='store_true', help='Use the macOS ResearchBrief payload and Backend defaults.')
    parser.add_argument('--publisher-metadata', type=Path, help='Use frozen publisher metadata from the desktop extraction path.')
    parser.add_argument('--exa-searches', type=int, help='Cap the number of Exa calls during this experiment.')
    parser.add_argument('--exa-credit-usd', type=Decimal, default=Decimal(0),
                        help='Opt into authenticated REST with authorized credits. The default is keyless hosted MCP.')
    parser.add_argument('--review-on-acquisition', action='store_true',
                        help=argparse.SUPPRESS)
    parser.add_argument('--exa-basic', action='store_true', help='Use the basic hosted tool for Exa control comparisons.')
    parser.add_argument('--strategy-reasoning', choices=('off', 'low'), default='off')
    parser.add_argument('--seconds', type=float)
    parser.add_argument('--requests', type=int)
    parser.add_argument('--minimum-free-requests', type=int, help='Block a combined run before acquisition if local capacity is lower.')
    parser.add_argument('--verified-x-adapter', choices=('memo23','raven','atomus','scrapesmith','xquik'),
                        help='An Apify X adapter independently verified to deliver real originals on the configured account.')
    args = parser.parse_args()
    if args.competitors_only and not args.unified:
        parser.error('--competitors-only requires --unified.')
    if args.saved_competitor_evidence and not args.competitors_only:
        parser.error('Saved recovery evidence is available only in focused Competitors validation.')
    if args.validation_monthly_ceiling_usd is not None and (
            not args.competitors_only or not args.apify_prepaid_usd or
            not args.validation_monthly_ceiling_usd.is_finite() or args.validation_monthly_ceiling_usd<=0):
        parser.error('A temporary ledger ceiling requires a positive amount and focused prepaid validation.')
    maximum_seconds, maximum_requests = (300, 40) if args.unified else (420, 30)
    args.seconds = maximum_seconds if args.seconds is None else args.seconds
    args.requests = maximum_requests if args.requests is None else args.requests
    if not (0 < args.seconds <= maximum_seconds and 1 <= args.requests <= maximum_requests):
        parser.error(f'Set seconds between 0 and {maximum_seconds} and requests between 1 and {maximum_requests}.')
    if args.minimum_free_requests is not None and (not args.unified or not 1 <= args.minimum_free_requests <= args.requests):
        parser.error('--minimum-free-requests requires --unified and may not exceed the request ceiling.')
    if args.verified_x_adapter and (not args.unified or not args.apify_prepaid_usd):
        parser.error('--verified-x-adapter requires a prepaid --unified run.')
    if args.configure_credentials:
        try:
            configure_credentials()
        except ValueError as error:
            parser.error(str(error))
        return 0
    if not args.output:
        parser.error('--output is required for experiment and comparison runs.')
    if args.unfiltered and (not args.public_brief or args.discovery_only or args.review_on_acquisition):
        parser.error('--unfiltered requires a public brief and cannot be combined with another controller mode.')
    if (args.desktop_brief and not args.unfiltered) or (args.publisher_metadata and not args.desktop_brief):
        parser.error('Desktop payloads require --unfiltered, and publisher metadata requires --desktop-brief.')
    if args.exa_searches is not None and (not args.unfiltered or not 1 <= args.exa_searches <= 60):
        parser.error('--exa-searches requires an unfiltered run and a cap between 1 and 60.')
    if not args.exa_credit_usd.is_finite() or args.exa_credit_usd < 0:
        parser.error('--exa-credit-usd requires a nonnegative finite dollar amount.')
    if args.exa_credit_usd and (not args.unfiltered or args.exa_searches is None):
        parser.error('--exa-credit-usd requires a live unfiltered run and an explicit --exa-searches cap.')
    if args.unified and (not args.desktop_brief or args.exa_searches is None):
        parser.error('--unified requires a desktop brief and the authorized --exa-searches cap.')
    if args.markdown and not (args.unfiltered or args.replay_unfiltered):
        parser.error('--markdown is available for unfiltered live and replay reports.')
    if args.replay_unfiltered:
        if args.apify_prepaid_usd:
            parser.error('--replay-unfiltered runs offline with zero acquisition.')
        from agentic_unfiltered import evidence_markdown, replay_discovery

        discovery, originals = (json.loads(path.read_text()) for path in args.replay_unfiltered)
        report = replay_discovery(discovery, originals)
        write_report(args.output, report)
        if args.markdown:
            write_private(args.markdown, evidence_markdown(report))
        print(args.output)
        return 0
    prepaid = args.apify_prepaid_usd
    try:
        maximum_prepaid = 5 if args.unified else 1
        if not Decimal(0) <= prepaid <= Decimal(maximum_prepaid) or prepaid != prepaid.quantize(Decimal('0.000001')):
            parser.error(f'Set --apify-prepaid-usd between 0 and {maximum_prepaid} with at most six decimal places.')
    except InvalidOperation:
        parser.error('Invalid --apify-prepaid-usd.')
    if args.discovery_only and (not args.public_brief or prepaid):
        parser.error('--discovery-only requires a public brief and zero prepaid acquisition.')
    if prepaid and not (args.public_brief or args.diagnose_apify):
        parser.error('--apify-prepaid-usd requires an approved live or Apify diagnostic mode.')
    if args.diagnose_apify and prepaid != Decimal('0.51'):
        parser.error('The six Apify controls require a separately approved $0.51 prepaid cap.')
    if args.cached_baseline:
        project = json.loads(args.cached_baseline.read_text())
        report = cached_baseline(project)
        write_report(args.output, report)
        print(args.output)
        return 0
    config = private_config()
    api_key = setting('OPENROUTER_API_KEY', config)
    exa_api_key = setting('EXA_API_KEY',config)
    model_name = setting('OUTLOUD_AGENT_MODEL', config, DEFAULT_MODEL)
    evaluator_name = setting('OUTLOUD_AGENT_EVALUATION_MODEL', config, model_name)
    apify_token = setting('APIFY_TOKEN', config)
    for key in ('OUTLOUD_REDDIT_COLLECTOR', 'OUTLOUD_BUDGET_DB', 'OUTLOUD_MONTHLY_BUDGET_MICROUSD',
                'OUTLOUD_MARKET_BUDGET_MICROUSD', 'OUTLOUD_X_COLLECTOR', 'OUTLOUD_X_FALLBACK_COLLECTORS',
                'OUTLOUD_MEDIA_SEARCH_ALLOWED', 'OUTLOUD_MEDIA_START_ALLOWED', 'OUTLOUD_TIKTOK_EVALUATION_APPROVED'):
        value = setting(key, config)
        if value:
            os.environ.setdefault(key, value)
    if prepaid and not apify_token:
        parser.error('Opting into prepaid acquisition requires a configured Apify token.')
    if args.exa_credit_usd and not exa_api_key:
        parser.error('Authenticated Exa credit usage requires a configured EXA_API_KEY.')
    if args.diagnose_exa or args.diagnose_apify:
        from agentic_providers import original_key
        from agentic_provider_diagnostics import diagnose_apify, diagnose_exa
        if args.diagnose_apify:
            identities = [original_key(url) for url in args.diagnose_apify]
            if any(identity is None for identity in identities) or [key[0] for key in identities] != ['Reddit', 'X']:
                parser.error('Supply one original Reddit post and one original X post.')

        async def provider_only():
            async with httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as client:
                if args.diagnose_apify:
                    return await diagnose_apify(client, apify_token, prepaid, args.diagnose_apify)
                return await diagnose_exa(client, advanced=not args.exa_basic)

        write_report(args.output, asyncio.run(provider_only()))
        print(args.output)
        return 0
    if not api_key:
        report = {'status': 'blocked', 'reason': 'OPENROUTER_API_KEY missing', 'model': model_name,
                  'model_requests': 0, 'tool_calls': 0, 'provider_searches': 0, 'cost_usd': 0}
        write_report(args.output, report)
        print(json.dumps(report), file=sys.stderr)
        return 2
    args.allowance_db.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.evaluate_sample:
        if not args.recovery_brief:
            parser.error('--evaluate-sample requires the frozen --recovery-brief.')
        from agentic_recovery import evaluate_sample

        async def evaluate_saved():
            async with httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as client:
                evaluator = OpenRouterFreeModel(client, api_key, evaluator_name, args.allowance_db)
                preflight = await evaluator.preflight()
                project = Project.model_validate_json(args.recovery_brief.read_text()).model_dump()
                sample = json.loads(args.evaluate_sample.read_text())
                return {'preflight': preflight, **await evaluate_sample(project, sample, evaluator)}

        try:
            report = asyncio.run(evaluate_saved())
        except (ProviderFailure, httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            reason = str(error) if isinstance(error, ProviderFailure) else type(error).__name__
            write_report(args.output, {'status': 'blocked', 'reason': reason})
            print(reason, file=sys.stderr)
            return 2
        write_report(args.output, report)
        print(args.output)
        return 0
    if args.recover_corpus:
        if not args.recovery_brief:
            parser.error('--recover-corpus requires the frozen --recovery-brief.')
        from agentic_recovery import recover

        async def saved_run():
            async with httpx.AsyncClient(timeout=16, follow_redirects=False, trust_env=False) as client:
                paths = args.recover_corpus
                project = Project.model_validate_json(args.recovery_brief.read_text()).model_dump()
                return await recover(project, (paths[:2], paths[2:]), client, api_key, args.allowance_db)

        report = asyncio.run(saved_run())
        write_report(args.output, report)
        print(args.output)
        return 0
    project = None
    context_start = time.monotonic()
    publisher = None
    if args.public_brief:
        brief = args.public_brief.read_text()
        if args.desktop_brief:
            publisher = json.loads(args.publisher_metadata.read_text()) if args.publisher_metadata else None
            project = desktop_research_context(json.loads(brief), publisher)
        else:
            validated = Project.model_validate_json(brief)
            project = json.loads(brief) if args.unfiltered else validated.model_dump(
                include={'name', 'description', 'url', 'category', 'platform', 'audience', 'features',
                         'problem', 'competitors', 'followed_sources'})
    context_seconds = time.monotonic()-context_start
    metadata_seconds = (publisher or {}).get('metadata_extraction_seconds', 0)
    args.session_deadline = context_start+args.seconds-metadata_seconds
    try:
        report = asyncio.run(main(args,api_key,model_name,project,apify_token,evaluator_name,
                                  exa_api_key=exa_api_key or None))
    except (ProviderFailure, httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        reason = str(error) if isinstance(error, ProviderFailure) else type(error).__name__
        write_report(args.output, {'status': 'blocked', 'reason': reason, 'model': model_name})
        print(reason, file=sys.stderr)
        return 2
    if args.desktop_brief:
        report['onboarding'] = {'metadata_extraction_seconds': metadata_seconds,
                                'context_preparation_seconds': round(context_seconds, 6),
                                'research_context': project}
        if 'duration_seconds' in report:
            report['onboarding']['end_to_end_seconds'] = round(metadata_seconds+time.monotonic()-context_start, 3)
    write_report(args.output, report)
    if args.markdown and 'funnel' in report:
        if args.unified:
            from agentic_unified import unified_evidence_markdown as render_evidence
        else:
            from agentic_unfiltered import evidence_markdown as render_evidence
        write_private(args.markdown, render_evidence(report))
    print(args.output)
    return 2 if report.get('status') == 'blocked' else 0


if __name__ == '__main__':
    os.umask(0o077)
    sys.exit(cli())
