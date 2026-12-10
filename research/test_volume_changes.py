from datetime import datetime,timedelta,timezone
import sqlite3

import pytest

from app import preserve_research_diagnostics
import competitor_accounts as accounts
import research_providers as providers
from research_quality import select_results
import workspace_refresh
from test_workspace_refresh import post,product,reviewed,workspace


def test_keeps_real_rejections_and_funnel_after_final_selection():
    old={'id':'a','reason':'Unrelated'}
    final={'id':'b','reason':'Removed on delivery'}
    report={'rejected':[old,final],'lane_counts':{'discover':1}}
    funnel={'pending_evaluation':95,'coverage':{'X':{'collected':77}}}
    preserve_research_diagnostics(report,{'quality_report':{'rejected':[old],'retrieval':{'native_collections':[]}},'refresh':funnel})
    assert report['rejected']==[old,final]
    assert report['refresh']==funnel and report['retrieval']=={'native_collections':[]}


def test_recovered_quotes_are_exact_original_substrings():
    source='A post I “really\u200b need”\n  to track meals. Nothing else.'
    assert providers.original_quote('I "really need" to track meals.',source)=='I “really\u200b need”\n  to track meals.'
    assert providers.original_quote('Tracking meals 🎉 starts here.','Tracking meals🎉 starts here.')=='Tracking meals🎉 starts here.'
    approximate='I really need to track my meals every day.'
    requested='I really need to trak my meals every day.'
    assert providers.original_quote(requested,approximate)==approximate
    assert providers.original_quote('I was actually discussing quarterly taxes.',source) is None


