"""Product-independent native collection plans. No network or category templates."""
import os
import re
from urllib.parse import urlsplit


def phrase(value, *, instagram=False):
    value=re.sub(r'https?://\S+|\b(?:site|after|before):\S+', '', str(value), flags=re.I)
    value=' '.join(re.findall(r'[\w-]+',value)[:8])[:120]
    if instagram and len(value.split())==1:value+=' ideas'
    return value if len(value)>=4 else ''


def activity_phrases(project, model=None):
    """Short search seeds from the user's topics and checked product plan."""
    model=model or {}
    values=[*getattr(project,'keywords',[]),*model.get('adjacent_topics',[])]
    from product_profile import terms
    for field in ('product_job','problem','description'):
        text=str(getattr(project,field,''))
        concrete=terms(text)-{'app','tool','software','platform','people','helps','with','using'}
        words=[word for word in re.findall(r"[\w'-]+",text.lower()) if word in concrete]
        values.extend(' '.join(words[index:index+2]) for index in range(0,min(len(words)-1,8),2))
    topics=[]
    for value in values:
        cleaned=phrase(value)
        from collect_public import problem_query
        if not cleaned or not 2<=len(cleaned.split())<=4 or not problem_query(cleaned):continue
        if cleaned.casefold() in {topic.casefold() for topic in topics}:continue
        topics.append(cleaned)
    return topics[:6]


def contextual_query(project, query):
    """Anchor a general activity to recurring vocabulary from the product brief."""
    from collections import Counter
    from product_profile import terms

    keywords=getattr(project,'keywords',[])
    job={word.removesuffix('s') for word in terms(getattr(project,'description','')+' '+getattr(project,'problem',''))}
    repeated=Counter(word for keyword in keywords for word in sorted(terms(keyword))
                     if word.removesuffix('s') in job and word not in {'daily','app','tool','software','tracking','tracker','online'})
    anchor=next((word for word,count in repeated.most_common() if count>=2),None)
    if not anchor or any(word.removesuffix('s')==anchor.removesuffix('s') for word in terms(query)):
        return query
    return query+' '+anchor


def fallback_media_terms(project, model):
    seeds=activity_phrases(project,model)
    if not seeds:raise ValueError('No searchable product activity.')
    return {'tiktok':[seeds[0]+' tips',(seeds[1] if len(seeds)>1 else seeds[0])+' app demo']}


def queries(project,model,lane,platform):
    plan = _query_phrases(project,model,lane,platform)
    if platform == 'Reddit' and os.environ.get('OUTLOUD_GLOBAL_REDDIT_SEARCH') != '1':
        from conversation_fill import scoped_queries
        return scoped_queries(plan,model,platform,project=project)
    return plan


def _query_phrases(project,model,lane,platform):
    if platform not in ('TikTok','Instagram','Reddit','X'):raise ValueError('Unsupported native platform.')
    if lane=='conversations':
        compiled=model.get('native_'+platform.lower()+'_query_plan')
        if isinstance(compiled,list) and compiled:
            from native_conversations import search_input
            for query in compiled:search_input(query,platform=platform)
            # Keep planned customer intent first. Rotate user topics through
            # subsequent scheduled searches without another model-planning call.
            hints=[s.name for s in getattr(project,'followed_sources',[]) if s.kind=='topic' and s.platform==platform]
            hints += list(getattr(project,'keywords',[]))
            extras=[]
            for hint in hints:
                cleaned=phrase(hint)
                if cleaned and len(cleaned.split())>=2:extras.append(cleaned)
            return list(dict.fromkeys([*compiled,*extras]))
    from collect_public import problem_query
    base=[phrase(q,instagram=platform=='Instagram') for q in model.get(lane,[]) if problem_query(q)]
    # Alternate publisher-grounded niche searches and user-provided topics.
    # A keyword is an exploration hint, never a claimed product feature.
    extra=[]
    if lane=='for_you':
        extra=[phrase(source.name,instagram=platform=='Instagram') for source in getattr(project,'followed_sources',[]) if source.platform==platform and source.kind=='topic']
        extra += [phrase(k,instagram=platform=='Instagram') for k in getattr(project,'keywords',[])]
        extra += [phrase(k,instagram=platform=='Instagram') for k in model.get('adjacent_topics',[])]
    elif lane=='competitors':
        for competitor in (name.strip() for value in project.competitors for name in value.split(',') if name.strip()):
            if '://' in competitor:
                parsed=urlsplit(competitor)
                competitor=parsed.path.strip('/').lstrip('@') or (parsed.hostname or '').removeprefix('www.').split('.')[0]
            extra.append(phrase(competitor+' app',instagram=platform=='Instagram'))
    result=[]
    for index in range(max(len(base),len(extra))):
        for group in (base,extra):
            if index<len(group) and group[index] and group[index] not in result:result.append(group[index])
    if lane in ('competitors','conversations'):
        from research_retrieval import market_cluster
        cluster=market_cluster(project,model)
        result.extend(phrase(cluster+' '+q,instagram=platform=='Instagram') for q in model.get('adjacent_topics',[])[:3]
                      if problem_query(q))
    return list(dict.fromkeys(result))


