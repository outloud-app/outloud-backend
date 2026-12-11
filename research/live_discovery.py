"""Native-first research with explicit provider gates and bounded spend.
Public-index acquisition is an opt-in diagnostic, never a silent fallback.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from provider_budget import project_budget, spend_scope, submit
import hashlib
import json
import logging
from collections import Counter
from contextlib import ExitStack
import re
import time
from urllib.parse import quote, urlsplit, urlunsplit
import httpx
from product_profile import clean, explicit_problem, profile_for, terms
from research_quality import select_results, MAX_RESULTS, LANE_LIMITS

ENDPOINT='https://mcp.exa.ai/mcp'
VERSION=35
RUN_DIAGNOSTICS=('retrieval','evaluation_failures','missing_verdicts','product_context','provider_configuration',
                 'acquisition_blocker','stopping_condition','evaluation_retry_at')

class ResearchUnavailable(Exception):
    def __init__(self, message, failures=(), report=None):
        super().__init__(message)
        self.evaluation_failures = list(failures)
        self.quality_report = report or {}


def provider_cache_signature():
    from research_providers import configuration,EVALUATION_VERSION
    config=configuration()
    from research_routing import mode
    import os
    execution=':execution=cached_only' if os.environ.get('OUTLOUD_RESEARCH_CACHE_ONLY')=='1' else ''
    return ':retrieval='+mode()+execution+(f":providers:media={config['media']}:evaluation={config['evaluation']}:policy={EVALUATION_VERSION}" if config['enabled'] else '')


def cache_key(project):
    return hashlib.sha256(json.dumps(project.model_dump(),sort_keys=True).encode()).hexdigest()


def search_plan(project):
    problem=clean(project.problem or project.description,650)
    audience=clean(project.audience,220)
    seeds=', '.join(getattr(project, 'keywords', []))
    context=f"Audience: {audience}. Problem to solve: {problem}"
    if seeds: context += f". Related research topics: {seeds}"
    since=datetime.now(timezone.utc).year-1
    short_problem=re.split(r'[.!?]',problem)[0][:160]
    # Prefer a concrete task phrase over a long bundle of niche keywords.
    phrases=re.findall(r'\b(?:watch|watching|monitoring|tracking|logging|manually|missing|finding|searching)\b[^.!?]{4,65}',problem,re.I)
    social_focus=phrases[-1] if phrases else short_problem
    query_context=f'{short_problem}. {clean(audience,90)}'
    objective=(f'Find original public posts from the last 12 months, prioritising the last 90 days. {context}. '
       'For conversations match the frustration, task or desired outcome. For creative media also find entertaining niche experiences, useful techniques and visual demonstrations for the same audience; mentioning the exact software features is not required. '
       'Exclude profit guarantees, trading signals for sale, unrelated industry news and empty profile/search pages. '
       'For social videos/images find relevant niche inspiration as well as posts about that problem. Competitors must be products solving the same customer job. '
       'For discussions find people asking for help or describing that problem. Preserve original text, publication date, author, '
       'and original post URL. Do not invent engagement, media or popularity.')
    return [
        ('Reddit',f'site:reddit.com Find Reddit discussions where people describe this problem or ask for related tools: {context}'),
        ('X',f'site:x.com after:{since}-11-01 people discussing this frustration or asking for solutions: {context}'),
        ('Instagram',f'site:instagram.com {social_focus} solutions'),
        ('TikTok',f'site:tiktok.com {social_focus} solutions'),
    ],objective


def exa_search_payload(query, objective):
    return {'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':'web_search_exa','arguments':{'query':query,'objective':objective,'numResults':8}}}


def call_search(query,objective):
    with httpx.Client(timeout=18,follow_redirects=False) as client:
        response=client.post(ENDPOINT,headers={'Accept':'application/json, text/event-stream'},json=exa_search_payload(query,objective))
    return exa_search_text(response)


def exa_search_text(response):
    if response.status_code!=200:
        raise ResearchUnavailable('Public search is temporarily unavailable. Please try again shortly.')
    body=response.text
    if len(body)>1500000:
        raise ResearchUnavailable('The search response was too large. Please try again.')
    if 'data: ' in body:
        envelopes=[]
        for line in body.splitlines():
            if line.startswith('data: '):
                try: envelopes.append(json.loads(line[6:]))
                except ValueError: pass
        envelope=next((item for item in envelopes if isinstance(item,dict) and ('result' in item or 'error' in item)),{})
    else:
        envelope=response.json()
    if envelope.get('error') or envelope.get('result',{}).get('isError'):
        raise ResearchUnavailable('Public search is busy. Please try again shortly.')
    return '\n'.join(block.get('text','') for block in envelope.get('result',{}).get('content',[]) if block.get('type')=='text')


def fresh_query(platform, query, lane=None):
    """Search hints narrow acquisition; only original publication proves recency."""
    days = 30 if lane=='conversations' or (lane is None and platform in ('Reddit','X')) else 365
    cutoff = (datetime.now(timezone.utc)-timedelta(days=days)).date().isoformat()
    return query+' after:'+cutoff


def semantic_search_plan(project, brief, community_feeds=False):
    from collect_public import problem_query
    brief={**brief,**{lane:[phrase for phrase in brief[lane] if problem_query(phrase)]
                     for lane in ('for_you','conversations','competitors')}}
    plan=[]
    communities=brief.get('subreddits', [])[:3]
    for index, phrase in enumerate(brief['conversations'][:3]):
        if community_feeds and index<len(communities):
            plan.append(('Reddit', 'community-feed:'+communities[index]))
        else:
            domain='reddit.com/r/'+communities[index] if index<len(communities) else 'reddit.com'
            plan.append(('Reddit', 'site:'+domain+' '+phrase))
    plan.extend(('Reddit','site:reddit.com '+phrase) for phrase in brief['conversations'][3:6])
    plan.extend(('X','site:x.com '+phrase) for phrase in brief['conversations'][:4])
    for platform,domain in (('Instagram','instagram.com'),('TikTok','tiktok.com')):
        plan.extend((platform,'site:'+domain+' '+phrase) for index,phrase in enumerate(brief['for_you']) if index in (0,2,4,5))
        known=getattr(project,'competitors',[])
        plan.extend((platform,'site:'+domain+' '+(known[index]+' ' if index<len(known) else '')+phrase) for index,phrase in enumerate(brief['competitors'][:2]))
    return plan[:24]


def post_identity(url):
    try:
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port not in (None,443):return None
        host=parsed.hostname.lower().removeprefix('www.')
        path=parsed.path
        if host=='reddit.com' and re.search(r'/r/[^/]+/comments/[^/]+',path):platform='Reddit'
        elif host in ('x.com','twitter.com') and re.search(r'/[^/]+/status/\d+',path):platform='X'
        elif host=='instagram.com' and re.search(r'^/(p|reel|reels)/[^/]+',path):platform='Instagram'
        elif host=='tiktok.com' and re.search(r'^/@[^/]+/video/\d+',path):platform='TikTok'
        else:return None
        return platform,urlunsplit(('https',host,path.rstrip('/')+'/', '', ''))
    except (ValueError,AttributeError):return None


def plain_excerpt(text,title=''):
    # Remove index wrappers and comment chains while preserving the author's prose.
    text=re.split(r'\n(?:\.\.\.|\*\*u/|>\s)',text)[0]
    text=re.sub(r'\[([^\]]+)\]\([^)]*\)',r'\1',text)
    text=re.sub(r'[*_`#]','',text)
    text=re.sub(r'TikTok - Make Your Day','',text)
    text=re.sub(r'Posted by\s+u/[^ ]+\s+in\s+r/[^ ]+.*?\bUTC\s*','',text,flags=re.I)
    text=re.sub(r'^Profile\s+More\s+Log in\s+©\s+\d{4}\s+TikTok\s*','',text,flags=re.I)
    text=re.sub(r'(?m)^---\s*$','',text)
    lines=[]
    title_key=re.sub(r'[^a-z0-9]','',title.lower().split(' : r/')[0])
    for line in text.splitlines():
        line=line.strip()
        key=re.sub(r'[^a-z0-9]','',line.lower())
        if not line or key==title_key:continue
        if re.match(r'^(?:Posted by|Published:|Author:|URL:|Title:|Image \d+:|\d+ (?:points|comments|votes)\b)',line,re.I):continue
        if re.match(r'^(?:u/|r/).*?[·•]\s*\d+ (?:points|comments)',line,re.I):continue
        lines.append(line)
    result=clean(' '.join(lines),8000)
    simple_title=title.split(' : r/')[0].strip()
    if result.lower().startswith(simple_title.lower()):result=result[len(simple_title):].lstrip(' .:–—-|')
    return result


def publication(value):
    if not isinstance(value,str) or not value.strip():return None,None
    try:
        date=datetime.fromisoformat(value.replace('Z','+00:00'))
        if date.tzinfo is None:date=date.replace(tzinfo=timezone.utc)
        age=(datetime.now(timezone.utc)-date).days
        return date.isoformat(),age
    except (ValueError,TypeError):return None,None


def problem_match(project,text):
    # Problem words are mandatory; broad category overlap alone cannot qualify a post.
    def stems(value):
        aliases={'notification':'alert','notifications':'alert','notified':'alert','notify':'alert','alerts':'alert',
                 'monitoring':'monitor','monitors':'monitor','watching':'monitor','watch':'monitor','watches':'monitor',
                 'scanning':'scan','scans':'scan','scanner':'scan','scanners':'scan',
                 'patterns':'setup','pattern':'setup','setups':'setup','missed':'miss','missing':'miss'}
        return {aliases.get(word,re.sub(r'(?:ing|ed|s)$','',word) if len(word)>5 else word) for word in terms(value)}
    problem=stems(explicit_problem(project) or project.description)
    words=stems(text)
    overlap=problem & words
    generic={'app','software','product','tool','tools','potential','opportunities','users','automatically'}
    generic |= {'all','day','days','time','hours','often','never','while','away','need','just','have','more'}
    generic |= {re.sub(r'(?:ing|ed|s)$','',word) if len(word)>5 else word for word in generic}
    specific=overlap-generic
    return specific, len(overlap)


def social_preview(platform,url):
    # Official embedded players handle original media; page URLs are never video files.
    path=urlsplit(url).path
    if platform=='TikTok':return {'provider':'tiktok','id':path.rstrip('/').split('/')[-1]}
    if platform=='Instagram':return {'provider':'instagram','id':path.strip('/').split('/')[1],'path':path.strip('/').split('/')[0]}
    return None


def author_label(value, platform, url):
    value=clean(value,100)
    if value.lower() not in ('','n/a','unknown','none','null'):
        return value
    path=urlsplit(url).path
    if platform in ('TikTok','X'):
        handle=path.strip('/').split('/')[0]
        return handle if handle.startswith('@') else '@'+handle
    if platform=='Reddit':
        community=re.search(r'/r/([^/]+)',path)
        return 'r/'+community.group(1) if community else 'Reddit discussion'
    return 'Instagram post'


def reddit_metadata_metrics(text):
    """Only the index's explicit post header, never numbers quoted in the body."""
    normalized=re.sub(r'[*_`#]','',text)
    header=re.search(r'(?:^|\n)Posted by\s+u/[^\n]{0,400}?\bUTC\b',normalized,re.I)
    if not header:return None
    score=re.search(r'(?<![\w.])(-?\d[\d,]*)\s+points\b',header.group(),re.I)
    comments=re.search(r'(?<![\w.])(\d[\d,]*)\s+comments\b',header.group(),re.I)
    if not score and not comments:return None
    metrics={'provider':'exa_index_metadata','checked_at':datetime.now(timezone.utc).isoformat()}
    if score:metrics['score']=int(score.group(1).replace(',',''))
    if comments:metrics['comments']=int(comments.group(1).replace(',',''))
    return metrics


