"""Use the existing social adapters within one experimental provider budget."""
import asyncio
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
import json
import os
import re
from urllib.parse import urlsplit

import httpx

from agentic_providers import ProviderFailure, PublicConversationSources
from competitor_accounts import actor_input, official_handle, profile
from live_discovery import post_identity
from native_conversations import ConversationUnavailable
from research_providers import (MEDIA_ACTORS, instagram_discovery_input, instagram_keyword_input,
                                media_lookup_input, sources_from_media_rows, tiktok_discovery_input)

MEDIA_CAPS = {'Instagram': .10, 'TikTok': .50}
PUBLISHER_ACTORS = {**MEDIA_ACTORS, 'Instagram': 'apify~instagram-reel-scraper'}
MEDIA_DAYS = {'for_you': 90, 'competitors': 365}
MEDIA_PLATFORMS = frozenset(MEDIA_CAPS)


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
        return parsed._replace(fragment='', query='').geturl()
    except ValueError:
        return None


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
        return value

    @staticmethod
    def media_actor(platform, action):
        if action == 'publisher':
            return PUBLISHER_ACTORS[platform]
        if action == 'keyword' and platform == 'Instagram':
            return 'apify~instagram-hashtag-scraper'
        return MEDIA_ACTORS[platform]

    async def search_index(self, query, limit, *, products=False):
        arguments = {'query': query, 'numResults': limit, 'enableHighlights': True}
        if not products:
            cutoff = datetime.now(timezone.utc)-timedelta(days=MEDIA_DAYS['for_you'])
            arguments.update(includeDomains=['instagram.com','tiktok.com'], startPublishedDate=cutoff.isoformat())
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
        structured = (metadata.get('details') or {}).get('publisher_profiles', [])
        for link in (*metadata.get('social_links', []), *structured):
            if (identity := profile(link)) and identity[0] in MEDIA_PLATFORMS:
                profiles.setdefault(identity[0], {})[identity[1]] = link
        return {'website':actual, 'title':metadata['title'], 'description':metadata['description'],
                'profiles':{platform:[{'handle':handle, 'url':link} for handle,link in handles.items()]
                            for platform,handles in profiles.items() if len(handles) == 1},
                'verification_basis':'public_publisher_site_outbound_link'}

    async def product_site(self, url):
        product = await self.publisher_site(url)
        parsed = urlsplit(product['website'])
        if parsed.path in ('','/') or len(product['profiles']) == len(MEDIA_PLATFORMS):
            return product
        try:
            homepage = await self.publisher_site(parsed._replace(path='/').geturl())
        except ProviderFailure:
            return product
        if urlsplit(homepage['website']).hostname.removeprefix('www.') == parsed.hostname.removeprefix('www.'):
            for platform, accounts in homepage['profiles'].items():
                product['profiles'].setdefault(platform,[{**account,'verification_url':homepage['website']}
                                                        for account in accounts])
        return product

    async def find_publisher(self, platform, product, name):
        availability = self.media_status(platform, 'search')
        if availability != 'available':
            raise ProviderFailure('apify', availability)
        domain = urlsplit(product['website']).hostname.removeprefix('www.')
        try:
            rows, raw, receipt = await self.native.run_dataset(
                MEDIA_ACTORS[platform], 'unified-profile', MEDIA_CAPS[platform],
                actor_input(platform,name,False),5,platform,lane='competitors')
        except ConversationUnavailable as error:
            raise ProviderFailure('apify',type(error).__name__) from None
        handles = {handle for row in rows if (handle := official_handle(row,name,domain))}
        accounts = []
        if len(handles) == 1:
            handle = handles.pop()
            url = ('https://www.instagram.com/'+handle+'/' if platform == 'Instagram'
                   else 'https://www.tiktok.com/@'+handle)
            accounts.append({'handle':handle,'url':url,'verification_basis':'profile_links_to_official_product_domain'})
        return accounts,raw,receipt

    async def collect_media(self, platform, action, target, limit, lane):
        availability = self.media_status(platform, action)
        if availability != 'available':
            raise ProviderFailure('apify', availability)
        actor = self.media_actor(platform, action)
        if action == 'lookup':
            payload = media_lookup_input(platform, target)
        elif action == 'publisher':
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
