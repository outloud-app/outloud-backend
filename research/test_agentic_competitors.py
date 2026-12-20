import asyncio
import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from agentic_competitors import publisher_marketing, supplied_targets
from agentic_providers import ApifyPrepaidSearch, ProviderFailure
from agentic_research import Limits
from agentic_unified import experimental_delivery_snapshot
from agentic_unified_sources import UnifiedSources
from agentic_workers import SpecializedResearchSession
from research_providers import CollectionRows
from test_agentic_unified import PRODUCT, PURPOSE


def post(platform, handle, text, suffix=1):
    urls={'X':f'https://x.com/{handle}/status/200000000000000000{suffix}/',
          'Reddit':f'https://www.reddit.com/r/saas/comments/abc{suffix}/example/',
          'Instagram':f'https://www.instagram.com/reel/abc{suffix}/',
          'TikTok':f'https://www.tiktok.com/@{handle}/video/720000000000000000{suffix}/'}
    return {'platform':platform,'url':urls[platform],'title':text,'summary':text,'author':handle,
            'published_at':datetime.now(timezone.utc).isoformat(),'kind':'Video' if platform in ('Instagram','TikTok') else 'Post',
            'metrics':{'likes':3},'evidence':{'type':'original_platform_post','provider':'apify'}}


def invoke(session,name,**kwargs):
    return session.execute(name,json.dumps(kwargs))


@pytest.mark.parametrize('entries,count',[
    ([],0),(['InventoryKit'],1),(['InventoryKit','https://inventory.example/','https://apps.apple.com/us/app/stock/id123456',
                                  'https://play.google.com/store/apps/details?id=com.example.stock',
                                  'https://x.com/different_founder','https://www.reddit.com/user/stock_builder/'],6)
])
def test_supplied_inputs_preserve_all_supported_representations(entries,count):
    targets=supplied_targets(entries)
    assert len(targets)==count
    assert all(t['status']=='pending' for t in targets)
    if count>1:
        assert targets[0]['name']=='InventoryKit'
        assert targets[1]['website']=='https://inventory.example/'
        assert targets[2]['website'].endswith('/id123456')
        assert targets[3]['website'].endswith('?id=com.example.stock')
        assert targets[4]['profiles']==['https://x.com/different_founder']
        assert targets[5]['profiles']==['https://www.reddit.com/user/stock_builder']


class EvidenceSources(UnifiedSources):
    def __init__(self):
        super().__init__(None)
        self.calls=[]
        self.results={}

    def competitor_status(self,platform):
        return 'available'

    def media_status(self,*args):
        return 'unavailable'

    async def competitor_posts(self,platform,target,limit,*,handle=None):
        self.calls.append((platform,target,handle))
        rows=self.results.get((platform,handle),[])
        return rows,len(rows),{'status':'SUCCEEDED'}

    async def search_index(self,query,limit,*,products=False,domains=None,days=None):
        if query=='"InventoryKit" official product website':
            return [{'url':'https://inventorykit.example/pricing','title':'InventoryKit pricing'}]
        if domains:
            return [{'url':post('X','unevenhandle','example')['url'],'title':'A founder launch'}]
        return [{'url':'https://independent.example/','title':'Second company'}]

    async def product_site(self,url):
        name='InventoryKit' if 'inventorykit' in url else 'Independent Tool'
        return {'website':url,'title':name,'product_name':name,'description':'Competing inventory software',
                'profiles':{},'site_role':'product_site'}


def test_supplied_name_is_prioritized_before_independent_discovery_without_seed_citation():
    async def exercise():
        sources=EvidenceSources()
        session=SpecializedResearchSession({**PRODUCT,'competitors':['InventoryKit','https://another.example/']},
                                           None,sources,Limits(duration=60),competitors_only=True)
        await session.prioritize_supplied()
        targets=[x for x in session.competitor_targets.values() if 'input' in x]
        assert len(targets)==2
        assert targets[0]['status']=='resolved' and targets[1]['status']=='resolved'
        result=await invoke(session,'search_products',query='other inventory alternatives',purpose=PURPOSE)
        assert result['unique_added']==1
        assert 'https://independent.example/' in session.product_leads
    asyncio.run(exercise())