def parse_results(text,project):
    from research_providers import CollectionRows, configuration
    provider=configuration()
    semantic=provider['enabled'] and provider['evaluation']
    context=terms(' '.join([project.description,project.audience,project.problem,*project.features]))
    sources=[]
    blocks=re.split(r'(?m)^Title:\s*',text)[1:]
    for block in blocks:
        title=clean(re.split(r'(?m)^URL:',block)[0],400)
        title=re.sub(r'\s*(?:\| Instagram|\| TikTok|: r/[^ ]+)$','',title).strip()
        url=re.search(r'(?m)^URL:\s*(https://\S+)',block)
        identity=post_identity(url.group(1)) if url else None
        if not identity:continue
        platform,canonical=identity
        raw=re.split(r'(?m)^(?:Highlights|Text|Content):\s*',block,maxsplit=1)
        excerpt=plain_excerpt(raw[1],title) if len(raw)>1 else ''
        if title.lower() in ('n/a','unknown','none','null','tiktok','instagram'):
            title=clean(excerpt,160)
        if len(title)<8 or (len(excerpt)<30 and platform not in ('Instagram','TikTok')):continue
        if len(excerpt)<30 and len(title)<30:continue
        overlap=sorted(context & terms(title+' '+excerpt))
        title_words=terms(title)-{'time','day','hours','looking','using','new','real','good','software','building'}
        specific,problem_score=problem_match(project,title+' '+excerpt)
        if not semantic and (len(overlap)<2 or len(specific)<2):continue
        author=re.search(r'(?m)^Author:\s*(.+)',block)
        published=re.search(r'(?m)^Published:\s*(\S+)',block)
        published_at,age=publication(published.group(1) if published else None)
        if age is not None and (age>365 or age < -2):continue
        video=platform=='TikTok' or platform=='Instagram' and '/reel' in canonical
        section='conversations' if platform in ('Reddit','X') else 'discover'
        competitor=section=='discover' and bool(re.search(r'\b(?:our|my|try|built|introducing|download)\b',title+' '+excerpt,re.I)) and bool(re.search(r'\b(?:app|software|platform|scanner|service|tool)\b',title+' '+excerpt,re.I))
        sources.append({'id':'live-'+hashlib.sha256(canonical.encode()).hexdigest()[:20], 'platform':platform,
          'kind':'Video' if video else 'Image' if platform=='Instagram' else 'Discussion',
          'title':title, 'author':author_label(author.group(1) if author else '',platform,canonical),
          'url':canonical,'summary':excerpt,'competitor':competitor,'section':section,'tone':'cream',
          'match_reason':'Addresses the problem you described: '+', '.join(sorted(specific)[:4])+'.','matched_terms':overlap[:8],
          'published_at':published_at,'preview':social_preview(platform,canonical),
          'evidence':{'type':'indexed_public_post','provider':'Exa','engagement_verified':False,'excerpt':True},'_score':problem_score+len(specific)*3+(3 if age is not None and age<=90 else 0)})
        if platform=='Reddit' and len(raw)>1:
            metrics=reddit_metadata_metrics(raw[1])
            if metrics:sources[-1]['metrics']=metrics
    return CollectionRows(sources,raw=len(blocks))


def revalidate_candidates(project,candidates):
    """Apply today's URL, excerpt, age and problem gates to older cached candidates."""
    from research_providers import configuration
    config=configuration()
    semantic=config['enabled'] and config['evaluation']
    output=[]
    for original in candidates:
        source=dict(original)
        if source.get('match_scope')=='market':
            source.pop('evaluation',None)
        identity=post_identity(source.get('url',''))
        if not identity or identity[0]!=source.get('platform'):continue
        source['url']=identity[1]
        if (source.get('evidence') or {}).get('type')!='original_platform_post':
            source['title']=re.sub(r'\s*:?\s+r/[^ ]+\s*$','',source.get('title','')).strip()
            source['summary']=plain_excerpt(source.get('summary',''),source.get('title',''))
        specific,_=problem_match(project,source.get('title','')+' '+source['summary'])
        # In semantic mode, retrieval must not discard broader niche inspiration
        # merely because its caption lacks the app's exact problem vocabulary.
        # These remain candidates, never recommendations without evaluation.
        if not semantic and len(specific)<2 and not source.get('evaluation') and not (source['platform'] in ('Instagram','TikTok') and problem_match(project,source.get('title','')+' '+source['summary'])[1]>=2):continue
        _,age=publication(source.get('published_at'))
        if age is not None and (age>365 or age < -2):continue
        source['matched_terms']=sorted(specific)
        source['author']=author_label(source.get('author',''),source['platform'],source['url'])
        output.append(source)
    return output


