"""Restricted hosted Actor transport. Only the backend constructs tool arguments."""
import asyncio
import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager

import httpx

START, READ = 'call-actor', 'get-dataset-items'
ENDPOINT = 'https://mcp.apify.com?tools='+START+','+READ
REDDIT = 'harshmaur~reddit-scraper'
X = 'memo23~x-twitter-search-scraper'
IG = 'apify~instagram-scraper'
TAG = 'apify~instagram-hashtag-scraper'
TT = 'clockworks~tiktok-scraper'
REELS = 'apify~instagram-reel-scraper'
BUILDS = {REDDIT:'0.0.850', X:'0.1.37', IG:'0.0.906', TAG:'0.0.781',
          REELS:'0.0.691', TT:'0.0.676'}
CAPS = {REELS:.1, REDDIT:.1, X:.03, IG:.1, TAG:.1, TT:.5}


def instagram_profile_input(handle, limit):
    if (not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.]{0,29}',handle)
            or handle.lower() in {'p','reels','reel','explore','stories','accounts','tv','direct','tags'}):
        raise ValueError('invalid Instagram profile')
    return dict(directUrls=[f'https://www.instagram.com/{handle}/'],resultsType='posts',
                resultsLimit=limit,onlyPostsNewerThan='365 days',addParentData=True)


def validate(actor, payload, limit, cap, seconds):
    if (actor not in CAPS or not 0 < float(cap) <= CAPS[actor] or type(limit)!=int
            or not 1 <= limit <= 100 or not 1 <= seconds <= 120):
        raise ValueError('unsupported limits')
    # Rebuild payloads from the exact allowlist, including lookup and publisher paths.
    from competitor_accounts import actor_input
    from research_providers import media_lookup_input
    from agentic_providers import original_key
    if actor in (IG,TT,REELS):
        platform='TikTok' if actor==TT else 'Instagram'
        for key in ('profiles','username'):
            if key not in payload:
                continue
            handle=payload[key][0]
            if actor not in (TT,REELS) or not re.fullmatch(r'@?[A-Za-z0-9_.]{1,40}',handle):
                raise ValueError('invalid publisher')
            expected=actor_input(platform,handle,True)
            expected['resultsPerPage' if actor==TT else 'resultsLimit']=limit
            if payload==expected:
                return
            raise ValueError('invalid publisher options')
        if actor==REELS:
            raise ValueError('publisher required')
        if limit==5 and ('search' in payload or payload.get('searchSection')=='/user'):
            name=payload['search'] if actor==IG else payload['searchQueries'][0]
            if re.fullmatch(r'[\w .&+-]{1,80}',name) and payload==actor_input(platform,name,False):
                return
            raise ValueError('invalid profile')
        urls=payload.get('postURLs') or payload.get('directUrls')
        if actor==IG and isinstance(urls,list) and len(urls)==1 and isinstance(urls[0],str):
            match=re.fullmatch(r'https://www\.instagram\.com/([A-Za-z0-9_.]+)/',urls[0])
            if match and payload==instagram_profile_input(match[1],limit):
                return
        if urls and (actor==TT or '/explore/tags/' not in urls[0]):
            from live_discovery import post_identity
            if (len(urls)<=limit and all((post_identity(u) or (None,))[0]==platform for u in urls)
                    and payload==media_lookup_input(platform,urls)):
                return
            raise ValueError('invalid media URLs')
    if actor in (REDDIT,X) and 'startUrls' in payload:
        batch=payload['startUrls']
        if not isinstance(batch,list) or not 1<=len(batch)<=limit:
            raise ValueError('invalid batch')
        if actor==X:
            if set(payload)=={'startUrls'} and all((original_key(u) or (None,))[0]=='X' for u in batch):
                return
        else:
            common=dict(startUrls=batch,includeNSFW=False,aiAnalysis=False)
            if (len(batch)==1 and set(batch[0])=={'url'} and
                re.fullmatch(r'https://www\.reddit\.com/r/[a-zA-Z0-9_]{2,40}/new/',batch[0]['url'])
                and payload==dict(common,maxPostsCount=limit,postedAfter='30 days',crawlCommentsPerPost=False)):
                return
            expand=payload.get('crawlCommentsPerPost') is True
            if (len(batch)*(4 if expand else 1)==limit and all(set(u)=={'url'} and
                    (original_key(u['url']) or (None,))[0]=='Reddit' for u in batch)
                    and payload==dict(common,maxPostsCount=1,crawlCommentsPerPost=expand,
                        maxCommentsPerPost=3 if expand else 0,searchPosts=False,searchComments=False)):
                return
        raise ValueError('invalid original URLs')
    key, count, fixed = {
        X: ('searchQueries','maxTweetsPerQuery', dict(searchType='Latest',tweetLanguage='en',excludeRetweets=True)),
        REDDIT: ('searchTerms','maxPostsCount', dict(searchPosts=True,searchComments=False,
            searchCommunities=False,searchTime='month',maxCommentsCount=0,maxCommentsPerPost=0,
            crawlCommentsPerPost=False,includeNSFW=False)),
        IG: ('directUrls','resultsLimit',dict(resultsType='posts',onlyPostsNewerThan='90 days',addParentData=True)),
        TAG: ('hashtags','resultsLimit',dict(keywordSearch=True,resultsType='reels')),
        TT: ('searchQueries','resultsPerPage',dict(searchSection='/video',shouldDownloadVideos=False,
            shouldDownloadCovers=False,downloadSubtitlesOptions='NEVER_DOWNLOAD_SUBTITLES',
            aiVideoDescription=False,aiVideoSummary=False))
    }[actor]
    values = payload.get(key)
    if not isinstance(values,list) or len(values)!=1 or not isinstance(values[0],str):
        raise ValueError('one search required')
    value = values[0]
    if actor==IG:
        if not re.fullmatch(r'https://www\.instagram\.com/explore/tags/[A-Za-z0-9_]{3,50}/',value):
            raise ValueError('unsafe tag')
    elif not 1 <= len(value) <= 600 or re.search(r'://|[\r\n]',value):
        raise ValueError('invalid search')
    if actor==X:
        from datetime import date
        fixed['start']=date.fromisoformat(payload['start']).isoformat()
    if actor==REDDIT:
        if payload.get('searchTime')=='year':
            fixed=dict(searchPosts=True,searchComments=False,searchTime='year',crawlCommentsPerPost=False,includeNSFW=False)
        fixed['searchSort']='relevance'
        if 'withinCommunity' in payload and re.fullmatch(r'[a-zA-Z0-9_]{2,40}',payload['withinCommunity']):
            fixed['withinCommunity']=payload['withinCommunity']
    if payload != {**fixed,key:values,count:limit}:
        raise ValueError('unsupported Actor options')