@pytest.mark.parametrize('platform',['Reddit','X'])
def test_social_first_establishes_founder_and_reuses_original_without_admitting_personal_posts(platform):
    async def exercise():
        sources=EvidenceSources()
        session=SpecializedResearchSession(PRODUCT,None,sources,Limits(duration=60),competitors_only=True)
        original=post(platform,'unevenhandle',"I'm the founder of InventoryKit. We launched a new stock counting app.")
        followup=post(platform,'unevenhandle','We released InventoryKit with a new import feature.',2)
        personal=post(platform,'unevenhandle','I launched a community marathon this weekend.',3)
        customer=post(platform,'randomreviewer','InventoryKit is interesting but I need more features.',4)
        independent_url='https://coverage.example/launch/'
        session.product_leads[independent_url]={'url':independent_url,'title':'InventoryKit launch',
            'excerpt':'Founder of InventoryKit @unevenhandle confirmed the product launch.'}
        falsified_url='https://coverage.example/comment/'
        session.product_leads[falsified_url]={'url':falsified_url,'title':'InventoryKit mention',
            'excerpt':'@unevenhandle follows the InventoryKit account.'}
        session.seed_competitor_evidence({'results':[{'original':original}]})
        sources.results[platform,'unevenhandle']=[followup,personal,customer]
        wrong=await invoke(session,'attribute_competitor_post',post_url=original['url'],corroboration_url=falsified_url,
                           product_name='InventoryKit',relation='direct',purpose=PURPOSE)
        assert wrong['error']=='independent_affiliation_evidence_required'
        result=await invoke(session,'attribute_competitor_post',post_url=original['url'],corroboration_url=independent_url,
                            product_name='InventoryKit',relation='direct',purpose=PURPOSE)
        product=session.products[result['source_ids'][0]]
        assert product['website'] is None
        assert product['profiles'][platform][0]['role']=='founder'
        assert {row['url'] for row in session.rows_for('competitors')}=={original['url'],followup['url']}
        assert not session.rows_for('conversations') and len(session.competitor_reused)==1
        assert sources.calls==[(platform,'InventoryKit','unevenhandle')]
    asyncio.run(exercise())


def test_four_publisher_platforms_route_through_existing_native_normalization(monkeypatch):
    monkeypatch.setenv('OUTLOUD_MEDIA_START_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_MEDIA_SEARCH_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_TIKTOK_EVALUATION_APPROVED','1')
    native=ApifyPrepaidSearch(None,'synthetic-competitor-token',Decimal('.75'),unfiltered=True)
    native.verified_x_adapter='memo23'
    hit=[]
    now=datetime.now(timezone.utc).isoformat()

    async def dataset(actor,purpose,cap,payload,limit,platform,*,lane):
        hit.append((platform,payload,actor,lane))
        url=post(platform,'differenthandle','Fixture launch')['url']
        if platform=='Reddit':
            row={'url':url,'title':'Fixture launch','body':'New stock counting tool','authorName':'differenthandle','createdAt':now}
        elif platform=='X':
            row={'url':url,'text':'Fixture launch','createdAt':now,'author':{'username':'differenthandle'},'likeCount':3}
        elif platform=='Instagram':
            row={'url':url,'type':'Video','caption':'Fixture launch','timestamp':now,'ownerUsername':'differenthandle'}
        else:
            row={'webVideoUrl':url,'text':'Fixture launch','createTimeISO':now,'authorMeta':{'name':'differenthandle'}}
        return [row],1,{'status':'SUCCEEDED'}

    native.run_dataset=dataset
    sources=UnifiedSources(None,native)
    async def exercise():
        for platform in ('Reddit','X','Instagram','TikTok'):
            rows,raw,_=await sources.competitor_posts(platform,'',10,handle='differenthandle')
            assert raw==1
            assert len(rows)==1 and rows[0]['platform']==platform
        assert 'author:differenthandle' in hit[0][1]['searchTerms']
        assert 'from:differenthandle' in hit[1][1]['searchQueries']
        assert hit[1][2]=='memo23~x-twitter-search-scraper'
        assert all(x[3]=='competitors' for x in hit)
        native.paused['memo23~x-twitter-search-scraper']='http_429'
        with pytest.raises(ProviderFailure,match='http_429'):
            await sources.competitor_posts('X','',10,handle='differenthandle')
        rows,_,_=await sources.competitor_posts('Reddit','',10,handle='differenthandle')
        assert len(rows)==1
    asyncio.run(exercise())


def test_mismatched_or_personal_founder_posts_never_qualify():
    product={'title':'InventoryKit','product_name':'InventoryKit'}
    role={'handle':'differenthandle','role':'developer','dedicated':False}
    assert publisher_marketing(post('X','differenthandle','We launched InventoryKit with a scanner.'),product,role)
    assert not publisher_marketing(post('X','differenthandle','I went to the beach.'),product,role)
    assert not publisher_marketing(post('X','stranger','We launched InventoryKit.'),product,role)


def test_brand_posts_reject_support_handoffs_and_explicit_consumer_reposts():
    product={'title':'InventoryKit','product_name':'InventoryKit'}
    role={'handle':'inventorykit','role':'brand'}
    assert publisher_marketing(post('X','inventorykit','@customer We just released a scanner.'),product,role)
    assert not publisher_marketing(post('X','inventorykit','@customer Please contact support.'),product,role)
    assert not publisher_marketing(post('Instagram','inventorykit','I like this app! {repost @customer}'),product,role)


def test_product_metadata_can_attribute_multiple_accounts_on_one_platform(monkeypatch):
    import app

    site='https://inventorykit.example/'
    monkeypatch.setattr(app,'page_metadata',lambda url: {
        'url':site,'title':'InventoryKit','description':'Stock counting software',
        'details':{'product':{'name':'InventoryKit'},'publisher_profiles':[
            'https://x.com/inventorykit','https://x.com/person_with_other_name']},
        'social_links':['https://x.com/unrelated_reviewer']})
    product=asyncio.run(UnifiedSources(None).publisher_site(site))
    assert [(account['handle'],account['role']) for account in product['profiles']['X']]==[
        ('inventorykit','brand'),('person_with_other_name','affiliate')]
    assert all(account['evidence_url']==site for account in product['profiles']['X'])