def merge_candidates(candidates):
    """An index snippet cannot overwrite an original caption and measured media."""
    unique={}
    for source in candidates:
        previous=unique.get(source['url'])
        def evidence_rank(item):
            evidence=item.get('evidence') or {}
            return (evidence.get('type')=='original_platform_post',bool(evidence.get('engagement_verified')),bool(item.get('media')),bool(item.get('thread_context')))
        if previous is None or evidence_rank(source)>evidence_rank(previous):unique[source['url']]=source
    return list(unique.values())


def balanced_candidates(project,candidates,limit=24):
    """Reserve evaluation room for audience needs, creative media and competitors.

    These heuristics retrieve candidates only. They never override semantic selection.
    """
    from research_quality import route_source,attention
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=100:
        raise ValueError('Candidate balance limit must be one to one hundred.')
    def rank(source):
        specific,overlap=problem_match(project,source.get('title','')+' '+source.get('summary',''))
        _,age=publication(source.get('published_at'))
        explicit_request=source['platform'] in ('Reddit','X') and bool(re.search(r'\b(?:looking for|is there|does anyone|can anyone|recommend(?:ations)?|any (?:service|tool|app))\b',source.get('title','')+' '+source.get('summary',''),re.I))
        return (attention(source)['status']=='qualified',explicit_request,len(specific)*3+overlap,
                age is not None and age<=90,source.get('url',''))
    groups=[]
    for platform in ('Reddit','X','Instagram','TikTok'):
        pool=sorted([s for s in candidates if s['platform']==platform],key=rank,reverse=True)
        lanes={lane:[s for s in pool if route_source(s)==lane] for lane in ('conversations','discover','competitors','reject')}
        selected=[]
        # Round robin keeps a flood of competing builder posts from removing the
        # only solution request or measured creative before the model sees it.
        order=('discover','competitors','conversations','reject') if platform in ('Instagram','TikTok') else ('conversations','competitors','reject','discover')
        for index in range(len(pool)):
            for lane in order:
                if index<len(lanes[lane]):selected.append(lanes[lane][index])
        groups.append(selected)
    output=[]
    for index in range(max((len(g) for g in groups),default=0)):
        for group in groups:
            if index<len(group):output.append(group[index])
            if len(output)>=limit:return output
    return output


@project_budget
def research_live(project,search=call_search,prior_candidates=(),on_progress=None,before_search=None,*,x_health=None):
    from research_providers import evaluation_coverage
    with ExitStack() as scope, evaluation_coverage() as reviewed:
        try:
            result = _research_live(project,search,prior_candidates,on_progress,before_search,scope,x_health)
            report = result['quality_report']
        except ResearchUnavailable as error:
            if error.evaluation_failures:
                error.quality_report.setdefault('evaluation_failures',error.evaluation_failures)
            record_missing_verdicts(error.quality_report,reviewed,project)
            record_run_context(project,error.quality_report,'unavailable')
            raise
        record_missing_verdicts(report,reviewed,project)
        record_run_context(project,report,result['mode'])
        return result


def record_missing_verdicts(report, reviewed, project):
    originals={url:state for (url,_,_),state in reviewed.items()}
    queued=set()
    if originals and callable(getattr(project,'model_dump',None)):
        from research_retrieval import connect, model_key
        with connect() as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='evaluation_jobs'").fetchone():
                queued={url for url, in db.execute(
                    "SELECT url FROM evaluation_jobs WHERE product_key=? AND state IN ('pending','retry','running')",
                    (model_key(project),))}
    def rate(values):
        attempted=len(values)
        missing=sum(not checked for _,(checked,_) in values)
        return {'attempted':attempted,'completed':attempted-missing,'missing':missing,'pending':missing,
                'queued':sum(not checked and url in queued for url,(checked,_) in values),
                'rate':missing/attempted if attempted else None}
    report['missing_verdicts']={**rate(list(originals.items())), 'lanes':{
        lane:rate([(url,state) for url,state in originals.items() if state[1]==lane])
        for lane in LANE_LIMITS}}
    totals=report['missing_verdicts']
    logging.getLogger(__name__).info('Research run: missing verdicts %d/%d',totals['pending'],totals['attempted'])


def record_run_context(project,report,outcome):
    import os
    from research_providers import configuration
    from research_quality import RELEASE_MINIMUM

    if callable(getattr(project,'model_dump',None)):
        from product_profile import research_context
        from research_retrieval import cached_model
        model=cached_model(project) or {}
        context=research_context(project,model)
        report['product_context']={key:context[key] for key in
            ('customer_problem','problem_source','product_job','audience','features','secondary_problems','problem_groups')}
        report['product_context']['uncertain']=(model.get('product_understanding') or {}).get('uncertain',{})
    report['provider_configuration']={**configuration(),
        'official_x_configured':bool(os.getenv('X_BEARER_TOKEN') or os.getenv('OUTLOUD_X_BEARER_TOKEN')),
        'media_start':os.getenv('OUTLOUD_MEDIA_START_ALLOWED')=='1',
        'conversation_start':os.getenv('OUTLOUD_CONVERSATION_START_ALLOWED')=='1',
        'global_reddit':os.getenv('OUTLOUD_GLOBAL_REDDIT_SEARCH')=='1',
        'cache_only':os.getenv('OUTLOUD_RESEARCH_CACHE_ONLY')=='1'}
    retrieval=report.get('retrieval',{})
    attempts=retrieval.get('native_collections',[])
    if report.get('acquisition_blocker'):
        stop=report['acquisition_blocker']
    elif (retrieval.get('x_canary') or {}).get('reason')=='NativeCapacityUnavailable' or any(
            row.get('error_type')=='NativeCapacityUnavailable' for row in attempts):
        stop='apify_monthly_capacity'
    elif report['provider_configuration']['cache_only']:
        stop='cache_only'
    elif outcome=='collected_store':
        stop='reused_collected_records'
    elif any('BudgetExceeded' in str(item.get('error_type','')) for item in attempts) or any(
            'BudgetExceeded' in failure['type'] for failure in report.get('evaluation_failures',[])):
        stop='budget_limited'
    elif any(item['status']=='empty_plan' for item in attempts) and not any(
            item['lane']=='conversations' and item['status']=='completed' for item in attempts):
        stop='conversation_plan_empty'
    else:
        stop='bounded_attempts_finished' if retrieval else outcome
    report['stopping_condition']=stop
    counts=report.get('lane_counts')
    if counts is not None:
        report['below_minimum']={lane:floor-counts.get(lane,0) for lane,floor in RELEASE_MINIMUM.items() if counts.get(lane,0)<floor}


def lane_funnel(collections, shortlisted, candidates, selected, quality):
    from research_providers import evaluation_lane
    source_lanes={source['id']:evaluation_lane(source) for source in candidates}
    decisions={source['id']:(source.get('evaluation') or {}).get('intent') for source in candidates}
    for source in selected:
        source_lanes[source['id']]=source['intent']
    rejections=sorted({(row['id'],row['reason']) for row in quality.get('rejected',[])})
    published={source['id'] for source in selected}
    funnel={}
    for lane in LANE_LIMITS:
        completed=[item for item in collections if item['lane']==lane and item['status']=='completed']
        raw=[item['raw'] for item in completed if item.get('raw') is not None]
        source_ids={identifier for item in completed for identifier in item.get('source_ids',[])}
        reasons={'semantic':Counter(),'deterministic':Counter()}
        for identifier,reason in rejections:
            if identifier in published or source_lanes.get(identifier)!=lane:
                continue
            gate='semantic' if decisions.get(identifier)=='irrelevant' and reason.startswith('Semantic evaluation') else 'deterministic'
            reasons[gate][reason]+=1
        funnel[lane]={'raw_rows':sum(raw) if raw else None,'responses_without_raw_count':len(completed)-len(raw),
            'normalized_rows':sum(item.get('normalized',item['returned']) for item in completed),
            'unique_originals':len(source_ids),'shortlisted':len(shortlisted[lane]),
            'qualified':quality['qualified_counts'][lane],'published':quality['lane_counts'][lane],
            'rejections':{gate:dict(counts) for gate,counts in reasons.items()}}
    return funnel


