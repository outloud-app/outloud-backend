"""Identity and attribution rules for the experimental Competitors worker."""
import re
from urllib.parse import urlsplit

from agentic_providers import original_key
from competitor_accounts import brand, profile, source_handle as social_handle

PUBLISHER_CAPS = {'X': .03, 'Reddit': .06, 'Instagram': .10, 'TikTok': .50}
DOMAINS = {'X': ['x.com', 'twitter.com'], 'Reddit': ['reddit.com'],
           'Instagram': ['instagram.com'], 'TikTok': ['tiktok.com']}
AFFILIATION = re.compile(
    r"\b(?:i\s+(?:built|created|develop(?:ed)?|founded|co-founded|launched|(?:am|work) (?:on|at|for))|"
    r"i(?:['’]m| am) (?:the |a )?(?:founder|co-founder|developer|builder|creator)(?: of| at)?|"
    r"i(?:['’]m| am) (?:now )?(?:building|developing|launching)|"
    r"(?:co[- ]?founder|founder|developer|creator|team member) (?:of|at)|"
    r"we\s+(?:built|created|developed|launched)|(?:my|our) (?:app|product|team))\b", re.I)
PROMOTION = re.compile(
    r"\b(?:launch(?:ed|ing)?|released?|update[sd]?|feature[sd]?|build(?:ing)?|built|"
    r"demo(?:nstrat\w+)?|introduc\w+|try|download|subscribe|pricing|offer|beta|"
    r"available|added|version|new|shipping|shipped|integrat\w+)\b", re.I)
REDDIT_USER = re.compile(r'/(?:user|u)/([A-Za-z0-9_-]{3,20})/?')
SUPPORT_REPLY = re.compile(r'\b(?:please (?:email|reach out|contact|dm)|will share with the team)\b',re.I)
REPOST_CREDIT = re.compile(r'\{repost\s+@|^\s*(?:repost|reposted from)\s+@',re.I)


def publisher_profile(url):
    if not isinstance(url,str):
        return None
    try:
        parsed=urlsplit(url)
        if parsed.scheme!='https' or parsed.username or parsed.password or parsed.port not in (None,443):
            return None
        if parsed.hostname in {'reddit.com','www.reddit.com','old.reddit.com'}:
            match=REDDIT_USER.fullmatch(parsed.path)
            return ('Reddit',match[1].casefold()) if match else None
        return profile(url)
    except ValueError:
        return None


def publisher_url(platform, handle):
    prefix = {'Reddit':'https://www.reddit.com/user/', 'X':'https://x.com/',
              'Instagram':'https://www.instagram.com/', 'TikTok':'https://www.tiktok.com/@'}[platform]
    return prefix+handle


def source_handle(source):
    return social_handle(source).removeprefix('u/') if source['platform']=='Reddit' else social_handle(source)


def video_original(source):
    if source['platform']=='Instagram':
        return urlsplit(source['url']).path.startswith(('/reel/','/reels/')) or source.get('kind','').casefold()=='video'
    return source['platform']!='TikTok' or bool(re.search(r'/video/\d+',urlsplit(source['url']).path))


def publisher_original(source):
    # A product announcement can be an original photo or carousel. Do not
    # admit unverified profile links, index snippets or third-party mentions.
    return video_original(source) or (
        source['platform']=='Instagram' and source.get('kind')=='Image'
        and source.get('evidence',{}).get('type')=='original_platform_post'
        and re.fullmatch(r'/p/[A-Za-z0-9_-]+/?',urlsplit(source['url']).path) is not None
        and bool(product_text(source).strip()))


def product_text(source):
    return '\n'.join(source.get(key) or '' for key in ('title','summary','excerpt','description'))


def mentions_product(text,name):
    parts = re.findall(r'\w+',name)
    return bool(parts) and bool(re.search(r'(?<!\w)'+r'[\s._!-]*'.join(map(re.escape,parts))+r'(?!\w)',text,re.I))


def role_claim(text,name,*,firsthand=False):
    for match in AFFILIATION.finditer(text):
        if firsthand and not re.search(r'\b(?:i|we|my|our)\b|i[’\']m',match[0],re.I):
            continue
        nearby = text[max(0,match.start()-90):match.end()+130]
        if mentions_product(nearby,name):
            return match[0].casefold()
    return None


def refers_to_product(source, product):
    text = product_text(source)
    names = [product.get('product_name'), product.get('name'), (product.get('title') or '').split(' | ')[0]]
    if any(name and mentions_product(text,name) for name in names):
        return True
    from agentic_unified_sources import store_product_id, website_url
    website = product.get('website')
    if not website:
        return False
    expected = urlsplit(website)
    for raw in re.findall(r'https://[^\s<>\])]+',text):
        if link := website_url(raw.rstrip('.,;')):
            observed = urlsplit(link)
            if observed.hostname.removeprefix('www.')==expected.hostname.removeprefix('www.'):
                listing=store_product_id(expected)
                if not listing or listing==store_product_id(observed):
                    return True
    return False


def publisher_marketing(source, product, account):
    if (source_handle(source)!=account['handle'] or not publisher_original(source)
            or source['platform']=='Reddit' and (original_key(source['url']) or ('',))[0]!='Reddit'):
        return False
    text = source.get('summary') or source.get('title') or ''
    if REPOST_CREDIT.search(text) or (text.lstrip().startswith('@') and SUPPORT_REPLY.search(text)
                                      and not PROMOTION.search(text)):
        return False
    if account.get('role','brand')=='brand' and account.get('dedicated',True):
        return True
    return refers_to_product(source,product) and bool(PROMOTION.search(product_text(source)))


def add_account(product, platform, account):
    profiles = product['profiles'].setdefault(platform,[])
    for old in profiles:
        if old['handle']==account['handle']:
            return False
    profiles.append(account)
    return True


def supplied_targets(values):
    from agentic_unified_sources import website_url
    targets=[]
    for value in values:
        if not isinstance(value,str) or not value.strip():
            continue
        target=None
        for entry in (piece.strip() for piece in value.replace('，',',').split(',')):
            if not entry:
                continue
            url=entry if '://' in entry else ('https://'+entry if re.fullmatch(r'[\w.-]+\.[A-Za-z]{2,}(?:/[^\s]*)?',entry) else '')
            site=website_url(url) if url else None
            account=publisher_profile(url)
            if target is None or not (site or account):
                target={'id':f'supplied-{len(targets)+1}', 'input':entry, 'name':None if url else entry,
                        'website':None, 'profiles':[], 'status':'pending',
                        'resolution_error':'invalid_or_unsupported_url' if url and not (site or account) else None}
                targets.append(target)
            if site:
                if target['website'] is not None:
                    target={'id':f'supplied-{len(targets)+1}', 'input':entry, 'name':None,
                            'website':None,'profiles':[],'status':'pending','resolution_error':None}
                    targets.append(target)
                target['website']=site
            elif account:
                target['profiles'].append(publisher_url(*account))
    return targets