def test_comparison_page_with_product_metadata_stays_a_discovery_source(monkeypatch):
    import app

    home='https://inventorykit.example/'
    article=home+'blogs/competing-inventory-apps'
    monkeypatch.setattr(app,'page_metadata',lambda url: {
        'url':url,'title':'InventoryKit','description':'Stock counting software',
        'details':{'product':{'name':'InventoryKit'},'publisher_profiles':['https://x.com/inventorykit']}})
    source=asyncio.run(UnifiedSources(None).product_site(article))
    assert source['site_role']=='discovery_source'
    assert source['related_homepage']==home


def test_delivery_keeps_original_identity_and_explicit_section_membership():
    def row(publication, ident, **sections):
        return {'id':ident,'platform':publication['platform'],'url':publication['url'],
                'original':publication,'indexed':None,'retrieval_status':'verified_original','sections':sections}

    shared=post('Reddit','inventoryfounder','We launched InventoryKit.')
    exclusive=post('X','inventorykit','InventoryKit is available now.')
    exclusive.update(section='conversations',competitor=False)
    attribution=[{'competitor_id':'product-1','publisher_role':'founder'}]
    complete={'status':'complete','completion_seconds':30}
    report={'results':[row(shared,'shared')],'sections':{'conversations':complete,
        'for_you':{**complete,'publications':[]},
        'competitors':{**complete,'publications':[row(shared,'shared',competitors=attribution),
                                                 row(exclusive,'exclusive',competitors=attribution)],
                       'ranked_ids':['exclusive','shared'],'ranking':{'exclusive':{'score':9}}}},
        'verified_competitors':[{'id':'product-1','title':'InventoryKit'}]}
    result=experimental_delivery_snapshot(report)
    assert result['sections']['competitors']['publication_ids']==['exclusive','shared']
    assert set(result['publications'])=={'exclusive','shared'}
    assert set(result['publications']['shared']['sections'])=={'conversations','competitors'}
    exclusive_sections=result['publications']['exclusive']['sections']
    assert set(exclusive_sections)=={'competitors'}
    assert 'section' not in result['publications']['exclusive']['original']
    assert 'competitor' not in result['publications']['exclusive']['original']
    competitor=exclusive_sections['competitors']
    assert competitor['ranking']=={'score':9}
    assert result['competitors'][competitor['attribution'][0]['competitor_id']]['title']=='InventoryKit'


def test_carousel_is_competitor_evidence_only_with_original_and_matching_author():
    from agentic_competitors import video_original
    card=post('Instagram','inventory','New barcode scanning feature')
    card.update(kind='Image',url='https://www.instagram.com/p/Inventory_12/')
    account={'handle':'inventory','role':'brand'}
    assert publisher_marketing(card,{},account)
    assert not video_original(card)
    assert not publisher_marketing(dict(card,author='fan'),{},account)
    assert not publisher_marketing(dict(card,evidence={}),{},account)
    assert not publisher_marketing(dict(card,summary='',title=''),{},account)
    assert not publisher_marketing(dict(card,url='https://www.instagram.com/inventory/'),{},account)


@pytest.mark.parametrize('failure',[None,'mcp_start_uncertain','pending_actor_reservation','http_429'])
def test_publisher_actor_switch_respects_limits(failure):
    import apify_mcp as mcp
    calls=[]
    class Native:
        paused={}
        def remaining_usd(self):
            return .25
        async def run_dataset(self,actor,purpose,cap,payload,limit,platform,*,lane):
            mcp.validate(actor,payload,limit,cap,50)
            calls.append(actor)
            if actor==mcp.IG and failure:
                raise ProviderFailure('apify',failure)
            return [],0,{'status':'SUCCEEDED'}
    sources=UnifiedSources(None,Native())
    sources.media_start_allowed=sources.media_search_allowed=True
    operation=sources.collect_media('Instagram','publisher','inventory.app',20,'competitors')
    if failure=='http_429':
        with pytest.raises(ProviderFailure):
            asyncio.run(operation)
        assert calls==[mcp.IG]
    else:
        asyncio.run(operation)
        assert calls==[mcp.IG,mcp.REELS]


def test_mcp_profile_payload_is_narrow():
    import apify_mcp as mcp
    good=mcp.instagram_profile_input('inventory.app',20)
    mcp.validate(mcp.IG,good,20,.1,50)
    for extra in [{'resultsLimit':21},{'proxy':True},{'directUrls':['https://www.instagram.com/explore/']},
                  {'directUrls':['https://example.org/inventory/']},{'directUrls':good['directUrls']*2}]:
        with pytest.raises(ValueError):
            mcp.validate(mcp.IG,{**good,**extra},20,.1,50)