def collect(task):
    """No web-index fallback, including scheduled/background acquisition."""
    from research_providers import discover_native_media
    from native_conversations import discover
    platform=task['platform']; query=task['query']
    if task['lane']=='competitors' and isinstance(query,dict):
        from competitor_accounts import collect as collect_account
        from datetime import datetime,timezone
        from native_conversations import normalize
        from research_providers import sources_from_media_rows
        raw,seen=collect_account(platform,query['handle'],True)
        if platform=='X':
            rows=normalize(raw,'X')
            for row in rows:row['metrics']['checked_at']=datetime.fromtimestamp(seen,timezone.utc).isoformat()
        else:
            rows=sources_from_media_rows([{**row,'_outloud_observed_at':seen} for row in raw],platform)
    elif platform in ('TikTok','Instagram'):
        rows=discover_native_media([query],20,90,platform,platform=='Instagram')
    else:rows=discover(query,20,90,platform)
    return [{**row,'retrieved_for':'discover' if task['lane']=='for_you' else task['lane']} for row in rows]

def fill_for_you(project, brief, selected, quality, used, *, on_progress=None):
    """Search additional product topics only when verified media is sparse."""
    import os
    from provider_budget import BudgetExceeded
    from native_access import NativeCapacityUnavailable
    from research_providers import evaluate, discover_native_media
    from research_quality import RELEASE_MINIMUM, select_results

    if (os.environ.get('OUTLOUD_MEDIA_SEARCH_ALLOWED')!='1'
        or os.environ.get('OUTLOUD_MEDIA_START_ALLOWED')!='1'
        or quality['lane_counts']['discover']>=RELEASE_MINIMUM['discover']):
        return selected,quality,[]
    seen={source['id'] for source in selected}
    audit=[]
    for topic in activity_phrases(project,brief):
        platform='Instagram'
        if (platform,topic.casefold()) in used:continue
        details={'platform':platform,'lane':'discover','phase':'topic_fill','query':topic}
        try:
            rows=discover_native_media([topic],20,30,platform,True)
            candidates=[source for source in rows if source['id'] not in seen]
            verdicts=evaluate(project,candidates) if candidates else {}
            seen.update(verdicts)
            checked=[{**source,'evaluation':verdicts[source['id']]} for source in candidates if source['id'] in verdicts]
            previous=quality['rejected']
            selected,quality=select_results(project,selected+checked,require_evaluation=True,native_only=True)
            quality['rejected']=previous+quality['rejected']
            audit.append({**details,'status':'completed','returned':len(rows)})
            if checked and on_progress:
                on_progress({'stage':'evaluating',
                    'discover':[source for source in selected if source['section']=='discover'],
                    'conversations':[source for source in selected if source['section']=='conversations']})
        except (BudgetExceeded,NativeCapacityUnavailable):
            break
        except Exception as error:
            audit.append({**details,'status':'unavailable','returned':0,'error_type':type(error).__name__})
        if len(audit)>=2 or quality['lane_counts']['discover']>=RELEASE_MINIMUM['discover']:
            break
    return selected,quality,audit
