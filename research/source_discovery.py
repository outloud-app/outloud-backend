"""Locate publisher profiles and communities. Search excerpts never enter the feed."""
import re
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from native_collection import activity_phrases


def source_locations(project, search, metadata, *, want_publishers, want_communities, before_search=None):
    from competitor_accounts import brand, profile
    from live_discovery import ResearchUnavailable, post_identity
    from product_profile import terms
    from research_retrieval import cached_model

    result = {'publishers': {}, 'products': {}, 'publisher_sites': [], 'subreddits': [], 'queries': 0,
              'executed_queries': [], 'issues': [], 'competitive_evidence': []}
    model = (cached_model(project) or {}) if callable(getattr(project,'model_dump',None)) else {}
    seeds = activity_phrases(project,model)
    if not seeds:
        return result
    understanding = model.get('product_understanding') or {}
    audience_or_job = project.audience or understanding.get('audience') or understanding.get('job') or project.description
    topic = seeds[0] + ' ' + ' '.join(audience_or_job.split()[:14])
    def urls(query, objective):
        if before_search:
            try:
                before_search()
            except HTTPException as error:
                if error.status_code != 429:
                    raise
                result['issues'].append('The daily public search allowance was reached.')
                return []
        result['queries'] += 1
        result['executed_queries'].append(query)
        try:
            body = search(query, objective)
        except (httpx.HTTPError, ResearchUnavailable, ValueError):
            result['issues'].append('Public source discovery was unavailable.')
            return []
        return list(dict.fromkeys(re.findall(r'^URL:\s*(https://[^\s]+)', body, re.M)))[:8]

    if want_communities:
        alternatives=[entry['claim'] for entry in understanding.get('alternatives',[])]
        community_queries=[topic]
        if model.get('conversation_strategies'):
            community_queries.extend([item['query'] for item in model['conversation_strategies']
                                      if item['strategy']!='activity'][:1])
        if alternatives:
            community_queries.append(seeds[0]+' '+alternatives[0]+' alternatives')
        found_urls=[url for focus in dict.fromkeys(community_queries)
                    for url in urls('site:reddit.com/r/ '+focus,'Find original discussions by people doing this work.')]
        for url in found_urls:
            identity = post_identity(url)
            if identity and identity[0] == 'Reddit':
                community = re.search(r'/r/([A-Za-z0-9_]{2,40})/comments/', identity[1])
                if community and community[1].lower() not in result['subreddits']:
                    result['subreddits'].append(community[1].lower())
    if want_publishers:
        seen = set()
        candidates = urls(topic+' software official product website', 'Find the homepages of products serving this customer job.')
        candidates += urls(seeds[0]+' '+(seeds[1] if len(seeds)>1 else audience_or_job[:100])+' software alternatives features',
                           'Find competing software vendor homepages and their product feature pages.')
        if model.get('product_understanding'):
            candidates += urls(seeds[0]+' software site:apps.apple.com OR site:play.google.com',
                               'Find official app store listings for apps that do this specific workflow.')
        from collections import defaultdict
        groups=[terms(seed) for seed in seeds]
        for url in dict.fromkeys(candidates):
            try:
                parsed = urlsplit(url)
                host = (parsed.hostname or '').removeprefix('www.')
                store=host in {'apps.apple.com','play.google.com'}
                identity=url if store else host
                if (not host or identity in seen or parsed.username or parsed.password or parsed.port not in (443,None)
                        or (not store and parsed.path.strip('/') not in ('','features','pricing','product'))
                        or (not store and host == (urlsplit(project.url or '').hostname or '').removeprefix('www.'))
                        or (store and url==project.url)):
                    continue
                seen.add(identity)
                url = url if store or parsed.path.strip('/') else 'https://' + host + '/'
                page = metadata(url)
                if (urlsplit(page.get('url','')).hostname or '').removeprefix('www.') != host:
                    continue
                details=page.get('details') or {}
                excerpts=[page.get('description',''),details.get('description',''),*details.get('headings',[]),page.get('title','')]
                evidence=next((excerpt for excerpt in excerpts if any(len(group & terms(excerpt))>=2 for group in groups)),None)
                if not evidence:
                    continue
                result['publisher_sites'].append(url)
                display=page.get('title') or host
                result['competitive_evidence'].append({'product':display[:120],'url':url,'capability_excerpt':evidence[:380]})
                profiles=defaultdict(set)
                structured={found for link in details.get('publisher_profiles',[]) if (found:=profile(link))}
                for link in page.get('social_links',[]):
                    if found := profile(link):
                        profiles[found[0]].add(found[1])
                for platform,handle in structured:
                    profiles[platform].add(handle)
                # A page footer can also link its designer. An inferred publisher
                # needs a brand-linked handle before official account collection.
                label = brand(host.split('.')[0])
                handles={}
                for platform,values in profiles.items():
                    verified={handle for handle in values if (platform,handle) in structured}
                    if not verified:
                        verified={handle for handle in values if len(label)>=4 and label in brand(handle)}
                    if len(verified)==1:
                        handles[platform]=next(iter(verified))
                name=display if store else host
                product={'website':url,'profiles':handles,'domain':None if store else host,
                         'competitor_evidence':evidence[:380], 'product_name':display[:120]}
                result['products'][name]=product
                if handles:
                    result['publishers'][name]=product
            except (OSError, ValueError, httpx.HTTPError):
                continue
            if len(result['products'])>=5:
                break
    return result
