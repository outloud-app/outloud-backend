"""Fill sparse conversation lanes with a different native query, under the same budget.

Never repeat a failed query, lower evidence standards, or substitute web search.
"""
import os
from datetime import datetime, timedelta, timezone


def fill(project, selected, quality, on_progress=None, *, brief=None, observed=None, evaluation_failures=None,
         attempted=(), skip_x=False, x_adapter=None, plans=None):
    if os.environ.get('OUTLOUD_CONVERSATION_START_ALLOWED')!='1':
        return selected,quality,[],[]
    from native_conversations import ConversationUnavailable,discover,discover_replies,initial_query_limit,candidate_limit
    from native_access import NativeCapacityUnavailable
    from research_providers import collection_stats, evaluate, evaluation_failure
    from research_quality import CONVERSATION_STRETCH_TARGET, select_results
    collections=[];issues=[]
    initial=initial_query_limit()
    def needs_more():
        return sum(source.get('intent') == 'conversations' for source in selected) < CONVERSATION_STRETCH_TARGET

    for platform in ('X','Reddit'):
        if not needs_more() or (platform=='X' and skip_x):continue
        try:
            if plans is not None and platform in plans:
                plan = plans[platform]
                scoped = scoped_queries(plan,brief,platform,observed=observed or [],project=project)
            else:
                plan, scoped, diagnostics = plan_searches(project, brief, platform, observed=observed or [], x_adapter=x_adapter)
                collections.extend({**item,'phase':'fill'} for item in diagnostics)
            allow_global = platform != 'Reddit' or os.environ.get('OUTLOUD_GLOBAL_REDDIT_SEARCH') == '1'
            remaining = plan[initial:] if allow_global else []
            available = [q for q in dict.fromkeys(remaining + scoped) if (platform, q) not in attempted]
            if not (plan if allow_global else scoped):
                issues.append(platform+' conversation planning produced no usable search.')
        except Exception as error:
            collections.append({'platform':platform,'lane':'conversations','phase':'fill','returned':0,'status':'unavailable','error_type':type(error).__name__})
            issues.append(platform+' conversation planning could not finish.')
            plan=[]
            available=[]
        from provider_budget import BudgetExceeded
        examined={source['id'] for source in selected}
        targets=[]
        if platform=='X' and (x_adapter or os.environ.get('OUTLOUD_X_COLLECTOR'))=='raven' and (selected or observed):
            targets.extend((url,'thread') for url in thread_seeds(project,selected,observed or []))
        targets.extend((query,'search') for query in available)
        unavailable=set()
        for target,method in targets[:5]:
            if not needs_more():break
            if method in unavailable:continue
            if method=='thread':
                details={'seed_url':target}
            else:
                details={'query':target}
            try:
                if method=='thread':
                    rows=discover_replies(target,20,20)
                else:
                    kwargs={'x_adapter':x_adapter} if platform=='X' and x_adapter else {}
                    rows=discover(target,candidate_limit(platform,**kwargs),90,platform,**kwargs)
                collections.append({'platform':platform,'lane':'conversations','phase':'fill','status':'completed',
                                    'strategy':query_strategy(target,brief),
                                    **details,**collection_stats(rows)})
            except Exception as error:
                collections.append({'platform':platform,'lane':'conversations','phase':'fill','returned':0,'status':'unavailable','error_type':type(error).__name__,**details})
                issues.append(platform+' conversation expansion could not finish; existing checked results were kept.')
                if isinstance(error,NativeCapacityUnavailable):return selected,quality,collections,issues
                if isinstance(error,BudgetExceeded):break
                if isinstance(error,ConversationUnavailable):unavailable.add(method)
                continue
            if observed is not None:observed.extend(rows)
            pending=[{**source,'retrieved_for':'conversations'} for source in rows if source['id'] not in examined]
            if not pending:continue
            try:
                verdicts=evaluate(project,pending)
                if evaluation_failures is not None:evaluation_failures.extend(getattr(verdicts,'failure_reasons',[]))
                examined.update(verdicts)
                checked=[{**s,'evaluation':verdicts[s['id']]} for s in pending if s['id'] in verdicts]
                previous_rejections=quality.get('rejected',[])
                selected,quality=select_results(project,selected+checked,require_evaluation=True,native_only=True)
                quality['rejected']=previous_rejections+quality.get('rejected',[])
                if on_progress:on_progress({'stage':'evaluating','discover':[s for s in selected if s['section']=='discover'],
                                            'conversations':[s for s in selected if s['section']=='conversations']})
            except Exception as error:
                if evaluation_failures is not None:
                    evaluation_failures.extend(getattr(error,'failure_reasons',None) or
                        [{**evaluation_failure(error,len(pending)),'lane':'conversations'}])
                issues.append(platform+' conversation evaluation could not finish; existing checked results were kept.')
                if isinstance(error,BudgetExceeded):break
    return selected,quality,collections,issues