def deficient_lanes(counts):
    from research_quality import RELEASE_MINIMUM
    order=('conversations','competitors','discover')
    return tuple(sorted((lane for lane in order if counts.get(lane,0)<RELEASE_MINIMUM[lane]),
        key=lambda lane:counts.get(lane,0)/RELEASE_MINIMUM[lane]))


def _research_live(project,search,prior_candidates,on_progress,before_search,scope,x_health):
    import os
    # Opening an already researched product must not depend on another paid
    # planning, embedding or collection call. This explicit local mode reads
    # exact-product verdicts and still applies current intent/date checks.
    if os.environ.get('OUTLOUD_RESEARCH_CACHE_ONLY')=='1':
        from workspace_refresh import refresh
        snapshot={'discover':[source for source in prior_candidates if source.get('section')=='discover'],
                  'conversations':[source for source in prior_candidates if source.get('section')=='conversations'],
                  'mode':'collected_store',
                  'search_version':VERSION,'category':project.category,'profile':profile_for(project),
                  'checked':datetime.now(timezone.utc).isoformat()}
        from research_routing import mode
        result=refresh(project,snapshot,previous_snapshot={'discover':[],'conversations':[]},native_only=mode()=='native')
        result['research_issues']=['Fresh collection is paused; showing previously verified sources only.']
        result['quality_report']['launch_ready']=False
        result['quality_report']['blockers']=list(dict.fromkeys(result['quality_report']['blockers']+result['research_issues']))
        if on_progress:on_progress({'stage':'ready','discover':result['discover'],'conversations':result['conversations']})
        return result
    from research_routing import mode,media_plan
    # An injected test/search adapter remains a deliberate indexed diagnostic.
    acquisition=mode() if search is call_search else 'indexed'
    from research_quality import is_native_source
    plan,objective=search_plan(project)
    planning_mode='problem_phrases'
    from research_providers import (CollectionRows, collection_stats, configuration, evaluation_failure,
        evaluation_lane, evaluation_lanes, EvaluationUnavailable, gemini_daily_resume_at, search_brief)
    from provider_budget import BudgetExceeded
    provider=configuration()
    sources=[];failures=[];native_issues=[];reusable=[];collection_counts=[]
    daily_blocker='gemini_daily_quota'
    daily_message='Research review has reached its daily provider limit.'

    def resume_at():
        return gemini_daily_resume_at() if provider['enabled'] and provider['evaluation'] else None

    def pause_for_daily_limit():
        retry_at=resume_at()
        if retry_at is None:
            return None
        metadata={'acquisition_blocker':daily_blocker,'evaluation_retry_at':retry_at}
        if not reusable:
            raise ResearchUnavailable(daily_message,report=metadata)
        reuse_report.update(metadata,launch_ready=False)
        reuse_report['blockers'].append(daily_message)
        return collected_results([daily_message])

    def collected_results(issues):
        return {'discover':[s for s in reusable if s['section']=='discover'],'conversations':[s for s in reusable if s['section']=='conversations'],'quality_report':reuse_report,'research_issues':issues,
                'limit':MAX_RESULTS,'lane_limits':dict(LANE_LIMITS),'mode':'collected_store','planning_mode':planning_mode,'search_version':VERSION,'category':project.category,'profile':profile_for(project),'checked':datetime.now(timezone.utc).isoformat(),
                'coverage':{platform:sum(s['platform']==platform for s in reusable) for platform in ('Instagram','TikTok','X','Reddit')},'unavailable_platforms':[],
                'notice':'Matched from collected public posts. Dates and engagement reflect their last retrieval.'}
    from research_providers import remember_public_sources,remembered_candidates
    # Store-first retrieval: public facts are reusable, product verdicts remain isolated.
    stored=merge_candidates(remembered_candidates(project)+list(prior_candidates))
    if acquisition=='native':stored=[source for source in stored if is_native_source(source)]
    if provider['enabled'] and provider['evaluation']:
        from research_providers import cached_evaluations
        checked=cached_evaluations(project,stored)
        reusable,reuse_report=select_results(project,checked,require_evaluation=True,native_only=acquisition=='native')
        if on_progress and reusable:on_progress({'stage':'collecting','discover':[s for s in reusable if s['section']=='discover'],'conversations':[s for s in reusable if s['section']=='conversations']})
        # A complete checked mix can be served without another network search.
        if reuse_report['launch_ready'] and os.getenv('OUTLOUD_RESEARCH_FORCE_LIVE')!='1':
            return collected_results([])
        if paused:=pause_for_daily_limit():
            return paused
    apify_blocker=None
    official_x=bool(os.getenv('X_BEARER_TOKEN') or os.getenv('OUTLOUD_X_BEARER_TOKEN'))
    if provider['enabled'] and any(os.environ.get(g)=='1' for g in ('OUTLOUD_MEDIA_SEARCH_ALLOWED','OUTLOUD_CONVERSATION_START_ALLOWED')):
        from native_access import require,NativeAccessUnavailable,NativeCapacityUnavailable
        try:require()
        except NativeCapacityUnavailable as error:
            apify_blocker='apify_monthly_capacity'
            native_issues.append(str(error))
        except NativeAccessUnavailable as error:
            if not official_x:
                raise ResearchUnavailable(str(error),report={'acquisition_blocker':'apify_access_unavailable'}) from None
            apify_blocker='apify_access_unavailable'
            native_issues.append(str(error))
    brief={}
    planning_failures=[]
    if provider['enabled'] and provider['evaluation']:
        try:
            brief=search_brief(project)
            if acquisition=='indexed':
                plan=semantic_search_plan(project,brief,community_feeds=search is call_search)
            planning_mode='semantic_phrases'
        except BudgetExceeded as error:
            failure = {**evaluation_failure(error, 0),'lane':'shared'}
            if acquisition!='native':
                raise ResearchUnavailable(failure['message'], [failure]) from None
            planning_failures.append(failure)
            planning_mode='native_product_brief'
        except Exception as error:
            failure = evaluation_failure(error, 0)
            native_issues.append('Product query planning: ' + failure['message'])
            if acquisition!='native':
                raise ResearchUnavailable('Product analysis is temporarily unavailable. Your project is saved; retry research without entering it again.') from None
            # Native adapters plan their own queries using the product brief.
            # A missing indexed search plan must not block those adapters.
            planning_failures.append({**failure,'lane':'shared'})
            planning_mode='native_product_brief'
        if paused:=pause_for_daily_limit():
            return paused
    if callable(getattr(project,'model_dump',None)):
        from provider_budget import market_budget, project_market
        scope.enter_context(market_budget(project_market(project)))
        # The first plan may establish a category/problem cluster that differs
        # from the raw-brief fallback used before planning.
        if brief:
            stored=merge_candidates(remembered_candidates(project)+stored)
            if acquisition=='native':stored=[row for row in stored if is_native_source(row)]
    if provider['enabled'] and provider['evaluation'] and os.environ.get('OUTLOUD_PAID_RESEARCH')=='1':
        from provider_budget import hold_evaluation
        from research_providers import evaluation_models, gemini_reservation
        try:
            batches=max(1,min(4,int(os.environ.get('OUTLOUD_INITIAL_EVALUATION_BATCHES','4'))))
            unit=gemini_reservation(evaluation_models()[0],160_000,4096)
            scope.enter_context(hold_evaluation(unit*batches))
        except BudgetExceeded as error:
            failure = evaluation_failure(error,0)
            if not reusable:
                raise ResearchUnavailable(failure['message'],[failure]) from None
            from workspace_refresh import refresh
            return refresh(project,{'discover':[],'conversations':[],
                'research_issues':[failure['message']],'mode':'collected_store'},
                candidates=stored,native_only=acquisition=='native')
    retry_seconds=float(os.getenv('OUTLOUD_RESEARCH_FOREGROUND_RETRY_SECONDS','0'))
    retry_used=0
    initial_deficits=deficient_lanes(Counter(source['intent'] for source in reusable))
    if retry_seconds>0 and initial_deficits and provider['enabled'] and provider['evaluation'] and callable(getattr(project,'model_dump',None)):
        from evaluation_worker import retry_project
        before_retry=time.monotonic()
        recovered=retry_project(project,min(12,retry_seconds),preferred_lanes=initial_deficits)
        retry_used+=time.monotonic()-before_retry
        if recovered:
            reusable,_=select_results(project,reusable+recovered,True,acquisition=='native')
    locations={}
    from research_quality import RELEASE_MINIMUM
    counts=Counter(s['intent'] for s in reusable)
    deficits=deficient_lanes(counts)
    followed_communities=[]
    for followed in getattr(project,'followed_sources',[]):
        if followed.platform=='Reddit':
            match=re.search(r'(?:^|/)r/([A-Za-z0-9_]{2,40})(?:/|$)',followed.url or followed.name)
            if match:
                followed_communities.append(match[1])
    suggested_communities=brief.get('subreddits',[])
    if acquisition=='native' and os.environ.get('OUTLOUD_SOURCE_DISCOVERY')=='1' and provider['enabled']:
        from source_discovery import source_locations
        from app import page_metadata
        locations=source_locations(project,call_search,page_metadata,
            want_publishers=not apify_blocker and counts['competitors']<RELEASE_MINIMUM['competitors'],
            want_communities=counts['conversations']<RELEASE_MINIMUM['conversations'],before_search=before_search)
        native_issues.extend(locations['issues'])
    brief={**brief,'subreddits':list(dict.fromkeys([*followed_communities,*locations.get('subreddits',[]),*suggested_communities]))}
    can_plan_native=planning_mode in ('semantic_phrases','native_product_brief')
    plan=plan[:24]
    if on_progress:on_progress({'stage':'collecting','discover':[s for s in reusable if s['section']=='discover'],'conversations':[s for s in reusable if s['section']=='conversations']})
    cutoff=(datetime.now(timezone.utc)-timedelta(days=30)).date().isoformat()
    plan=[(platform,fresh_query(platform,query) if not query.startswith('community-feed:') else query) for platform,query in plan]
    def retrieve(platform,query):
        if before_search:before_search()
        if query.startswith('community-feed:'):
            from community_feeds import fetch_recent
            return fetch_recent(query.split(':',1)[1])
        return parse_results(search(query,objective+(f' Audience discussions must be published on or after {cutoff}. Return publication dates; exclude older or undated discussions.' if platform in ('Reddit','X') else ' Include established popular niche creatives from the last 12 months as well as recent posts.')),project)
    # The connected Apify free account permits five active runs. Leave one
    # slot free instead of launching six actors and losing a whole platform.
    audit_live=os.getenv('OUTLOUD_RESEARCH_FORCE_LIVE')=='1'
    x_canary=None
    x_adapter=None
    conversation_plans={}
    conversation_candidates=[]
    early_checked=[]
    early_failures=list(planning_failures)
    early_attempted=set()

    def publish_checked(rows):
        chosen,_=select_results(project,reusable+early_checked+rows,require_evaluation=True,native_only=acquisition=='native')
        if chosen:
            on_progress({'stage':'evaluating','discover':[s for s in chosen if s['section']=='discover'],
                         'conversations':[s for s in chosen if s['section']=='conversations']})

    def failed_batch(error, batch):
        if isinstance(error, EvaluationUnavailable):
            return error.failure_reasons
        return [{**evaluation_failure(error,len(batch)),'lanes':evaluation_lanes(batch)}]

    def evaluate_early(rows):
        # Start with a small verified batch while slower native collectors and
        # account discovery are pending. The main pass reuses these verdicts.
        if not on_progress or acquisition!='native' or not (provider['enabled'] and provider['evaluation']) or len(early_attempted)>=16:
            return
        from research_providers import evaluate
        pending=[row for row in rows if row['id'] not in early_attempted and is_native_source(row)]
        batch=balanced_candidates(project,pending,limit=min(8,16-len(early_attempted))) if pending else []
        if not batch:return
        early_attempted.update(row['id'] for row in batch)
        try:
            verdicts=evaluate(project,batch)
        except (BudgetExceeded,RuntimeError,ValueError) as error:
            early_failures.extend(failed_batch(error,batch))
            return
        early_failures.extend(getattr(verdicts,'failure_reasons',[]))
        early_checked.extend({**row,'evaluation':verdicts[row['id']]} for row in batch if row['id'] in verdicts)
        publish_checked([])

    def native_media(task):
        with spend_scope(lane=task['lane']):
            rows=discover_native_media(task['phrases'],20,90,task['platform'],task['platform']=='Instagram')
        return rows

    def finish_native(future, platform, lane, query):
        detail={'query':query[0],'phrases':query} if isinstance(query,list) else {'query':query}
        try:
            rows=future.result()
        except Exception as exc:
            collection_counts.append({'platform':platform,'lane':lane,'returned':0,'status':'unavailable',
                'http_status':getattr(getattr(exc,'response',None),'status_code',None),'error_type':type(exc).__name__,**detail})
            from native_conversations import ConversationUnavailable
            native_issues.append(str(exc) if isinstance(exc,ConversationUnavailable)
                                 else f"{lane.capitalize()} collection on {platform} did not complete.")
            return
        if lane=='conversations':
            from conversation_fill import query_strategy
            detail['strategy']=query_strategy(detail['query'],brief)
        collection_counts.append({'platform':platform,'lane':lane,'status':'completed',**detail,**collection_stats(rows)})
        rows=[{**row,'retrieved_for':lane} for row in rows]
        sources.extend(rows)
        if lane=='conversations':
            conversation_candidates.extend(rows)
        evaluate_early(rows)

    with ThreadPoolExecutor(max_workers=4) as pool:
        native={}
        # Native video search has a distinct authorization gate. Without it,
        # keep using already-collected public sources; never start paid runs.
        media_tasks=[]
        if can_plan_native and not apify_blocker and {'discover','competitors'}.intersection(deficits) and os.environ.get('OUTLOUD_MEDIA_SEARCH_ALLOWED')=='1':
            from research_providers import discover_native_media,native_search_terms
            try:
                try:
                    native_terms=native_search_terms(project)
                except BudgetExceeded:
                    raise
                except Exception:
                    from native_collection import fallback_media_terms
                    native_terms=fallback_media_terms(project,brief)
                media_tasks=media_plan({**native_terms,'brief':brief},project)
                media_tasks=[task for task in media_tasks if task['lane'] in deficits]
            except Exception:
                native={};native_issues.append('Native search planning is temporarily unavailable.')
        elif {'discover','competitors'}.intersection(deficits):
            native={}
            if acquisition=='native':native_issues.append('Native Instagram/TikTok acquisition is disabled; web search was not substituted.')
        discussions=[]
        if can_plan_native and 'conversations' in deficits and os.environ.get('OUTLOUD_CONVERSATION_START_ALLOWED')=='1':
            from conversation_fill import plan_searches
            from native_conversations import discover as native_discussions,ConversationUnavailable,initial_query_limit,candidate_limit
            if (provider['media'] and os.environ.get('APIFY_TOKEN')) or os.getenv('X_BEARER_TOKEN') or os.getenv('OUTLOUD_X_BEARER_TOKEN'):
                from native_conversations import canary
                if apify_blocker:
                    x_canary=canary(apify_available=False)
                else:
                    x_canary=x_health if x_health is not None else canary()
                if x_canary.get('reason')=='NativeCapacityUnavailable' or any(
                    result.get('reason')=='NativeCapacityUnavailable' for result in x_canary.get('earlier_probes',[])):
                    apify_blocker='apify_monthly_capacity'
                if x_canary['status']=='healthy':
                    x_adapter=x_canary['adapter']
                else:
                    native_issues.append('X unavailable. Conversations acquisition used Reddit only.')
            for platform in ('X','Reddit'):
                if apify_blocker and (platform=='Reddit' or x_adapter!='official'):
                    continue
                if platform=='X' and x_canary and x_canary['status']!='healthy':
                    continue
                try:
                    # Separate searches avoid one broad latest-results list
                    # exhausting the candidate pool. Each is budget-gated.
                    queries, focused, diagnostics = plan_searches(project,brief,platform,observed=stored,x_adapter=x_adapter)
                    conversation_plans[platform]=queries
                    collection_counts.extend({**item,'phase':'initial_planning'} for item in diagnostics)
                    if platform == 'Reddit' and os.environ.get('OUTLOUD_GLOBAL_REDDIT_SEARCH') != '1':
                        queries = focused
                    elif platform == 'Reddit' and focused:
                        queries = [focused[0], *queries[:1], *focused[1:], *queries[1:]]
                    if platform == 'X' and focused:
                        queries = list(dict.fromkeys([*queries[:1], *focused]))
                    from collect_public import rank_queries
                    from provider_budget import project_market
                    queries=rank_queries(project_market(project),'conversations',platform,queries)
                    if not queries:
                        native_issues.append(platform+' conversation planning produced no usable search.')
                    discussions.append((platform,queries[:initial_query_limit()]))
                except Exception as exc:
                    collection_counts.append({'platform':platform,'lane':'conversations','phase':'initial_planning',
                        'returned':0,'status':'planning_unavailable','error_type':type(exc).__name__})
                    native_issues.append(str(exc) if isinstance(exc,ConversationUnavailable)
                                         else platform+' conversation planning is temporarily unavailable.')
        elif acquisition=='native' and 'conversations' in deficits: native_issues.append('Native Reddit/X acquisition is disabled; web search was not substituted.')
        def queue_discussion(platform,query):
            with spend_scope(lane='conversations'):
                if platform=='X' and x_adapter:
                    from functools import partial
                    fetch=partial(native_discussions,x_adapter=x_adapter)
                    limit=candidate_limit(platform,x_adapter=x_adapter)
                else:
                    fetch,limit=native_discussions,candidate_limit(platform)
                native[submit(pool,fetch,query,limit,90,platform)]=(platform,'conversations',query)
        if paused:=pause_for_daily_limit():
            return paused
        for platform,queries in discussions:
            for query in queries:queue_discussion(platform,query)
        started_platforms=set()
        for task in media_tasks:
            if task['lane']!='competitors':continue
            if audit_live and task['platform'] in started_platforms:continue
            started_platforms.add(task['platform'])
            native[submit(pool,native_media,task)]=(task['platform'],task['lane'],task['phrases'])
        futures={submit(pool,retrieve,platform,query):(platform,query) for platform,query in plan} if acquisition=='indexed' else {}
        for future in as_completed(futures):
            platform,query=futures[future]
            lane='conversations' if platform in ('Reddit','X') else 'discover'
            details={'platform':platform,'lane':lane,'query':query,'phase':'indexed'}
            try:
                fetched=future.result()
                rows=CollectionRows((item for item in fetched if item['platform']==platform),
                                    raw=getattr(fetched,'raw',None),normalized=len(fetched))
                collection_counts.append({**details,**collection_stats(rows),'status':'completed'})
                sources.extend(rows)
            except Exception as error:
                failures.append(platform)
                collection_counts.append({**details,'returned':0,'status':'unavailable','error_type':type(error).__name__})
        for future in as_completed(native):
            finish_native(future,*native[future])
    feeds = []
    def retrieve_feeds(limit):
        from community_feeds import collect_communities
        observations=collect_communities(project,brief['subreddits'],limit=limit,exclude={name for name,_,_ in feeds})
        feeds.extend(observations)
        tagged_rows=[]
        for name, rows, status in observations:
            tagged=[{**row,'retrieved_for':'conversations'} for row in rows]
            tagged_rows.extend(tagged)
            conversation_candidates.extend(tagged)
            collection_counts.append(dict(platform='Reddit', lane='conversations', query='community-feed:'+name,
                                          status=status,strategy='community_feed',**collection_stats(rows)))
        return tagged_rows
    if acquisition == 'native' and 'conversations' in deficits and brief.get('subreddits'):
        sources.extend(retrieve_feeds(3))
    official_sources=[]
    competitor_report={}
    if acquisition=='native' and not apify_blocker and not resume_at() and 'competitors' in deficits and callable(getattr(project,'model_dump',None)):
        from competitor_accounts import collect_for_project
        with spend_scope(lane='competitors'):
            located=locations.get('products') or locations.get('publishers')
            official_sources,competitor_report=collect_for_project(project, located=located) if located else collect_for_project(project)
        collection_counts.extend(competitor_report.pop('collections',[]))
        official_sources=merge_candidates(official_sources)
        sources.extend(official_sources)
    if audit_live:
        from provider_budget import refresh_audit_apify_receipts
        refresh_audit_apify_receipts()
    def collect_inspiration():
        if resume_at():return
        with ThreadPoolExecutor(max_workers=2) as pool:
            inspiration={submit(pool,native_media,task):task for task in media_tasks if task['lane']=='discover'}
            for future in as_completed(inspiration):
                task=inspiration[future]
                finish_native(future,task['platform'],task['lane'],task['phrases'])
    if not audit_live:
        collect_inspiration()
    evaluation_error=None
    from research_providers import configuration,evaluate,enrich_media,remembered_candidates,remember_public_sources
    config=configuration()
    # Keep the evaluation request bounded and stop one platform crowding out the others.
    # Historical matches belong to this exact owner/brief and go through fresh evaluation.
    # Interleave them with new candidates so neither pool crowds out the other.
    historic=stored+revalidate_candidates(project,prior_candidates)
    if acquisition=='native':historic=[source for source in historic if is_native_source(source)]
    combined=[]
    for index in range(max(len(historic),len(sources))):
        if index<len(historic):combined.append(historic[index])
        if index<len(sources):combined.append(sources[index])
    fresh=merge_candidates(sources)
    sources=merge_candidates(combined)
    remember_public_sources(sources)
    if fresh and callable(getattr(project,'model_dump',None)):
        from collect_public import subscribe
        from research_retrieval import remember_market_sources
        remember_market_sources(subscribe(project),fresh)
    from research_retrieval import shortlist
    official_ids={source['id'] for source in official_sources}
    evaluation_failures = list(early_failures)
    if config['enabled'] and config['evaluation']:
        ranked,retrieval_report = shortlist(project,sources)
        if acquisition == 'native':
            media = [row for row in sources if row['platform'] in ('Instagram','TikTok')]
            # Give each scarce lane a place in the first evaluation batch.
            # A provider outage later in the run should not always hit leads last.
            priority = []
            for group in (official_sources, conversation_candidates):
                priority.extend(group[:10])
            ranked = merge_candidates([*priority, *ranked, *official_sources, *media])
        sources = ranked
    else:
        sources,retrieval_report = balanced_candidates(project,sources), {'mode':'lexical'}
    shortlisted_by_lane={lane:{source['id'] for source in sources if evaluation_lane(source)==lane} for lane in LANE_LIMITS}
    media_issues=[]
    if not (config['enabled'] and config['evaluation']):
        sources,media_issues=enrich_media(sources)
    if config['enabled'] and config['evaluation']:
        for source in sources:
            source.pop('evaluation', None)
        for index in range(0, len(sources), 40):
            batch = sources[index:index+40]
            def emit_partial(verdicts):
                partial = [{**s,'evaluation':verdicts[s['id']]} for s in batch if s['id'] in verdicts]
                publish_checked([s for s in sources[:index] if s.get('evaluation')] + partial)
            try:
                evaluations = evaluate(project,batch,on_progress=emit_partial) if on_progress else evaluate(project,batch)
            except Exception as error:
                evaluation_failures.extend(failed_batch(error,batch))
                continue
            evaluation_failures.extend(getattr(evaluations,'failure_reasons',[]))
            if getattr(evaluations,'unavailable_ids',[]):
                evaluation_error='Some sources could not be evaluated; only independently checked results are shown.'
            for source in batch:
                if source['id'] in evaluations:
                    source['evaluation'] = evaluations[source['id']]
    if config['enabled'] and config['evaluation']:
        from research_providers import media_candidates
        media_pool=media_candidates(sources)
        before={s['id']:(s.get('title'),s.get('summary')) for s in media_pool}
        enriched,media_issues=enrich_media(media_pool)
        changed=[s for s in enriched if before[s['id']]!=(s.get('title'),s.get('summary'))]
        changed_ids={source['id'] for source in changed}
        early_checked=[source for source in early_checked if source['id'] not in changed_ids]
        # Platform captions supersede index excerpts: re-evaluate changed text.
        # Never reuse a verdict whose quote refers to the old search snippet.
        try:
            refreshed=evaluate(project,changed) if changed else {}
            evaluation_failures.extend(getattr(refreshed,'failure_reasons',[]))
            if getattr(refreshed,'unavailable_ids',[]):
                evaluation_error='Some updated captions could not be evaluated; those posts were excluded.'
        except Exception as error:
            evaluation_failures.extend(failed_batch(error,changed))
            refreshed={}
            evaluation_error='Updated captions could not be evaluated; those posts were excluded.'
        for source in changed:
            source.pop('evaluation',None)
            if source['id'] in refreshed:source['evaluation']=refreshed[source['id']]
        by_id={s['id']:s for s in enriched}
        sources=[by_id.get(s['id'],s) for s in sources]
        remember_public_sources(sources)
    conversation_checked=[]
    if acquisition=='native' and config['enabled'] and config['evaluation']:
        shortlisted={source['id'] for source in sources}
        previously_checked={source['id'] for source in cached_evaluations(project,conversation_candidates)}
        for platform in ('X','Reddit'):
            remaining=[source for source in merge_candidates(conversation_candidates)
                       if source['platform']==platform and source['id'] not in shortlisted|previously_checked]
            shortlisted_by_lane['conversations'].update(source['id'] for source in remaining)
            for index in range(0,len(remaining),40):
                try:decisions=evaluate(project,remaining[index:index+40])
                except (BudgetExceeded,RuntimeError,ValueError) as error:
                    evaluation_failures.extend(failed_batch(error,remaining[index:index+40]))
                    continue
                evaluation_failures.extend(getattr(decisions,'failure_reasons',[]))
                conversation_checked.extend({**source,'evaluation':decisions[source['id']]}
                    for source in remaining[index:index+40] if source['id'] in decisions)
        # A checked candidate can have been collected but fallen outside the shared shortlist.
        conversation_checked.extend(cached_evaluations(project,conversation_candidates))
    # A failed or crowded fresh shortlist must not erase current-policy,
    # independently checked matches from the shared corpus. These decisions
    # were validated against this exact product and unchanged source text above.
    reddit_only=bool(os.getenv('OUTLOUD_RESEARCH_FORCE_LIVE')=='1' and x_canary and x_canary['status']!='healthy')
    selection_options={'conversation_platforms':('Reddit',)} if reddit_only else {}
    selected,quality=select_results(project,reusable+early_checked+sources+conversation_checked,
        require_evaluation=config['enabled'] and config['evaluation'],native_only=acquisition=='native',**selection_options)
    retry_lanes=deficient_lanes(quality['lane_counts'])
    if retry_seconds>0 and retry_lanes and config['enabled'] and config['evaluation'] and callable(getattr(project,'model_dump',None)):
        from evaluation_worker import retry_project
        before_retry=time.monotonic()
        recovered=retry_project(project,min(15,max(0,retry_seconds-retry_used)),preferred_lanes=retry_lanes)
        retry_used+=time.monotonic()-before_retry
        if recovered:
            rejected=quality['rejected']
            selected,quality=select_results(project,selected+recovered,True,acquisition=='native',**selection_options)
            recovered_ids={source['id'] for source in recovered}
            quality['rejected']=[entry for entry in rejected if entry['id'] not in recovered_ids]+quality['rejected']
    if acquisition=='native' and brief.get('subreddits') and config['enabled'] and config['evaluation'] and quality['lane_counts']['conversations']<RELEASE_MINIMUM['conversations']:
        extra=merge_candidates(retrieve_feeds(3))
        if extra:
            with spend_scope(lane='conversations'):
                for index in range(0,len(extra),32):
                    batch=extra[index:index+32]
                    try:
                        verdicts=evaluate(project,batch)
                    except Exception as error:
                        evaluation_failures.extend(failed_batch(error,batch))
                        continue
                    evaluation_failures.extend(getattr(verdicts,'failure_reasons',[]))
                    checked=[{**row,'evaluation':verdicts[row['id']]} for row in batch if row['id'] in verdicts]
                    conversation_checked.extend(checked)
                    previous=quality['rejected']
                    selected,quality=select_results(project,selected+checked,True,True,**selection_options)
                    quality['rejected']=previous+quality['rejected']
                    if quality['lane_counts']['conversations']>=RELEASE_MINIMUM['conversations']:
                        break
    if acquisition=='native' and not apify_blocker and not resume_at():
        if audit_live:
            refresh_audit_apify_receipts()
        from conversation_fill import fill
        if 'conversations' in deficient_lanes(quality['lane_counts']):
            with spend_scope(lane='conversations'):
                selected,quality,filled,fill_issues=fill(project,selected,quality,on_progress,brief=brief,observed=conversation_candidates,evaluation_failures=evaluation_failures,
                                                  attempted={(platform,q) for platform,queries in discussions for q in queries},
                                                  skip_x=bool(x_canary and x_canary['status']!='healthy'),x_adapter=x_adapter,
                                                  plans=conversation_plans)
            collection_counts.extend(filled)
            native_issues.extend(fill_issues)
        from competitor_fill import fill as fill_competitors
        with spend_scope(lane='competitors'):
            publisher_blocked=competitor_report.get('accounts_verified') and not competitor_report.get('posts_collected') and competitor_report.get('unavailable')
            if not publisher_blocked:
                selected,quality,publisher_collections=fill_competitors(project,selected,quality,checked_sources=sources+conversation_checked,brief=brief,evaluation_failures=evaluation_failures)
            else:
                publisher_collections=[]
        collection_counts.extend(publisher_collections)
        if audit_live and 'discover' in deficient_lanes(quality['lane_counts']):
            before=len(sources)
            collect_inspiration()
            additional=merge_candidates(sources[before:])
            if additional:
                remember_public_sources(additional)
                try:
                    with spend_scope(lane='discover'):
                        verdicts=evaluate(project,additional) if config['evaluation'] else {}
                except Exception as error:
                    evaluation_failures.extend(failed_batch(error,additional))
                    verdicts={}
                evaluation_failures.extend(getattr(verdicts,'failure_reasons',[]))
                new_checked=[{**row,'evaluation':verdicts[row['id']]} for row in additional if row['id'] in verdicts]
                previous=quality['rejected']
                selected,quality=select_results(project,selected+new_checked,require_evaluation=True,native_only=True,**selection_options)
                quality['rejected']=previous+quality['rejected']
        from native_collection import fill_for_you
        used={(task['platform'],query.casefold()) for task in media_tasks for query in task['phrases']}
        with spend_scope(lane='discover'):
            selected,quality,extra_media=fill_for_you(project,brief,selected,quality,used,on_progress=on_progress,
                                                     evaluation_failures=evaluation_failures)
        collection_counts.extend(extra_media)
    retry_lanes=deficient_lanes(quality['lane_counts'])
    if retry_seconds>0 and retry_lanes and config['enabled'] and config['evaluation'] and callable(getattr(project,'model_dump',None)):
        from evaluation_worker import retry_project
        recovered=retry_project(project,max(0,retry_seconds-retry_used),preferred_lanes=retry_lanes)
        if recovered:
            prior_rejections=quality['rejected']
            selected,quality=select_results(project,selected+recovered,require_evaluation=True,native_only=acquisition=='native',**selection_options)
            recovered_ids={row['id'] for row in recovered}
            quality['rejected']=[row for row in prior_rejections if row['id'] not in recovered_ids]+quality['rejected']
    if reddit_only:
        previous=quality['rejected']
        selected,quality=select_results(project,reusable+early_checked+sources+conversation_checked+selected,
            require_evaluation=True,native_only=True,conversation_platforms=('Reddit',))
        quality['rejected']=previous+quality['rejected']
    if reusable and config['enabled'] and config['evaluation']:
        carried={row['url']:row for row in reusable}
        # Planning may refine the product context after the initial cache read.
        # Keep a carried verdict only until a review for the refined context exists.
        replacements={row['url']:row for row in cached_evaluations(project,carried.values())
                      if row['evaluation']!=carried[row['url']]['evaluation']}
        if replacements:
            previous=quality['rejected']
            candidates=[*reusable,*early_checked,*sources,*conversation_checked,*selected]
            current=[row for row in candidates if row['url'] not in replacements]+list(replacements.values())
            selected,quality=select_results(project,current,
                require_evaluation=True,native_only=acquisition=='native',**selection_options)
            quality['rejected']=previous+quality['rejected']
    from native_conversations import query_yield
    checked_queries=cached_evaluations(project,conversation_candidates) if config['enabled'] and config['evaluation'] else []
    if callable(getattr(project,'model_dump',None)):
        from collect_public import record_query_yield
        from provider_budget import project_market
        record_query_yield(project_market(project),collection_counts,
                           [*checked_queries,*(source for source in sources if source.get('evaluation'))],selected)
    quality['retrieval']={**retrieval_report,'acquisition':acquisition,'indexed_queries':len(plan) if acquisition=='indexed' else 0,
                          'source_discovery':locations,'x_canary':x_canary,'native_collections':[{k:v for k,v in item.items() if k!='source_ids'} for item in collection_counts],
                          'conversation_query_yield':query_yield(collection_counts,checked_queries,selected)}
    quality['retrieval'].update(
        suggested_communities=suggested_communities, candidate_communities=brief.get('subreddits',[]),
        searched_communities=list(dict.fromkeys(match[1].lower() for item in collection_counts
            if item.get('phase')!='indexed' and (match:=re.match(r'^(?:subreddit:|community-feed:)([A-Za-z0-9_]+)',item.get('query') or '')))),
        corpus={'previous_snapshot_rows':len(prior_candidates),'corpus_candidates':len(stored),
                'reused_checked_results':len(reusable),'retrieved_originals':len({identifier for row in collection_counts
                    for identifier in row.get('source_ids',[])}),
                'editorial_snapshot_rows':sum((row.get('evaluation') or {}).get('provider')=='local_editorial_review'
                                              for row in prior_candidates)},
        lane_funnel=lane_funnel(collection_counts,shortlisted_by_lane,
            reusable+early_checked+sources+conversation_checked+checked_queries,selected,quality))
    if feeds:
        from community_feeds import record_acceptances
        quality['retrieval']['subreddit_yield'] = record_acceptances(project, feeds, selected)
    if competitor_report:
        competitor_report['posts_evaluated']=len({s['id'] for s in sources+early_checked if s['id'] in official_ids and s.get('evaluation')})
        competitor_report['posts_accepted']=sum(source['intent']=='competitors' and source['id'] in official_ids for source in selected)
        quality['retrieval']['competitor_accounts']=competitor_report
    if os.getenv('OUTLOUD_RESEARCH_AUDIT_EVIDENCE')=='1':
        quality['retrieval']['conversation_source_queries']={
            item['query']:item.get('source_ids',[]) for item in collection_counts
            if item.get('lane')=='conversations' and item.get('query') and item.get('source_ids')}
    quality['evaluation_failures']=evaluation_failures
    if apify_blocker:
        quality['acquisition_blocker']=apify_blocker
    elif retry_at:=resume_at():
        quality.update(acquisition_blocker=daily_blocker,evaluation_retry_at=retry_at)
        native_issues.append(daily_message)
    media_issues=list(dict.fromkeys(media_issues+native_issues))
    quality['blockers'].extend(media_issues)
    if media_issues:quality['launch_ready']=False
    if evaluation_error:
        quality['launch_ready']=False
        quality['blockers'].append(evaluation_error)
    issues = list(dict.fromkeys(f['message'] for f in evaluation_failures if f.get('message')))
    if any(f['type'] == 'IncompleteVerdicts' for f in evaluation_failures):
        issues.append('The evaluation service returned incomplete decisions.')
    if issues:
        quality['launch_ready'] = False
        quality['blockers'].extend(issues)
    quality['research_issues'] = list(dict.fromkeys(media_issues + issues + ([evaluation_error] if evaluation_error else [])))
    if issues and not (selected or reusable or early_checked or conversation_checked
                       or any(source.get('evaluation') for source in sources)):
        raise ResearchUnavailable(issues[0] + ' Your project is saved.', evaluation_failures, quality)
    if not selected:
        raise ResearchUnavailable('We couldn’t retrieve useful public posts for this research yet. Your project is saved; retry research without retyping your details.', report=quality)
    return {'discover':[i for i in selected if i['section']=='discover'], 'conversations':[i for i in selected if i['section']=='conversations'],
            'quality_report':quality,'research_issues':quality['research_issues'],'conversation_window_days':30,'limit':MAX_RESULTS,'lane_limits':dict(LANE_LIMITS),'mode':'native_search' if acquisition=='native' else 'live_search','planning_mode':planning_mode,'search_version':VERSION,'category':project.category,'profile':profile_for(project),
            'checked':datetime.now(timezone.utc).isoformat(),'coverage':{p:sum(i['platform']==p for i in selected) for p in ('TikTok','Instagram','Reddit','X')},
            'unavailable_platforms':failures,'notice':'Original public posts matched to your product. Engagement is shown only when retrieved; media availability varies by source.'}