@asynccontextmanager
async def session(headers):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    async with httpx.AsyncClient(headers=headers,timeout=8,follow_redirects=False,trust_env=False) as client:
        async with streamable_http_client(ENDPOINT,http_client=client,terminate_on_close=False) as streams:
            async with ClientSession(*streams[:2]) as conn:
                await conn.initialize()
                yield conn


def schemas(tools):
    props={tool.name:tool.inputSchema['properties'] for tool in tools}
    if (not {'actor','input','waitSecs','callOptions'} <= props[START].keys()
            or not {'build','maxTotalChargeUsd','maxItems','timeout'} <= props[START]['callOptions']['properties'].keys()
            or not {'datasetId','limit','offset'} <= props[READ].keys()):
        raise ValueError('MCP schema changed')


async def preflight(headers):
    async with asyncio.timeout(10), session(headers) as conn:
        schemas((await conn.list_tools()).tools)


class ToolRejected(ValueError):
    """A tool-level failure, distinct from an invalid or mismatched dataset."""


def tool_reply(result):
    if result.isError:
        raise ToolRejected('tool rejected request')
    data=result.structuredContent
    if data is None:
        # Some MCP servers serialize a single JSON object in a text block.
        blocks=getattr(result,'content',[])
        if len(blocks)==1 and blocks[0].type=='text':
            data=json.loads(blocks[0].text)
    if not isinstance(data,dict):
        raise ValueError('missing structured result')
    return data


async def call(headers,name,args):
    # Never repeat call-actor, even when the response cannot be decoded.
    attempts=2 if name==READ else 1
    for attempt in range(attempts):
        try:
            async with asyncio.timeout(12), session(headers) as conn:
                result=await conn.call_tool(name,args)
            return tool_reply(result)
        except Exception as error:
            if attempt+1==attempts or not transient_read(error):
                raise
            await asyncio.sleep(.25)


def transient_read(error):
    if isinstance(error,ExceptionGroup):
        return all(transient_read(cause) for cause in error.exceptions)
    if isinstance(error,httpx.HTTPStatusError):
        return error.response.status_code in (502,503,504)
    return isinstance(error,(TimeoutError,httpx.TransportError))


async def route(headers, actor, payload, limit, cap, seconds, *, schema_verified=False):
    mode=os.getenv('OUTLOUD_APIFY_TRANSPORT','mcp')
    if mode=='direct':
        return False
    if mode not in ('mcp','fallback'):
        raise ValueError('provider paused')
    validate(actor,payload,limit,cap,seconds)
    try:
        if not schema_verified:
            try:
                await preflight(headers)
            except Exception as error:
                if not transient_read(error):
                    raise
                await asyncio.sleep(.25)
                await preflight(headers)
    except Exception:
        # Only allow direct routing before any invocation or reservation.
        if mode=='fallback':
            import logging
            logging.getLogger(__name__).warning('Apify MCP preflight failed before submission, using configured direct fallback')
            return False
        raise
    return True


