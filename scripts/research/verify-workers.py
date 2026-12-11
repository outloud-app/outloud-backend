#!/usr/bin/env python3
"""Run authorized saved-evidence recovery or free-only ranking without a fresh search."""
import argparse
import asyncio
from decimal import Decimal
import json
import os
from pathlib import Path
import runpy
import time

import httpx

runner = runpy.run_path(str(Path(__file__).with_name('verify-agentic.py')))
from agentic_ranking import rank_saved
from agentic_research import Limits
from agentic_unified import CompetitorSite
from agentic_unified_sources import UnifiedSources, media_key
from agentic_workers import SpecializedResearchSession


async def recover(project,saved,client,native,publishers):
    sources = UnifiedSources(client,native,exa_limit=0)
    session = SpecializedResearchSession(project,None,sources,Limits(duration=240))
    # This continuation has no Conversations work or independent strategy inference.
    session.inference.active = {'competitors','for_you'}
    if native:
        native.lane_floors = {'for_you':200_000,'competitors':100_000} if publishers else {}
    for row in saved['product_leads']:
        session.product_leads[row['url']] = row
    for row in saved['sections']['for_you']['publications']:
        session.media_records[media_key(row['url'])] = row
        session.lane_posts['for_you'][media_key(row['url'])] = row['sections']['for_you']
    if native:
        preflight = await native.preflight()
    else:
        preflight = {}
    started = time.monotonic()

    async def collect_publishers():
        try:
            for url,relationship in publishers:
                arguments=CompetitorSite(url=url,relation=relationship,
                    purpose='Verify first-party publisher attribution on a saved competitor lead.')
                await session.execute('verify_competitor',arguments.model_dump_json())
        finally:
            if native:
                native.lane_floors.pop('competitors',None)

    async def collect_saved_media():
        try:
            await session.follow_media(list(session.lane_posts['for_you']),
                                       'Recover original copies of previously indexed media.',maximum_batches=3)
        finally:
            if native:
                native.lane_floors.pop('for_you',None)

    stop = 'saved_recovery_finished'
    try:
        async with asyncio.timeout(240):
            await asyncio.gather(collect_publishers(),collect_saved_media())
    except TimeoutError:
        stop = 'deadline'
    spent = await native.reconcile() if native else {}
    return {'source_mode':'saved_evidence_recovery','strategy_requests':0,'exa_searches':0,
            'duration_seconds':round(time.monotonic()-started,3),'stop_reason':stop,
            'section_reports':session.section_report(session.seconds(),stop),
            'products':list(session.products.values()),'trace':session.trace,
            'automatic_media_batches':session.automatic_media_batches,
            'lookup_reuse_count':len(session.media_reuse),
            'apify_preflight':preflight,'apify_usage':spent}


async def main(args,saved,config):
    get = runner['setting']
    for key in ('OUTLOUD_BUDGET_DB','OUTLOUD_MONTHLY_BUDGET_MICROUSD','OUTLOUD_MARKET_BUDGET_MICROUSD'):
        if value := get(key,config):
            os.environ.setdefault(key,value)
    project = saved['onboarding']['research_context']
    async with httpx.AsyncClient(timeout=40,trust_env=False) as client:
        if args.ranking_requests is not None:
            model = runner['OpenRouterFreeModel'](client,get('OPENROUTER_API_KEY',config),
                get('OUTLOUD_AGENT_MODEL',config,runner['DEFAULT_MODEL']),args.allowance_db)
            preflight = await model.preflight()
            result = await rank_saved(model,project,'conversations',saved['results'],args.ranking_requests)
            return {**result,'preflight':preflight,'model_usage':model.usage,'local_remaining':model.remaining()}
        native = None
        if args.prepaid_usd:
            token = get('APIFY_TOKEN',config)
            if not token:
                raise ValueError('The existing private Apify token is missing.')
            native = runner['ApifyPrepaidSearch'](client,token,args.prepaid_usd,unfiltered=True)
        return await recover(project,saved,client,native,args.publisher)


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('saved',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--prepaid-usd',type=Decimal,default=Decimal(0))
    parser.add_argument('--publisher',action='append',nargs=2,metavar=('SAVED_URL','RELATIONSHIP'),default=[])
    parser.add_argument('--ranking-requests',type=int)
    parser.add_argument('--allowance-db',type=Path,default=Path.home()/'.config/outloud/openrouter-requests.sqlite3')
    args = parser.parse_args()
    saved = json.loads(args.saved.read_text())
    if args.ranking_requests is not None:
        if not 1 <= args.ranking_requests <= 15 or args.prepaid_usd or args.publisher:
            parser.error('Saved ranking is free-only and runs independently of acquisition.')
    elif not Decimal(0) <= args.prepaid_usd <= Decimal('.55') or len(args.publisher)>2:
        parser.error('Saved recovery supports up to two publisher collections and the separately authorized prepaid cap.')
    observed = {row['url'] for row in saved['product_leads']}
    if any(url not in observed or relation not in {'direct','substitute'} for url,relation in args.publisher):
        parser.error('Publisher candidates must appear in the saved evidence and have a direct or substitute relationship.')
    if args.prepaid_usd:
        # The recovery authorization covers Instagram only.
        os.environ.update(OUTLOUD_MEDIA_START_ALLOWED='1',OUTLOUD_MEDIA_SEARCH_ALLOWED='1',
                          OUTLOUD_TIKTOK_EVALUATION_APPROVED='0')
    report = asyncio.run(main(args,saved,runner['private_config']()))
    runner['write_report'](args.output,report)
    print(args.output)


if __name__=='__main__':
    os.umask(0o077)
    cli()
