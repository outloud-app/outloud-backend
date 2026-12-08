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

    result = {'publishers': {}, 'publisher_sites': [], 'subreddits': [], 'queries': 0, 'issues': []}
    seeds = activity_phrases(project)
    if not seeds:
        return result
    topic = seeds[0] + ' ' + ' '.join((project.audience or project.description).split()[:14])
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
        try:
            body = search(query, objective)
        except (httpx.HTTPError, ResearchUnavailable, ValueError):
            result['issues'].append('Public source discovery was unavailable.')
            return []
        return list(dict.fromkeys(re.findall(r'^URL:\s*(https://[^\s]+)', body, re.M)))[:8]

    if want_communities:
        for url in urls('site:reddit.com/r/ '+topic, 'Find original discussions by people doing this work.'):
            identity = post_identity(url)
            if identity and identity[0] == 'Reddit':
                community = re.search(r'/r/([A-Za-z0-9_]{2,40})/comments/', identity[1])
                if community and community[1].lower() not in result['subreddits']:
                    result['subreddits'].append(community[1].lower())
    if want_publishers:
        seen = set()
        job_words = terms(topic)
        candidates = urls(topic+' software official product website', 'Find the homepages of products serving this customer job.')
        if candidates:
            candidates += urls(seeds[0]+' management software features '+(project.audience or project.description)[:100],
                               'Find competing software vendor homepages and their product feature pages.')
        for url in candidates:
            try:
                parsed = urlsplit(url)
                host = (parsed.hostname or '').removeprefix('www.')
                if (not host or host in seen or parsed.username or parsed.password or parsed.port not in (443,None)
                        or parsed.path.strip('/') not in ('','features','pricing') or host == (urlsplit(project.url or '').hostname or '').removeprefix('www.')):
                    continue
                seen.add(host)
                url = 'https://' + host + '/'
                page = metadata(url)
                if (urlsplit(page.get('url','')).hostname or '').removeprefix('www.') != host:
                    continue
                evidence = ' '.join([page.get('title',''),page.get('description',''),*page.get('details',{}).get('headings',[])])
                if len(terms(evidence) & job_words) < 2:
                    continue
                result['publisher_sites'].append(url)
                profiles = {}
                for link in page.get('social_links',[]):
                    if found := profile(link):
                        profiles.setdefault(found[0],set()).add(found[1])
                # A page footer can also link its designer. An inferred publisher
                # needs a brand-linked handle before official account collection.
                label = brand(host.split('.')[0])
                handles = {p:handle for p,values in profiles.items() if len(values)==1
                           for handle in values if len(label)>=4 and label in brand(handle)}
                if handles:
                    result['publishers'][host] = {'website':url,'profiles':handles,'domain':host}
            except (OSError, ValueError, httpx.HTTPError):
                continue
            if len(result['publishers'])>=3:
                break
    return result
