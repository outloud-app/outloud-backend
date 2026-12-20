"""Use the existing social adapters within one experimental provider budget."""
import asyncio
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import os
import re
from urllib.parse import parse_qs, urlsplit

import httpx

from agentic_providers import MEMO23_ACTOR, ProviderFailure, PublicConversationSources
from agentic_competitors import DOMAINS, PUBLISHER_CAPS, add_account, publisher_profile, publisher_url
from competitor_accounts import actor_input, brand, matching_profile
from live_discovery import post_identity
from native_conversations import ConversationUnavailable
from research_providers import (MEDIA_ACTORS, instagram_discovery_input, instagram_keyword_input,
                                media_lookup_input, sources_from_media_rows, tiktok_discovery_input)

MEDIA_CAPS = {'Instagram': .10, 'TikTok': .50}
PUBLISHER_ACTORS = {**MEDIA_ACTORS, 'Instagram': 'apify~instagram-reel-scraper'}
REDDIT_ACTOR = 'harshmaur~reddit-scraper'
MEDIA_DAYS = {'for_you': 90, 'competitors': 365}
MEDIA_PLATFORMS = frozenset(MEDIA_CAPS)
EDITORIAL_PATHS = {'articles','blog','blogs','guides','news','resources','reviews','alternatives','compare','comparisons'}
DIRECTORY_DESCRIPTION = re.compile(
    r'\b(?:software|app|startup|product) (?:directory|directories|discovery platform|review platform)\b|'
    r'\b(?:discover|browse|compare|find) (?:the )?best (?:software|apps|products|tools|alternatives)\b', re.I)


def media_key(url):
    identity = post_identity(url)
    if identity is None or identity[0] not in MEDIA_PLATFORMS:
        return None
    platform, canonical = identity
    path = urlsplit(canonical).path
    match = (re.fullmatch(r'/(?:p|reel|reels)/([A-Za-z0-9_-]+)/?', path) if platform == 'Instagram'
             else re.fullmatch(r'/@[A-Za-z0-9_.]+/video/([0-9]+)/?', path))
    return (platform, match[1]) if match else None


def website_url(url):
    from app import public_url

    if not isinstance(url, str) or not url.startswith('https://'):
        return None
    try:
        parsed = urlsplit(public_url(url))
        host = (parsed.hostname or '').removeprefix('www.')
        if host in {'instagram.com', 'tiktok.com', 'reddit.com', 'x.com', 'twitter.com',
                    'facebook.com', 'youtube.com', 'youtu.be', 't.co', 'linktr.ee', 'linkedin.com'}:
            return None
        listing = store_product_id(parsed)
        query = 'id='+listing if listing and host=='play.google.com' else ''
        return parsed._replace(fragment='', query=query).geturl()
    except ValueError:
        return None