def test_bad_quote_retries_only_its_item_once(monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY','test-placeholder')
    calls=[]
    verbatim='I need help logging my meals without typing everything.'
    good={'id':'a','title':'Nutrition','summary':verbatim,'platform':'Reddit'}
    bad={**good,'id':'b'}
    def generate(key,prompt,schema,*args):
        ids=schema['properties']['items']['items']['properties']['id']['enum']
        calls.append(ids)
        quote=verbatim if len(calls)==2 else 'This quotation does not appear in the original post.'
        base={'intent':'audience_problem','relevance':.9,'need_status':'unresolved'}
        return {'items':[{'id':item,**base,'evidence_quote':verbatim if item=='a' else quote,
                          'request_quote':verbatim} for item in ids]},'test-model'
    monkeypatch.setattr(providers,'gemini_generate',generate)
    checked=providers.evaluate_batch(product(),[good,bad])
    assert calls==[['a','b'],['b']]
    assert checked.recovered_quotes==1 and checked.unrecoverable_quotes==0
    assert checked['b']['evidence_quote']==verbatim


def test_profile_identity_requires_matching_name_and_product_link():
    assert accounts.profile('https://www.tiktok.com/@mealwiz')==('TikTok','mealwiz')
    assert accounts.profile('https://x.com/mealwiz/status/10') is None
    assert accounts.official_handle({'username':'daily_meals','fullName':'MealWiz','externalUrl':'https://mealwiz.com/app'},'MealWiz')=='daily_meals'
    assert accounts.official_handle({'username':'mealwiz','externalUrl':'https://irrelevant.example/app'},'MealWiz') is None
    assert accounts.actor_input('TikTok','mealwiz',True)['profiles']==['mealwiz']
    assert accounts.actor_input('Instagram','mealwiz',True)['resultsLimit']==20
    assert accounts.actor_input('X','mealwiz',True)['scrapeType']=='userPosts'


def test_official_competitor_still_needs_literal_capability_and_engagement():
    project=product().model_copy(update={'competitors':['MealWiz, https://x.com/mealwiz']})
    with accounts.connect() as db:
        accounts.account_rows(project)
        from live_discovery import cache_key
        db.execute('INSERT INTO competitor_accounts VALUES(?,?,?,?,?,?)',(cache_key(project),'MealWiz','X','mealwiz','supplied_profile',1))
    today=datetime.now(timezone.utc).isoformat()
    quote='Scan meals from a photo and get calorie estimates.'
    source={**post('123'),'platform':'X','url':'https://x.com/mealwiz/status/123','author':'mealwiz',
            'title':quote,'summary':quote,'evidence':{'type':'original_platform_post'},
            'metrics':{'provider':'apify','checked_at':today,'views':2300,'likes':20},
            'evaluation':{'provider':'gemini','checked_at':today,'policy_version':17,'intent':'competitor','relevance':.9,
                          'evidence_quote':quote,'competitor_job_quote':quote,'competitor_name':'MealWiz'}}
    selected,report=select_results(project,[source],require_evaluation=True,native_only=True)
    assert selected[0]['publisher_basis']=='official_account' and report['lane_counts']['competitors']==1
    for change in ({'metrics':{}},{'published_at':None},{'url':'https://x.com/fan/status/123'},{'evaluation':{**source['evaluation'],'competitor_job_quote':'Made up'}}):
        selected,_=select_results(project,[{**source,**change}],require_evaluation=True,native_only=True)
        assert not selected


def test_history_is_owner_scoped_requires_exact_brief_and_expires(monkeypatch):
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE projects(id TEXT,owner TEXT)')
    db.execute("INSERT INTO projects VALUES('project','owner')")
    brief=product()
    newer=post()
    older=post('old',days=31)
    workspace_refresh.archive(db,'project',workspace([newer,older]))
    monkeypatch.setattr(workspace_refresh,'cached_evaluations',lambda p, sources:[reviewed(source) for source in sources] if p==brief else [])
    assert workspace_refresh.archived(db,'project','another',brief)==[]
    assert workspace_refresh.archived(db,'project','owner',brief.model_copy(update={'name':'Different'}))==[]
    archived=workspace_refresh.archived(db,'project','owner',brief)
    result=workspace_refresh.refresh(brief,workspace(),[],history=archived)
    assert [source['id'] for source in result['conversations']]==['abc']


def test_conversation_capacity_keeps_five_per_network_and_uses_thirty_day_total():
    records=[]
    now=datetime.now(timezone.utc)
    for platform,count in [('X',66),('Reddit',15)]:
        for index in range(count):
            source=post(f'{platform.lower()}{index}',days=8 if platform=='X' else 20)
            quote=f"Can anyone recommend a food tracker that helps with problem number {index} on {platform}?"
            source.update(platform=platform,title=quote,summary=quote,author=f'author{index}',published_at=(
                now-timedelta(days=8 if platform=='X' else 20,minutes=index)).isoformat())
            records.append(reviewed(source))
    selected,quality=select_results(product(),records,require_evaluation=True)
    assert len(selected)==60 and quality['conversation_platform_counts']=={'Reddit':5,'X':55}
    assert quality['recent_conversation_count']==0
    assert not any(reason.startswith(('Conversations:','Reddit:','X:')) for reason in quality['blockers'])


def test_checked_workflow_discussion_is_labelled_without_implying_buying_intent():
    now=datetime.now(timezone.utc).isoformat()
    quote='We spend hours manually logging meals after dinner when everyone is tired.'
    source={**post('workflow'),'title':quote,'summary':quote,
            'evidence':{'type':'original_platform_post'},
            'evaluation':{'provider':'gemini','checked_at':now,'intent':'creative_reference',
                          'relevance':.82,'evidence_quote':quote,'need_type':'niche_discussion'}}
    selected,_=select_results(product(),[source],require_evaluation=True,native_only=True)
    assert not selected


def test_describing_my_app_does_not_make_an_audience_request_an_ad():
    from research_quality import route_source
    assert route_source({'platform':'Reddit','title':'My app keeps losing meal entries.',
                         'summary':'Does anyone recommend a meal logging app with backup?'})=='conversations'


def test_publisher_site_confirms_unique_official_profile_links(monkeypatch):
    import app
    site = 'https://example.org/product'
    links = ['https://www.instagram.com/product_app', 'https://twitter.com/product',
             'https://www.tiktok.com/@product', 'https://www.tiktok.com/@another_account']
    monkeypatch.setattr(app, 'page_metadata', lambda url: {'url': site, 'social_links': links})
    assert accounts.publisher_links(site) == {'Instagram': 'product_app', 'X': 'product'}
    monkeypatch.setattr(app, 'page_metadata', lambda url: {'url': 'https://anonymous.example.org/', 'social_links': links})
    assert accounts.publisher_links(site) == {}


def test_new_brief_uses_keywords_when_media_planning_fails():
    from native_collection import fallback_media_terms

    brief = product().model_copy(update={'name': 'Independent billing app', 'keywords': ['invoice reminder', 'cash flow']})
    assert fallback_media_terms(brief, {})['tiktok'] == ['invoice reminder tips', 'cash flow app demo']


def test_fallback_queries_keep_distinct_customer_activities():
    from native_collection import activity_phrases

    brief=product().model_copy(update={
        'name':'Workshop equipment bookings',
        'problem':'Studio managers spend too long tracking equipment bookings and workshop reservations.',
        'description':'Shared workshop equipment bookings with a calendar for room reservations.',
        'keywords':[],
    })
    phrases=activity_phrases(brief)
    assert phrases[0]=='workshop equipment bookings'
    assert 'spend too' not in phrases[:2]
    assert 'equipment bookings' not in phrases[1:]


def test_unpublished_native_candidate_can_supply_competitor_lookup_name():
    from competitor_fill import discovered_competitors

    source = {'title': 'Billing example demo', 'summary': 'Track unpaid invoices and automate payment reminders.',
              'evidence': {'type': 'original_platform_post'},
              'evaluation': {'provider': 'gemini', 'relevance': .9, 'intent': 'competitor',
                             'competitor_name': 'Billing example',
                             'competitor_job_quote': 'automate payment reminders.'}}
    assert discovered_competitors(product(), [source]) == ['Billing example']
    assert discovered_competitors(product(), [{**source, 'evidence': {}}]) == []
    assert discovered_competitors(product(), [{**source, 'summary': 'Unrelated post.'}]) == []
    assert discovered_competitors(product(), [{**source, 'title':'Software demo'}]) == []


def test_competitor_expansion_skips_verified_domain_aliases_and_prefers_same_job():
    from competitor_fill import discovered_competitors

    claim='Automate unpaid invoice reminders.'
    def candidate(name,relationship,relevance):
        return {'title':f'{name} product demo','summary':claim,'evidence':{'type':'original_platform_post'},
                'evaluation':{'provider':'gemini','intent':'competitor','competitor_name':name,
                              'competitor_job_quote':claim,'competitor_relationship':relationship,'relevance':relevance}}

    sources=[candidate('BillMail','same_job',.99),candidate('Receipt Box','partial_overlap',.93),
             candidate('DueNotify','same_job',.87),candidate('duenotify.com','same_job',.90)]
    assert discovered_competitors(product(),sources,known=['billmail.com'])==['duenotify.com','Receipt Box']


def test_contextual_queries_add_a_recurring_product_term_to_generic_keywords():
    from native_collection import contextual_query

    brief = product().model_copy(update={
        'description': 'Create invoices and follow up with each client about invoices and late payment.',
        'problem': 'Late payments and forgotten reminders for unpaid invoices.',
        'keywords': ['late payment', 'invoice reminder', 'unpaid invoice', 'client invoice'],
    })
    assert contextual_query(brief, 'late payment') == 'late payment invoice'
    assert contextual_query(brief, 'unpaid invoices') == 'unpaid invoices'


def test_unverified_competitor_expires_after_seven_days(monkeypatch):
    from live_discovery import cache_key
    p = product()
    accounts.account_rows(p)
    with accounts.connect() as db:
        for platform, checked in [('X', 0), ('Instagram', 2*86400)]:
            db.execute('INSERT INTO competitor_accounts VALUES(?,?,?,?,?,?)',
                       (cache_key(p), 'Example', platform, None, 'unverified', checked))
    monkeypatch.setattr(accounts.time, 'time', lambda: 8*86400)
    assert [row[1] for row in accounts.account_rows(p)] == ['Instagram']


def test_builder_soliciting_other_peoples_needs_is_not_a_lead():
    from research_quality import route_source
    source = {'title': 'Developer here: what scheduling tools do you wish existed?',
              'summary': 'What tool have you wanted but could not find?', 'platform': 'Reddit'}
    assert route_source(source, verified_need=True) == 'reject'


def test_apify_capacity_report_keeps_unmeasured_briefs_out_of_floor_counts():
    from pathlib import Path
    from runpy import run_path

    script=run_path(str(Path(__file__).parents[1]/'scripts/research/verify-volume.py'))
    blocked=script['stopped_record']('Calorie tracker')
    assert script['apify_capacity_blocked'](blocked['report'])
    output=script['render']([blocked],day='2026-12-09',live=True,budget=15_000_000,
                            prior_bound=0,finished=True)
    assert '| Competitors | — | — | — | — |' in output
    assert 'Blocked before lane counts · Calorie tracker.' in output
    assert 'Missed · Calorie tracker' not in output


def test_calorie_trace_reports_why_cached_x_audience_posts_are_excluded():
    from pathlib import Path
    from runpy import run_path

    script=run_path(str(Path(__file__).parents[1]/'scripts/research/verify-volume.py'))
    record={'accepted_conversations':{},
            'report':{'retrieval':{'x_canary':{'status':'failed'}}},
            'conversation_evidence':[{'id':'example','title':'Logging meals takes forever',
                'url':'https://x.com/i/status/1234','platform':'X',
                'verdict':{'intent':'audience_problem','reason':'The post reports a logging problem.'}}]}
    output='\n'.join(script['calorie_evidence'](record))
    assert 'X unavailable · 1' in output
    assert 'Excluded from Reddit-only result' in output
    assert 'The post reports a logging problem.' in output


def test_cold_live_capacity_stop_writes_unmeasured_evidence_before_project_collection(monkeypatch,tmp_path):
    import json
    import os
    import sys
    from pathlib import Path
    from runpy import run_path

    root=Path(__file__).parents[1]
    script=root/'scripts/research/verify-volume.py'
    main=run_path(str(script))['main']
    markdown=tmp_path/'results.md'
    evidence=tmp_path/'evidence.json'
    outcome={'x_canary':{'adapter':'raven','status':'failed','reason':'NativeCapacityUnavailable'},
             'spend':{'conversations':{'released':0}}}
    monkeypatch.setattr(os,'environ',os.environ.copy())
    monkeypatch.setenv('APIFY_TOKEN','fixture')
    monkeypatch.setenv('GEMINI_API_KEY','fixture')
    monkeypatch.setitem(main.__globals__,'load_private_config',lambda:None)
    monkeypatch.setitem(main.__globals__,'preflight',lambda:outcome)
    monkeypatch.setitem(main.__globals__,'measure',lambda *a,**k:pytest.fail('Project collection reached after a shared capacity denial'))
    monkeypatch.setattr(sys,'argv',[str(script),'--live','--cold-start','--confirm-spend','--budget','5',
        '--briefs',str(root/'docs/volume-v2-phase-4-briefs.json'),'--output',str(markdown),'--evidence-output',str(evidence)])
    main()
    data=json.loads(evidence.read_text())
    assert data['shared_preflight']==outcome
    assert len(data['projects'])==3 and all('tier_counts' not in row['report'] for row in data['projects'])
    assert 'stopped the audit before any project collection or evaluation' in markdown.read_text()


@pytest.mark.parametrize('selected', [None, 'Podcast transcript clip finder'])
def test_cold_verifier_can_retain_private_per_project_state(monkeypatch,tmp_path,selected):
    import app
    import os
    import sys
    from pathlib import Path
    from runpy import run_path

    root=Path(__file__).parents[1]
    script=root/'scripts/research/verify-volume.py'
    main=run_path(str(script))['main']
    monkeypatch.setattr(os,'environ',os.environ.copy())
    monkeypatch.setattr(app,'DB',app.DB)
    monkeypatch.setitem(main.__globals__,'load_private_config',lambda:None)
    state=tmp_path/'audit-state'
    markdown=tmp_path/'results.md'
    evidence=tmp_path/'evidence.json'
    monkeypatch.setattr(sys,'argv',[str(script),'--cold-start','--briefs',str(root/'docs/volume-v2-phase-4-briefs.json'),
        '--state-dir',str(state),'--output',str(markdown),'--evidence-output',str(evidence),
        *(['--case',selected] if selected else [])])
    main()
    assert state.stat().st_mode & 0o077==0
    assert (state/'provider-budget.sqlite3').exists()
    assert markdown.read_text().count('Cold-start dry run.')==(1 if selected else 3)
    if selected:
        import json
        assert [row['name'] for row in json.loads(evidence.read_text())['projects']]==[selected]


@pytest.mark.parametrize(('arguments','error'), [
    (['--live'], '--live requires --confirm-spend'),
    (['--live','--confirm-spend','--budget','14','--prior-bound','1.1'],
     'the combined budget and prior bound must be at most $15'),
    (['--live','--confirm-spend','--budget','14','--prior-bound','1',
      '--case','Notes app','--project-prior','Notes app=1.1'],
     'Per-project earlier spend exceeds the combined prior bound'),
])
def test_live_volume_budget_is_validated_before_loading_credentials(monkeypatch,capsys,arguments,error):
    from pathlib import Path
    from runpy import run_path
    import sys

    script=Path(__file__).parents[1]/'scripts/research/verify-volume.py'
    main=run_path(str(script))['main']
    monkeypatch.setattr(sys,'argv',[str(script),*arguments])
    monkeypatch.setitem(main.__globals__,'load_private_config',
                        lambda: pytest.fail('Invalid spend options reached provider setup'))
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code==2
    assert error in capsys.readouterr().err