def fetch_post_preview(url):
    """Read only public preview metadata. Never fetch/host a video or arbitrary URL."""
    from html.parser import HTMLParser
    from research_providers import trusted_media_url
    identity=post_identity(url)
    if not identity or identity[0] not in ('Instagram','TikTok'):return {}
    platform,canonical=identity
    class PreviewParser(HTMLParser):
        image = ''
        video_detail = ''
        reading_video_detail = False

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == 'img' and 'EmbeddedMediaImage' in attributes.get('class', ''):
                self.image = attributes.get('src', '')
            if tag == 'meta' and attributes.get('property') == 'og:image' and not self.image:
                self.image = attributes.get('content', '')
            if tag == 'script' and attributes.get('id') == '__UNIVERSAL_DATA_FOR_REHYDRATION__':
                self.reading_video_detail = True

        def handle_data(self, data):
            if self.reading_video_detail:
                self.video_detail += data

        def handle_endtag(self, tag):
            if tag == 'script':
                self.reading_video_detail = False

        def tiktok_preview(self, post_id):
            if not self.video_detail:
                return '', False
            try:
                scope = json.loads(self.video_detail)['__DEFAULT_SCOPE__']
                detail = scope['webapp.video-detail']
                status = detail.get('statusMsg', '')
                if detail.get('statusCode') != 0:
                    flags = set(status.split(',')) if isinstance(status, str) else set()
                    return '', bool(flags & {'cross_border_violation', 'status_reviewing'})
                item = detail['itemInfo']['itemStruct']
                if str(item.get('id')) != post_id:
                    return '', False
                video = item['video']
                return trusted_media_url(video.get('cover') or '') or trusted_media_url(video.get('originCover') or ''), False
            except (KeyError, AttributeError, TypeError, ValueError):
                return '', False
    def bounded_text(client,target):
        with client.stream('GET',target) as response:
            if response.status_code!=200:return ''
            chunks=[];size=0
            for chunk in response.iter_bytes():
                size+=len(chunk)
                if size>750000:return ''
                chunks.append(chunk)
            return b''.join(chunks).decode('utf-8',errors='replace')
    try:
        video = ''
        unavailable = False
        with httpx.Client(timeout=4,follow_redirects=False) as client:
            if platform=='Instagram':
                raw = bounded_text(client, 'https://www.instagram.com'+urlsplit(canonical).path+'embed/')
                parser = PreviewParser()
                parser.feed(raw)
                image = parser.image
                # The public player can carry the signed video in escaped JSON.
                import html
                match = re.search(r'"video_url"\s*:\s*("(?:\\.|[^"\\])*")', html.unescape(raw).replace(r'\"', '"'))
                if match:
                    video = json.loads(match.group(1))
                    if video.startswith(r'https:\/'):
                        video = json.loads('"' + video + '"')
            else:
                # TikTok oEmbed rejects the otherwise valid non-www canonical
                # link. Keep stable source IDs, use the required host here.
                embed_original='https://www.tiktok.com'+urlsplit(canonical).path
                try:
                    raw = bounded_text(client, 'https://www.tiktok.com/oembed?url=' + quote(embed_original, safe=''))
                    image = trusted_media_url(json.loads(raw).get('thumbnail_url', '')) if raw else ''
                except (httpx.HTTPError, ValueError, AttributeError, TypeError):
                    image = ''
                if not image:
                    parser = PreviewParser()
                    parser.feed(bounded_text(client, embed_original))
                    post_id = urlsplit(canonical).path.rstrip('/').rsplit('/', 1)[-1]
                    cover, unavailable = parser.tiktok_preview(post_id)
                    image = cover or parser.image
        result = {'thumbnail': trusted_media_url(image), 'video': trusted_media_url(video)}
        if unavailable:
            result['unavailable'] = True
        return result
    except (httpx.HTTPError, ValueError, TypeError):return {}


def fetch_thumbnail(url):
    return fetch_post_preview(url).get('thumbnail', '')