def store_product_id(parsed):
    if parsed.hostname=='apps.apple.com':
        return next(iter(re.findall(r'/id(\d+)(?:/|$)',parsed.path)),None)
    if parsed.hostname=='play.google.com' and parsed.path=='/store/apps/details':
        package = parse_qs(parsed.query).get('id',[])
        if len(package)==1 and re.fullmatch(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+',package[0]):
            return package[0]
    return None


def product_name_matches(name, site):
    key = brand(name)
    title = site.get('product_name') or site.get('title') or ''
    names = [brand(part) for part in re.split(r'\s[|–—-]\s|:\s',title,maxsplit=2)]
    domain = brand(urlsplit(site['website']).hostname.removeprefix('www.').split('.')[0])
    return bool(key) and (key in names or (len(key)>=4 and key==domain and any(
        part.startswith(key) for part in names)))


class UnifiedSources(PublicConversationSources):
    def __init__(self, client, native=None, *, exa_limit=None, **exa_credentials):
        super().__init__(client, native, unfiltered=True, exa_limit=exa_limit, **exa_credentials)
        self.media_start_allowed = os.environ.get('OUTLOUD_MEDIA_START_ALLOWED') == '1'
        self.media_search_allowed = os.environ.get('OUTLOUD_MEDIA_SEARCH_ALLOWED') == '1'
        self.tiktok_approved = os.environ.get('OUTLOUD_TIKTOK_EVALUATION_APPROVED') == '1'
        self.media_errors = {}

    def media_status(self, platform, action):
        actor = self.media_actor(platform, action)
        if not self.native or not self.media_start_allowed or (action != 'lookup' and not self.media_search_allowed):
            return 'media_collection_not_enabled'
        if platform == 'TikTok' and not self.tiktok_approved:
            return 'tiktok_run_ceiling_not_authorized'
        if platform=='Instagram' and action=='publisher':
            profile_status=self.media_status(platform,'profile_posts')
            if profile_status in {'available','http_401','http_403','http_429'}:
                return profile_status
        status = self.media_errors.get(actor) or self.native.paused.get(actor)
        if status:
            return status
        if self.native.remaining_usd() < MEDIA_CAPS[platform]:
            return 'experiment_reservation_limit'
        return 'available'

    def capabilities(self):
        value = super().capabilities()
        value['media'] = {platform: {action: self.media_status(platform, action)
                                    for action in (('search', 'publisher', 'lookup', 'keyword')
                                                   if platform == 'Instagram' else ('search', 'publisher', 'lookup'))}
                          for platform in MEDIA_CAPS}
        value['competitor_publishers'] = {platform:self.competitor_status(platform) for platform in PUBLISHER_CAPS}
        return value

    @staticmethod
    def media_actor(platform, action):
        if action in ('publisher','publisher_reels'):
            return PUBLISHER_ACTORS[platform]
        if action == 'keyword' and platform == 'Instagram':
            return 'apify~instagram-hashtag-scraper'
        return MEDIA_ACTORS[platform]

    async def search_index(self, query, limit, *, products=False, domains=None, days=None):
        arguments = {'query': query, 'numResults': limit, 'enableHighlights': True}
        if not products:
            cutoff = datetime.now(timezone.utc)-timedelta(days=MEDIA_DAYS['for_you'])
            arguments.update(includeDomains=['instagram.com','tiktok.com'], startPublishedDate=cutoff.isoformat())
        if domains:
            arguments['includeDomains'] = domains
        if days:
            arguments['startPublishedDate'] = (datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
        payload = {'jsonrpc':'2.0', 'id':1, 'method':'tools/call',
                   'params':{'name':'web_search_advanced_exa','arguments':arguments}}
        response = await self.exa_request(payload)
        try:
            envelope = json.loads(self.exa_output(response))
            rows = envelope.get('results')
            if rows is None and 'results' not in envelope and isinstance(envelope.get('requestId'), str):
                rows = []
            if not isinstance(rows, list):
                raise ValueError
        except (AttributeError, TypeError, ValueError):
            raise ProviderFailure('exa', 'malformed_structured_results') from None
        return rows

    async def publisher_site(self, url):
        from app import page_metadata

        try:
            metadata = await asyncio.to_thread(page_metadata, url)
        except (OSError, ValueError, HTTPException, httpx.HTTPError):
            raise ProviderFailure('publisher_site', 'metadata_unavailable') from None
        actual = website_url(metadata.get('url'))
        if not actual or not metadata.get('title') or not metadata.get('description'):
            raise ProviderFailure('publisher_site', 'product_evidence_unavailable')
        profiles = {}
        details = metadata.get('details') or {}
        app = details.get('product') or {}
        structured = details.get('publisher_profiles', [])
        path = urlsplit(actual).path.strip('/').casefold().split('/')
        at_store = metadata.get('method') in {'app_store_metadata','google_play_metadata'}
        editorial = not at_store and (bool(EDITORIAL_PATHS.intersection(path)) or (
            not app.get('name') and DIRECTORY_DESCRIPTION.search(metadata['title']+' '+metadata['description'])))
        explicit = {publisher_profile(link) for link in structured}
        host = urlsplit(actual).hostname.removeprefix('www.')
        labels = {brand(host.split('.')[0]),brand(host),
                  brand(app.get('name') or ''),brand(metadata['title'])}
        for link in (*metadata.get('social_links', []), *structured):
            if identity := publisher_profile(link):
                profiles.setdefault(identity[0], {})[identity[1]] = link
        confirmed = {}
        for platform,handles in profiles.items():
            attributed = [(handle,link) for handle,link in handles.items() if (platform,handle) in explicit]
            if not attributed and len(handles)==1:
                attributed = [(handle,link) for handle,link in handles.items()
                              if any(len(label)>=4 and brand(handle).startswith(label) for label in labels)]
            for handle,link in attributed:
                account = {'handle':handle,'url':link}
                if (platform,handle) in explicit:
                    account.update(role='brand' if any(len(label)>=3 and brand(handle) in (label,label+'official') for label in labels) else 'affiliate',
                                   evidence_url=actual, verification_basis='first_party_structured_profile')
                confirmed.setdefault(platform,[]).append(account)
        return {'website':actual, 'title':metadata['title'], 'description':metadata['description'],
                'site_role':'discovery_source' if editorial else 'product_site',
                'product_name':app.get('name') or (metadata['title'] if at_store else ''),
                'profiles':confirmed,
                'verification_basis':'public_publisher_site_outbound_link'}

    async def product_site(self, url):
        product = await self.publisher_site(url)
        parsed = urlsplit(product['website'])
        if parsed.path in ('','/') or (product['site_role']=='product_site'
                                       and len(product['profiles']) == len(MEDIA_PLATFORMS)):
            return product
        try:
            homepage = await self.publisher_site(parsed._replace(path='/').geturl())
        except ProviderFailure:
            return product
        if urlsplit(homepage['website']).hostname.removeprefix('www.') == parsed.hostname.removeprefix('www.'):
            if product['site_role']=='discovery_source' and homepage['site_role']=='product_site':
                return {**product,'related_homepage':homepage['website']}
            for platform, accounts in homepage['profiles'].items():
                for account in accounts:
                    add_account(product,platform,{**account,'verification_url':homepage['website']})
        return product

    async def find_publisher(self, platform, product, name):
        availability = self.media_status(platform, 'search')
        if availability != 'available':
            raise ProviderFailure('apify', availability)
        if not product.get('website'):
            raise ProviderFailure('publisher_site','corroborated_product_site_required_for_profile_search')
        domain = urlsplit(product['website']).hostname.removeprefix('www.')
        expected_listing = store_product_id(urlsplit(product['website']))
        try:
            rows, raw, receipt = await self.native.run_dataset(
                MEDIA_ACTORS[platform], 'unified-profile', MEDIA_CAPS[platform],
                actor_input(platform,name,False),5,platform,lane='competitors')
        except ConversationUnavailable as error:
            raise ProviderFailure('apify',type(error).__name__) from None
        accounts = []
        for row in rows:
            if not isinstance(row,dict) or not (matched := matching_profile(row,None)):
                continue
            handle,links = matched
            if not any(urlsplit(link).hostname.removeprefix('www.')==domain and
                       (not expected_listing or expected_listing==store_product_id(urlsplit(link)))
                       for raw in links if (link:=website_url(raw))):
                continue
            if not any(account['handle']==handle for account in accounts):
                url = publisher_url(platform,handle)
                if platform=='Instagram':
                    url += '/'
                accounts.append({'handle':handle,'url':url,'role':'affiliate','evidence_url':product['website'],
                                 'verification_basis':'profile_links_to_official_product_domain'})
        return accounts,raw,receipt

    def competitor_status(self,platform):
        if platform in MEDIA_CAPS:
            return self.media_status(platform,'publisher')
        if not self.native or platform=='X' and getattr(self.native,'verified_x_adapter',None)!='memo23':
            return 'verified_native_route_unavailable'
        actor = MEMO23_ACTOR if platform=='X' else REDDIT_ACTOR
        return self.native.paused.get(actor) or ('available' if self.native.remaining_usd()>=PUBLISHER_CAPS[platform]
                                                else 'experiment_reservation_limit')

    async def competitor_posts(self,platform,target,limit,*,handle=None):
        availability = self.competitor_status(platform)
        if availability!='available':
            raise ProviderFailure('apify',availability)
        if platform in MEDIA_CAPS:
            if handle:
                return await self.collect_media(platform,'publisher',handle,limit,'competitors')
            if platform=='Instagram':
                target=' '.join(target.split()[:8])
                if len(target.split())<2:
                    target += ' app'
            return await self.collect_media(platform,'keyword' if platform=='Instagram' else 'search',
                                            target,limit,'competitors')
        query = ((f'from:{handle} {target}' if platform=='X' else f'author:{handle} {target}').strip()
                 if handle else target)
        try:
            if platform=='X':
                sources = await self.native.search_memo23(query,limit,lane='competitors',days=MEDIA_DAYS['competitors'])
                return sources,sources.raw,sources.receipts[0]
            payload = {'searchTerms':[query],'searchPosts':True,'searchComments':False,'searchSort':'relevance',
                       'searchTime':'year','maxPostsCount':limit,'crawlCommentsPerPost':False,'includeNSFW':False}
            rows,raw,receipt = await self.native.run_dataset(REDDIT_ACTOR,'competitor-reddit-search',.06,
                                                           payload,limit,'Reddit',lane='competitors')
            return self.native.search_rows(rows,raw,'Reddit',limit),raw,receipt
        except ConversationUnavailable as error:
            raise ProviderFailure('apify',type(error).__name__) from None

    async def collect_media(self, platform, action, target, limit, lane):
        availability = self.media_status(platform, action)
        if availability != 'available':
            raise ProviderFailure('apify', availability)
        if platform=='Instagram' and action=='publisher':
            try:
                result=await self.collect_media(platform,'profile_posts',target,limit,lane)
                if result[0]:
                    return result
            except ProviderFailure as error:
                if error.status not in {'pending_actor_reservation','mcp_start_uncertain','mcp_preflight',
                                         'mcp_dataset_unavailable','incomplete_actor_execution','run_failed',
                                         'malformed_dataset','actor_charge_cap_unverified'}:
                    raise
            except TimeoutError:
                # A second actor gets a distinct reservation. Never replay the timed-out start.
                pass
            action='publisher_reels'
            status=self.media_status(platform,action)
            if status!='available':
                raise ProviderFailure('apify',status)
        actor = self.media_actor(platform, action)
        if action=='profile_posts':
            from apify_mcp import instagram_profile_input
            payload=instagram_profile_input(target,limit)
        elif action == 'lookup':
            payload = media_lookup_input(platform, target)
        elif action in ('publisher','publisher_reels'):
            payload = actor_input(platform, target, True)
            payload.update({'resultsLimit':limit} if platform == 'Instagram' else {'resultsPerPage':limit})
        elif platform == 'TikTok':
            payload = tiktok_discovery_input([target], limit)
        elif action == 'keyword':
            payload = instagram_keyword_input([target], limit)
        else:
            payload = instagram_discovery_input([target], limit)
        try:
            rows, raw, receipt = await self.native.run_dataset(actor, 'unified-'+action, MEDIA_CAPS[platform],
                                                              payload, limit, platform, lane=lane)
        except ConversationUnavailable as error:
            self.media_errors[actor] = type(error).__name__
            raise ProviderFailure('apify', self.media_errors[actor]) from None
        except ProviderFailure as error:
            if error.status in {'actor_charge_cap_unverified', 'http_401', 'http_403', 'http_429',
                                'malformed_dataset', 'incomplete_actor_execution'}:
                self.media_errors[actor] = error.status
            raise
        originals = sources_from_media_rows(rows, platform, unfiltered=True)
        for original in originals:
            original['evidence'].update(collection_status=receipt['status'], media_analysis='metadata_only')
        return originals, raw, receipt