def plan_searches(project, brief, platform, *, observed=(), x_adapter=None):
    """Recover a bounded scoped plan when semantic planning cannot run."""
    from native_access import NativeAccessUnavailable
    from native_conversations import ConversationUnavailable, queries_for
    details = {'lane':'conversations','platform':platform,'returned':0}
    diagnostics = []
    kwargs = {'x_adapter':x_adapter} if platform=='X' and x_adapter else {}
    try:
        plan = queries_for(project,platform,**kwargs)[:3]
    except (ConversationUnavailable, NativeAccessUnavailable):
        raise
    except Exception as error:
        # Scoped acquisition still has to pass its own reservation gate.
        diagnostics.append({**details,'status':'planning_unavailable','error_type':type(error).__name__})
        plan = []
    tasks = [item['query'] for item in (brief or {}).get('conversation_strategies',[])]
    plan = list(dict.fromkeys([*tasks,*plan]))
    scoped = scoped_queries(plan,brief,platform,observed=observed,project=project)
    relevant = scoped if platform=='Reddit' and os.environ.get('OUTLOUD_GLOBAL_REDDIT_SEARCH')!='1' else [*plan,*scoped]
    if not relevant:
        reason = 'NoScopedCommunityOrActivity' if platform=='Reddit' else 'NoSearchableActivity'
        diagnostics.append({**details,'status':'empty_plan','error_type':reason})
    return plan, scoped, diagnostics


def scoped_queries(plan,brief,platform,*,observed=(),project=None):
    """Use native community or exact-task search when the broad pass is sparse."""
    import re
    from native_collection import activity_phrases, contextual_query
    from product_profile import terms
    model=brief or {}
    compiled=[value for value in plan if value.startswith('((')]
    if compiled and callable(getattr(project,'model_dump',None)):
        from research_retrieval import cached_model
        cache=cached_model(project) or {}
        field='native_'+platform.lower()+'_query_plan'
        groups=cache.get(field+'_groups',[]) if plan==cache.get(field) else []
    else:
        groups=[]
    tasks=[value.removesuffix(' help') for value in plan if value not in compiled]
    if not groups:
        # Accept the compiler's OR branches even when a caller only has its
        # rendered queries. Intent clauses and platform filters are excluded.
        for query in compiled:
            activity=query.split('))',1)[0]+')'
            phrases=[re.sub(r'\s+AND\s+',' ',group) for group in re.findall(r"\(([\w '-]+)\)",activity)]
            if phrases:
                groups.append(phrases)
    tasks.extend(group[0] for group in groups)
    tasks.extend(phrase for group in groups for phrase in group[1:])
    tasks=list(dict.fromkeys(task for task in tasks if re.fullmatch(r"[\w '-]{3,80}",task)))
    if not tasks and project is not None:
        tasks=activity_phrases(project,model)
    if not tasks:return []
    if platform=='X':
        return tasks[:8]
    from collections import Counter
    tasks=[contextual_query(project,task) for task in tasks] if project is not None else tasks
    topical_terms=[terms(task) for task in tasks]
    counts=Counter()
    for row in observed:
        if row.get('platform')!='Reddit':continue
        words=terms(row.get('title','')+' '+row.get('summary',''))
        if not any(seed and seed<=words for seed in topical_terms):continue
        community=re.match(r'https://(?:www\.)?reddit\.com/r/([A-Za-z0-9_]{2,40})/',row.get('url',''))
        if community:counts[community[1].lower()]+=1
    suggested=[name for name in model.get('subreddits') or [] if isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9_]{2,40}',name)]
    communities=list(dict.fromkeys([*(name for name,_ in counts.most_common()),*(name.lower() for name in suggested)]))
    if project is not None and callable(getattr(project,'model_dump',None)):
        from community_feeds import ranked_communities
        communities=ranked_communities(project,communities)
    scoped=[(name,tasks[index%len(tasks)]) for index,name in enumerate(communities[:8])]
    return [f'subreddit:{name} self:true {task}' for name,task in scoped]+[
        f'subreddit:{name} self:true "{task}"' for name,task in scoped]


def query_strategy(query, brief):
    value=query.partition(' self:true ')[2] if ' self:true ' in query else query
    value=value.strip('"').casefold()
    return next((item['strategy'] for item in (brief or {}).get('conversation_strategies',[])
                 if item['query'].casefold()==value),'activity')

def thread_seeds(project,selected,observed):
    """Use recent native posts about the product's job as reply starting points."""
    from live_discovery import post_identity, publication
    from product_profile import research_context, terms
    from research_quality import CONVERSATION_DAYS, is_native_source, measured_metric

    candidates=[source for source in [*observed,*selected]
                if source.get('platform')=='X' and is_native_source(source)]
    if not candidates:return []
    context=research_context(project)
    job=terms(' '.join(str(context.get(key,'')) for key in ('product_job','customer_problem')))
    matched={}
    accepted={source['id'] for source in selected if source.get('intent')=='conversations'}
    for source in candidates:
        identity=post_identity(source.get('url'))
        _,age=publication(source.get('published_at'))
        replies=measured_metric(source.get('metrics') or {},'comments') or 0
        overlap=job&terms(source.get('title','')+' '+source.get('summary',''))
        if not identity or age is None or not 0<=age<=CONVERSATION_DAYS or replies<3 or len(overlap)<2:
            continue
        score=(source['id'] in accepted,len(overlap),min(replies,30),-age)
        if identity[1] not in matched or score>matched[identity[1]]:
            matched[identity[1]]=score
    return sorted(matched,key=matched.get,reverse=True)[:4]
