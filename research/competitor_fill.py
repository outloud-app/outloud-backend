"""Expand sparse competitor feeds using names grounded in checked publisher posts."""
import os
import re

from research_quality import RELEASE_MINIMUM, select_results


def discovered_competitors(project, sources, *, known=()):
    """Original, checked posts can identify a brand before ownership is resolved."""
    from competitor_accounts import product_identity
    from research_quality import is_native_source

    excluded={product_identity(name) for name in [project.name,*known]}
    names={}
    for source in sources:
        decision=source.get('evaluation') or {}
        name=decision.get('competitor_name')
        claim=decision.get('competitor_job_quote')
        original=source.get('title','')+' '+source.get('summary','')
        if (is_native_source(source) and decision.get('provider')=='gemini'
            and decision.get('intent')=='competitor' and decision.get('relevance',0)>=.65
            and isinstance(name,str) and 2<=len(name.strip())<=70
            and isinstance(claim,str) and len(claim)>=12 and claim in original
            and (key:=product_identity(name)) and key not in excluded):
            name=name.strip()
            text=original+' '+str(source.get('author') or '')
            if not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',text,re.I):continue
            rank=(decision.get('competitor_relationship')=='same_job',decision['relevance'])
            if key not in names or rank>names[key][1]:names[key]=(name,rank)
    return [name for name,_ in sorted(names.values(),key=lambda value:value[1],reverse=True)[:3]]


def fill(project, selected, quality, *, checked_sources=(), brief=None, evaluation_failures=None):
    if (os.environ.get('OUTLOUD_MEDIA_SEARCH_ALLOWED')!='1'
            or os.environ.get('OUTLOUD_MEDIA_START_ALLOWED')!='1'
            or quality['lane_counts']['competitors']>=RELEASE_MINIMUM['competitors']):
        return selected,quality,[]
    from native_collection import phrase
    from research_providers import collection_stats, discover_native_media, evaluate, evaluation_failure
    from provider_budget import BudgetExceeded
    from native_access import NativeCapacityUnavailable

    names=[]
    for source in selected:
        if source['intent']!='competitors' or not source.get('publisher_basis'):continue
        name=phrase((source.get('evaluation') or {}).get('competitor_name',''))
        if name and name.casefold()!=project.name.casefold() and name.casefold() not in {n.casefold() for n in names}:
            names.append(name)

    counts=[]
    examined={source['id'] for source in selected}
    from competitor_accounts import definitions, product_identity, publishers
    known=[*definitions(project),*publishers(project).values()]
    suggested=[]
    seen_brands={product_identity(name) for name in [project.name,*known]}
    for name in [*discovered_competitors(project,checked_sources,known=known),*(brief or {}).get('competitor_candidates',[])]:
        if not (key:=product_identity(name)) or key in seen_brands:continue
        suggested.append(name)
        seen_brands.add(key)
    if suggested:
        from competitor_accounts import collect_for_project
        rows,report=collect_for_project(project,suggestions=suggested)
        counts.append({'platform':'native','lane':'competitors','phase':'discovered_publishers',
                       'status':'lookup_summary','returned':0,'accounts_verified':report['accounts_verified'],
                       'competitors_identified':suggested})
        counts.extend(report.get('collections', []))
        remaining=[source for source in rows if source['id'] not in examined]
        for index in range(0, len(remaining), 40):
            candidates = remaining[index:index+40]
            try:
                decisions=evaluate(project,candidates)
            except (BudgetExceeded,RuntimeError,ValueError) as error:
                if evaluation_failures is not None:
                    evaluation_failures.extend(getattr(error,'failure_reasons',None) or
                        [{**evaluation_failure(error,len(candidates)),'lane':'competitors'}])
                decisions={}
            if evaluation_failures is not None:evaluation_failures.extend(getattr(decisions,'failure_reasons',[]))
            examined.update(decisions)
            checked=[{**source,'evaluation':decisions[source['id']]} for source in candidates if source['id'] in decisions]
            prior=quality['rejected']
            selected,quality=select_results(project,selected+checked,require_evaluation=True,native_only=True)
            quality['rejected']=prior+quality['rejected']
    for platform in ('TikTok','Instagram'):
        for name in names[:2]:
            if quality['lane_counts']['competitors']>=RELEASE_MINIMUM['competitors']:
                return selected,quality,counts
            query=phrase(name+' product',instagram=platform=='Instagram')
            details={'platform':platform,'lane':'competitors','phase':'publisher_fill','query':query}
            try:
                rows=discover_native_media([query],20,90,platform,platform=='Instagram')
                counts.append({**details,**collection_stats(rows),'status':'completed'})
            except Exception as error:
                counts.append({**details,'returned':0,'status':'unavailable','error_type':type(error).__name__})
                if isinstance(error,(BudgetExceeded,NativeCapacityUnavailable)):return selected,quality,counts
                continue
            candidates=[{**source,'retrieved_for':'competitors'} for source in rows if source['id'] not in examined]
            try:
                if not candidates:continue
                decisions=evaluate(project,candidates)
                if evaluation_failures is not None:evaluation_failures.extend(getattr(decisions,'failure_reasons',[]))
                examined.update(decisions)
                checked=[{**source,'evaluation':decisions[source['id']]} for source in candidates if source['id'] in decisions]
                prior=quality['rejected']
                selected,quality=select_results(project,selected+checked,require_evaluation=True,native_only=True)
                quality['rejected']=prior+quality['rejected']
            except Exception as error:
                if evaluation_failures is not None:
                    evaluation_failures.extend(getattr(error,'failure_reasons',None) or
                        [{**evaluation_failure(error,len(candidates)),'lane':'competitors'}])
                if isinstance(error,(BudgetExceeded,NativeCapacityUnavailable)):return selected,quality,counts
    return selected,quality,counts