def check_pending(path,actor):
    # An uncertain submission must also block a later worker or a transport switch.
    if not os.path.isfile(path):
        return
    with sqlite3.connect(path) as db:
        if (db.execute("SELECT 1 FROM sqlite_master WHERE name='mcp_requests'").fetchone() and
                db.execute("""SELECT 1 FROM mcp_requests m LEFT JOIN apify_budget_runs r
                  ON r.reservation=m.reservation WHERE m.actor=? AND
                  (m.status='uncertain' OR r.actual IS NULL)
                  AND NOT EXISTS (
                    SELECT 1 FROM provider_spend hold JOIN provider_spend settlement
                      ON settlement.id='settled:'||hold.id
                    WHERE hold.id=m.reservation AND m.status='audit_no_matching_run'
                      AND m.run_id IS NULL AND r.reservation IS NULL
                      AND settlement.settlement_kind IN ('audit_no_matching_run','audit_no_matching_run_after_5h')
                      AND hold.reserved>0 AND settlement.reserved=-hold.reserved
                  )""",(actor,)).fetchone()):
            raise ValueError('outstanding Actor request')


async def start(headers,path,reservation,actor,payload,limit,cap,seconds,*,owner=None):
    validate(actor,payload,limit,cap,seconds)
    with sqlite3.connect(path) as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS mcp_requests(
          reservation TEXT PRIMARY KEY, actor TEXT, run_id TEXT UNIQUE, dataset TEXT,
          build TEXT, status TEXT, created INTEGER DEFAULT(unixepoch()))""")
        if db.execute("SELECT 1 FROM mcp_requests WHERE actor=? AND status='uncertain'",(actor,)).fetchone():
            raise ValueError('pending submission')
        db.execute("INSERT INTO mcp_requests(reservation,actor,build,status) VALUES(?,?,?,'uncertain')",
                   (reservation,actor,BUILDS[actor]))
    result=await call(headers,START,dict(actor=actor.replace('~','/'),input=payload,waitSecs=0,
        callOptions=dict(build=BUILDS[actor],timeout=seconds,maxItems=limit,maxTotalChargeUsd=float(cap))))
    run=result['runId']
    if not re.fullmatch('[a-zA-Z0-9]+',run):
        raise ValueError('invalid run')
    with sqlite3.connect(path) as db:
        db.execute("UPDATE mcp_requests SET run_id=?,status='accepted' WHERE reservation=?",(run,reservation))
        if owner:
            db.execute("INSERT INTO apify_budget_runs(run_id,reservation,owner) VALUES(?,?,?)",
                       (run,reservation,owner))
    return run


async def read_page(headers,dataset,offset,size):
    # Reopen MCP at the failed offset. Large posts can exceed tool response
    # limits even when the actor finished successfully. Never restart the actor.
    while True:
        try:
            page=await call(headers,READ,dict(datasetId=dataset,limit=size,offset=offset))
            return page,size
        except (ToolRejected, json.JSONDecodeError):
            if size==1:
                raise
            size=max(1,size//2)


async def items(headers,path,run,limit):
    dataset=run['defaultDatasetId']
    with sqlite3.connect(path) as db:
        row=db.execute('UPDATE mcp_requests SET status=?,build=? WHERE run_id=? AND dataset=? RETURNING reservation',
            (run['status'],run.get('buildId'),run['id'],dataset)).fetchone()
        if not row:
            raise ValueError('unbound dataset')
    rows=[]
    expected=None
    while len(rows)<limit:
        size=min(10,limit-len(rows))
        page,size=await read_page(headers,dataset,len(rows),size)
        batch=page['items']
        total=page['totalItemCount']
        if expected is None:
            expected=total
        if (type(total)!=int or total!=expected or total<0 or page.get('itemCount',len(batch))!=len(batch)
                or page['datasetId']!=dataset or page['offset']!=len(rows) or not isinstance(batch,list)
                or len(batch)>size or total>limit or len(rows)+len(batch)>total
                or (not batch and len(rows)<total)):
            raise ValueError('incomplete or inconsistent dataset')
        rows.extend(batch)
        if len(rows)==total:
            return rows
    return rows


if __name__=='__main__':
    import logging
    logging.disable(logging.CRITICAL)
    if not os.getenv('APIFY_TOKEN'):
        raise SystemExit('APIFY_TOKEN required')
    try:
        asyncio.run(preflight({'Authorization':'Bearer '+os.environ['APIFY_TOKEN']}))
    except Exception:
        raise SystemExit('MCP preflight failed. Check credentials, connectivity and schema.')
    print('Required tools available. No Actor started.')
