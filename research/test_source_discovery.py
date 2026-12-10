from types import SimpleNamespace
import pytest
from source_discovery import source_locations


def test_cold_start_uses_search_only_for_publisher_and_community_locations():
    project=SimpleNamespace(keywords=['booking equipment'],audience='shared studios',
                            description='Manage equipment bookings',url='')
    def search(query, objective):
        if query.startswith('site:'):
            return 'URL: https://reddit.com/r/studios/comments/abc/booking/\nURL: https://reddit.example/r/false/comments/abc/'
        return 'URL: https://schedule.example/\nURL: https://unrelated.example/\nURL: https://credited.example/'
    def metadata(url):
        return {'url':url,'title':'Booking equipment for shared studios' if 'unrelated' not in url else 'Movie reviews',
                'social_links':['https://www.instagram.com/scheduleapp/']}
    charges=[]
    found=source_locations(project,search,metadata,want_publishers=True,want_communities=True,
                           before_search=lambda:charges.append(1))
    assert found['subreddits']==['studios']
    assert set(found['publisher_sites'])=={'https://schedule.example/','https://credited.example/'}
    assert 'credited.example' not in found['publishers']
    assert found['publishers']['schedule.example']['profiles']=={'Instagram':'scheduleapp'}
    assert found['queries']==len(charges)==3


def test_unavailable_locator_keeps_acquisition_independent():
    from live_discovery import ResearchUnavailable
    project=SimpleNamespace(keywords=['track invoices'],audience='consultants',description='',url='')
    def unavailable(*args):raise ResearchUnavailable('temporarily busy')
    found=source_locations(project,unavailable,None,want_publishers=False,want_communities=True)
    assert found['issues'] and not found['subreddits'] and found['queries']==1


def test_independent_lookup_uses_second_search_and_attributed_publisher_alias():
    from app import structured_publisher_profiles
    project=SimpleNamespace(keywords=['booking equipment'],audience='shared studios',
                            description='Manage equipment bookings',url='')
    calls=[]
    def search(query,objective):
        calls.append(query)
        return '' if len(calls)==1 else 'URL: https://schedule.example/features'
    website='https://schedule.example/features'
    owner='https://www.instagram.com/studiofounder/'
    def metadata(url):
        assert url==website
        nodes=[{'@type':'Organization','url':'https://schedule.example/','founder':
                {'@type':'Person','sameAs':owner}}]
        return {'url':url,'title':'Studio Slot','description':'Booking equipment for shared studios.',
                'details':{'publisher_profiles':structured_publisher_profiles(nodes,url)},
                'social_links':['https://www.instagram.com/unrelateddesigner/']}
    found=source_locations(project,search,metadata,want_publishers=True,want_communities=False)
    assert len(calls)==2
    assert found['competitive_evidence'][0]['capability_excerpt']=='Booking equipment for shared studios.'
    assert found['publishers']['schedule.example']['profiles']=={'Instagram':'studiofounder'}


def test_located_profile_fetches_only_posts_and_preserves_verified_handle(monkeypatch):
    import competitor_accounts as accounts
    from app import Project
    from provider_budget import BudgetExceeded
    project=Project(name='Example',platform='Web',status='unlaunched',category='other',
                    description='Schedule shared equipment for community workshops.')
    monkeypatch.setenv('OUTLOUD_MEDIA_SEARCH_ALLOWED','1')
    monkeypatch.setenv('OUTLOUD_MEDIA_START_ALLOWED','1')
    calls=[]
    def collect(platform, target, posts):
        calls.append((platform,target,posts))
        raise BudgetExceeded()
    monkeypatch.setattr(accounts,'collect',collect)
    located={'schedule.example':{'website':'https://schedule.example/','domain':'schedule.example',
                                 'profiles':{'Instagram':'scheduleapp'}}}
    rows,report=accounts.collect_for_project(project,located=located)
    assert not rows and calls==[('Instagram','scheduleapp',True)]
    assert report['accounts_verified'][0]['verified_by']=='official_product_site'
    assert accounts.publishers(project)=={('Instagram','scheduleapp'):'schedule.example'}


@pytest.mark.parametrize('posts',[False,True])
def test_slow_publisher_collections_are_read_from_the_original_run(monkeypatch,tmp_path,posts):
    import competitor_accounts as accounts
    import native_access
    import research_providers as providers

    monkeypatch.setenv('APIFY_TOKEN','fixture')
    monkeypatch.setenv('OUTLOUD_PROVIDER_CACHE',str(tmp_path/'collect.sqlite3'))
    clock=[0]
    monkeypatch.setattr(accounts,'time',SimpleNamespace(monotonic=lambda:clock[0],time=lambda:clock[0],
        sleep=lambda seconds:clock.__setitem__(0,clock[0]+seconds)))
    starts=[]
    monkeypatch.setattr(native_access,'require',lambda:None)
    monkeypatch.setattr(providers,'authorize',lambda *args:None)
    def start(*args,**kwargs):
        starts.append(kwargs['params'])
        return {'id':'run1','defaultDatasetId':'dataset1'}
    monkeypatch.setattr(native_access,'actor_start',start)
    def poll(run):
        assert run['run_id']=='run1'
        if clock[0]<45:
            raise providers.MediaPending()
        return [result]
    monkeypatch.setattr(providers,'collect_media_run',poll)
    result={'url':'https://instagram.com/p/test/' if posts else 'https://instagram.com/scheduleapp/'}

    rows,_=accounts.collect('Instagram','scheduleapp',posts)
    assert rows==[result]
    assert len(starts)==1 and starts[0]['timeout']==accounts.PROFILE_ACTOR_TIMEOUT
