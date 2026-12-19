import asyncio
import hashlib
import hmac
import importlib.util
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

spec=importlib.util.spec_from_file_location('licensing_main',Path(__file__).parents[1]/'src/main.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Statement:
 def __init__(self,db,sql): self.db,self.sql,self.args=db,sql,()
 def bind(self,*args): self.args=args;return self
 async def first(self):
  r=self.db.execute(self.sql,self.args).fetchone();self.db.commit();return dict(r) if r else None
 async def run(self): self.db.execute(self.sql,self.args);self.db.commit()
class Binding:
 def __init__(self):
  self.db=sqlite3.connect(':memory:',check_same_thread=False);self.db.row_factory=sqlite3.Row;self.db.executescript((Path(__file__).parents[1]/'schema.sql').read_text());self.db.executescript((Path(__file__).parents[1]/'inventory.sql').read_text());self.db.executescript((Path(__file__).parents[1]/'migrations/2026-11-01-wise-direct-sales.sql').read_text())
 def prepare(self,sql): return Statement(self.db,sql)

@pytest.fixture
def setup(monkeypatch):
 env=SimpleNamespace(DB=Binding(),OUTLOUD_SANDBOX_CHECKOUT="1",STRIPE_PAYMENT_METHOD_CONFIGURATION="pmc_test",STRIPE_FOUNDING_PRICE="price_fixture",LICENSE_ISSUER_V1='issuer-test-only-'+'x'*32,STRIPE_SECRET_KEY='sk_test_fixture',GATEWAY_SECRET='gateway-test-only',STRIPE_WEBHOOK_SECRET='whsec_fixture',ADMIN_SECRET='admin-test-only',PAYMENT_MODE='test',SITE_URL='https://tryoutloud.pages.dev')
 env.DB.db.executescript((Path(__file__).parents[1]/'migrations/2026-12-16-release.sql').read_text())
 paid={'amount_total':9999,'customer':'cus_fixture','data':[{'price':{'id':'price_fixture'},'quantity':1}],'id' :'cs_test_fixture','livemode':False,'mode':'payment','amount_subtotal':9999,'currency':'gbp','payment_status':'unpaid','metadata':{'outloud_offer':m.OFFER,'terms_version':m.VERSION},'customer_details':{'email':'buyer@example.com'},'payment_intent':'pi_fixture','url':'https://checkout.stripe.com/c/pay/cs_test_fixture'}
 paid.update(status='open',payment_method_types=['card'],line_items={'data':paid['data']})
 async def stripe(*args,**kwargs):
  if args[1]=='POST' and args[2]=='checkout/sessions':
   paid.update(client_reference_id=args[3]['client_reference_id'])
  return paid.copy()
 monkeypatch.setattr(m,'stripe',stripe);m.api.state.env=env
 with TestClient(m.api,base_url="https://testserver") as client: yield client,env,paid

def purchase(c):
 h={'x-outloud-gateway':'gateway-test-only','origin':'https://tryoutloud.pages.dev'}
 r=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers=h);assert r.status_code==200,r.text
 cookie=r.cookies.get(m.COOKIE);assert cookie
 c.cookies.set(m.COOKIE,cookie)
 return {'x-outloud-gateway':'gateway-test-only'}

def claim(c,h): return c.get('/api/purchase/license?session_id=cs_test_fixture',headers=h)

@pytest.mark.parametrize('origin', ['https://tryoutloud.xyz', 'https://tryoutloud.pages.dev', 'https://unrelated.example'])
def test_checkout_returns_to_the_requesting_outloud_domain(setup, monkeypatch, origin):
 c,e,paid=setup
 e.SITE_URL='https://tryoutloud.xyz'
 e.LEGACY_SITE_URL='https://tryoutloud.pages.dev'
 created=[]
 paid["status"]="open"
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST' and path=='checkout/sessions':
   created.append(data)
   paid.update(client_reference_id=data['client_reference_id'])
  if path.endswith("/expire"): paid["status"]="expired"
  return paid.copy()
 monkeypatch.setattr(m,'stripe',stripe)
 headers={'x-outloud-gateway':'gateway-test-only','origin':origin}
 response=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers=headers)
 if origin=='https://unrelated.example':
  assert response.status_code==403 and not created
  assert c.post('/api/purchase/cancel',headers=headers).status_code==403
  return
 assert response.status_code==200 and response.cookies.get(m.COOKIE)
 assert created[0]['success_url']==origin+'/purchase/?session_id={CHECKOUT_SESSION_ID}'
 assert created[0]['cancel_url']==origin+'/?checkout=cancelled#pricing'
 quote=c.get('/api/purchase/pricing',headers=headers)
 assert quote.json()['currency']=='gbp' and created[0]['line_items[0][price]']=='price_fixture'
 assert c.get('/api/purchase/pricing').status_code==403
 assert c.post('/api/purchase/cancel',headers=headers).status_code==200

def webhook(c,env,paid,kind='checkout.session.completed',eid='evt_fixture'):
 event={'id':eid,'type':kind,'livemode':env.PAYMENT_MODE=='live','data':{'object':paid}}
 body=json.dumps(event).encode();t=str(int(time.time()));sig=hmac.new(env.STRIPE_WEBHOOK_SECRET.encode(),t.encode()+b'.'+body,hashlib.sha256).hexdigest()
 return c.post('/webhooks/stripe',content=body,headers={'stripe-signature':f't={t},v1={sig}'})

def test_unpaid_redirect_does_not_issue_and_claim_is_browser_bound(setup):
 c,e,s=setup;h=purchase(c)
 assert claim(c,h).status_code==202
 assert e.DB.db.execute('select count(*) from licenses').fetchone()[0]==0
 c.cookies.clear();assert claim(c,h).status_code==403
 assert c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':'https://evil.example'}).status_code==403

def test_paid_webhook_key_download_retry_active(setup):
 c,e,s=setup;h=purchase(c);s['payment_status']='paid'
 assert webhook(c,e,s).status_code==200
 first=claim(c,h).json();assert first['license_key'].startswith('OL-') and first['status']=='active'
 assert first['founding_number']==1
 assert webhook(c,e,s,eid='evt_retry').status_code==200
 assert claim(c,h).json()['license_key']==first['license_key']
 assert e.DB.db.execute('select count(*) from licenses').fetchone()[0]==1
 assert first['license_key'] not in str(list(e.DB.db.execute('select * from licenses').fetchone()))
 body={'license_key':first['license_key'],'device_id':'installation-123456789'}
 r=c.post('/v1/licenses/activate',json=body);assert r.json()['unlocked'] is True
 assert c.post('/admin/release',json={'session_id':s['id']}).status_code==403
 r=c.post('/admin/release',json={'session_id':s['id']},headers={'authorization':'Bearer admin-test-only'});assert r.status_code==200
 before=r.json()['access_starts_at'];end=r.json()['access_ends_at'];assert int(end[:4])==int(before[:4])+1
 assert c.post('/admin/release',json={'session_id':s['id']},headers={'authorization':'Bearer admin-test-only'}).json()['access_starts_at']==before
 token=c.post('/v1/licenses/activate',json=body).json()['device_token']
 assert c.post('/v1/licenses/check',json={'device_token':token}).json()['unlocked']
 for device in ['installation-222222222','installation-123456789']:
  assert c.post('/v1/licenses/activate',json={**body,'device_id':device}).status_code==200
 assert c.post('/v1/licenses/activate',json={**body,'device_id':'installation-333333333'}).status_code==409

def test_refund_before_fulfillment_revokes_and_invalid_signature_fails(setup):
 c,e,s=setup;h=purchase(c);s['payment_status']='paid'
 assert c.post('/webhooks/stripe',json={},headers={'stripe-signature':'bad'}).status_code==400
 assert webhook(c,e,{'payment_intent':'pi_fixture'},'charge.refunded','evt_refund').status_code==200
 assert webhook(c,e,s).status_code==200
 assert claim(c,h).status_code==403

def test_wrong_environment_price_and_unknown_checkout_fail(setup):
 c,e,s=setup;purchase(c);s['payment_status']='paid'
 for field,value in [('livemode',True),('amount_subtotal',1),('id','cs_test_someone_else')]:
  changed={**s,field:value}
  assert webhook(c,e,changed,eid='evt_'+field).status_code in (400,422)
 assert e.DB.db.execute('select count(*) from licenses').fetchone()[0]==0

def test_expired_and_revoked_license_sessions_do_not_unlock(setup):
 c,e,s=setup;h=purchase(c);s['payment_status']='paid';key=claim(c,h).json()['license_key']
 e.DB.db.execute("update licenses set status='active',access_starts_at='2020-01-01T00:00:00+00:00',access_ends_at='2021-01-01T00:00:00+00:00'");e.DB.db.commit()
 assert c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'installation-123456789'}).json()['status']=='expired'
 assert m.year_after('2024-02-29T12:00:00+00:00')=='2025-02-28T12:00:00+00:00'

def test_recovery_requires_owner_authorization_and_matching_receipt(setup):
 c,e,s=setup;h=purchase(c);s['payment_status']='paid';expected=claim(c,h).json()['license_key']
 body={'session_id':s['id'],'email':'buyer@example.com'}
 assert c.post('/admin/recover',json=body).status_code==403
 auth={'authorization':'Bearer admin-test-only'}
 assert c.post('/admin/recover',json={**body,'email':'wrong@example.com'},headers=auth).status_code==404
 assert c.post('/admin/recover',json=body,headers=auth).json()['license_key']==expected

def test_preorder_session_restores_without_starting_access_year(setup):
 c,e,s=setup
 key=m.key_for(s['id'],e.LICENSE_ISSUER_V1)
 e.DB.db.execute("INSERT INTO licenses(session_id,key_hash,email,status,created_at,livemode,payment_intent) VALUES(?,?,?,'reserved',?,0,'pi_fixture')",(s['id'],m.digest(key),'a@example.com',m.iso()))
 e.DB.db.commit()
 r=c.post('/v1/licenses/activate' ,json={'license_key':key,'device_id':'preorder-installation-1234'})
 assert r.status_code==200
 data=r.json();assert data['status']=='reserved' and data['preorder_verified'] and not data['unlocked']
 assert data['access_starts_at'] is None and data['access_ends_at'] is None
 restored=c.post('/v1/licenses/check',json={'device_token':data['device_token']}).json()
 assert restored['status']=='reserved' and restored['preorder_verified'] and not restored['unlocked']
 assert restored['access_ends_at'] is None
 assert restored['launch_at']=='2026-12-20T00:00:00+03:00'
 assert webhook(c,e,{'payment_intent':'pi_fixture'},'charge.refunded','evt_preorder_refund').status_code==200
 denied=c.post('/v1/licenses/check',json={'device_token':data['device_token']}).json()
 assert denied['status']=='revoked' and not denied['preorder_verified'] and not denied['unlocked']

def availability(c):
 return c.get('/api/purchase/availability',headers={'x-outloud-gateway':'gateway-test-only'}).json()

def test_inventory_paid_retry_refund_and_expiry(setup):
 c,e,s=setup
 assert availability(c)['total']==10 and availability(c)['remaining']==10
 h=purchase(c)
 assert availability(c)['held']==1 and availability(c)['remaining']==9
 s['payment_status']='paid'
 assert claim(c,h).status_code==200
 assert webhook(c,e,s).status_code==200
 assert availability(c)['issued']==1 and availability(c)['held']==0
 assert webhook(c,e,{'payment_intent':'pi_fixture'},'charge.refunded','evt_capacity_refund').status_code==200
 assert availability(c)['remaining']==9
 s.update(id='cs_test_abandoned',status='open',payment_status='unpaid')
 purchase(c)
 s.update(status='expired')
 assert availability(c)['remaining']==8
 assert webhook(c,e,s,'checkout.session.expired','evt_expired').status_code==200
 assert availability(c)['remaining']==9

def test_final_slot_is_reserved_before_stripe_and_sold_out_blocks(setup,monkeypatch):
 c,e,s=setup
 e.DB.db.execute("UPDATE release_slots SET session_id='occupied_'||slot,issued_at='2026-10-30' WHERE slot<10");e.DB.db.commit()
 async def upstream(env,method,path,data=None,idem=None):
  # A second concurrent request sees no slot while the first is awaiting Stripe.
  state=await m.DB(env.DB).first('SELECT COUNT(*) AS n FROM release_slots WHERE claim_hash IS NULL AND session_id IS NULL')
  assert state['n']==0
  s.update(client_reference_id=data['client_reference_id'])
  assert int(data['expires_at'])>time.time()+1800
  return s.copy()
 monkeypatch.setattr(m,'stripe',upstream)
 purchase(c)
 assert availability(c)['remaining']==0
 c.cookies.clear()  # A different buyer cannot claim the final held place.
 r=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':'https://tryoutloud.pages.dev'})
 assert r.status_code==409
 assert availability(c)['held']==1

def test_stripe_failure_quarantines_uncertain_hold(setup,monkeypatch):
 c,e,s=setup
 async def unavailable(*args,**kwargs): raise m.HTTPException(502,'Stripe unavailable')
 monkeypatch.setattr(m,'stripe',unavailable)
 r=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':'https://tryoutloud.pages.dev'})
 assert r.status_code==502 and availability(c)['remaining']==9


def test_founding_place_is_database_backed_and_survives_restore(setup):
 c,e,s=setup;h=purchase(c);s['payment_status']='paid';key=claim(c,h).json()['license_key']
 data=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'founding-number-installation'}).json()
 actual=e.DB.db.execute('select slot from release_slots where session_id=?',(s['id'],)).fetchone()[0]
 assert data['founding_number']==actual and 1<=actual<=10
 assert claim(c,h).json()['founding_number']==data['founding_number']
 restored=c.post('/v1/licenses/check',json={'device_token':data['device_token']}).json()
 assert restored['founding_number']==actual
 webhook(c,e,{'payment_intent':'pi_fixture'},'charge.refunded','evt_number_refund')
 revoked=c.post('/v1/licenses/check',json={'device_token':data['device_token']}).json()
 assert revoked['founding_number']==actual and not revoked['preorder_verified']


@pytest.mark.parametrize("country","AT BE BG HR CY EE FI FR DE GR IE IT LV LT LU MT NL PT SK SI ES AD MC SM VA ME XK AX BL GF GP MQ MF PM RE YT TF IC EA DK SE PL RO HU CZ CH KE US GB".split())
def test_fixed_gbp_price_for_every_country(setup,monkeypatch,country):
 c,e,s=setup
 captured={}
 async def upstream(env,method,path,data=None,idem=None):
  captured.update(data or {})
  s.update(client_reference_id=data['client_reference_id'])
  return s.copy()
 monkeypatch.setattr(m,'stripe',upstream)
 r=c.post('/api/purchase/start',json={"accepted":m.VERSION,"currency":"usd","amount":1},headers={'x-outloud-gateway':e.GATEWAY_SECRET,'origin':e.SITE_URL,'x-outloud-country':country})
 assert r.status_code==200 and captured['line_items[0][price]']=='price_fixture'
 assert captured['adaptive_pricing[enabled]']=='false'
 assert captured['metadata[terms_version]']==m.VERSION
 assert availability(c)['catalogue']['plans']['founding']['pence']==9999


def test_direct_wise_history_is_preserved_separately(setup):
 c,e,s=setup
 assert e.DB.db.execute("select sum(quantity) from direct_sales").fetchone()[0]==49
 assert availability(c)['issued']==0 and availability(c)['remaining']==10
 purchase(c)
 e.PAYMENT_MODE='live'
 assert c.get('/api/purchase/availability',headers={'x-outloud-gateway':e.GATEWAY_SECRET}).status_code==503

def test_back_button_reuses_open_checkout_without_another_hold(setup,monkeypatch):
 c,e,s=setup;s['status']='open';calls=[]
 original=m.stripe
 async def recording(*args,**kwargs):
  calls.append((args[1],args[2]));return await original(*args,**kwargs)
 monkeypatch.setattr(m,'stripe',recording)
 purchase(c);before=availability(c)
 assert c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':e.SITE_URL}).status_code==200
 assert availability(c)==before
 assert calls==[('POST','checkout/sessions'),('GET','checkout/sessions/cs_test_fixture')]


def test_forged_key_and_device_token_do_not_unlock(setup):
 c,e,s=setup
 r=c.post('/v1/licenses/activate',json={'license_key':'OL-AAAAAA-BBBBBB-CCCCCC-DDDDDD','device_id':'forged-installation-1234'})
 assert r.status_code==403
 assert c.post('/v1/licenses/check',json={'device_token':'forged-token-'+'x'*32}).status_code==403
 for _ in range(19):
  assert c.post('/v1/licenses/activate',json={'license_key':'OL-AAAAAA-BBBBBB-CCCCCC-DDDDDD','device_id':'forged-installation-1234'}).status_code==403
 assert c.post('/v1/licenses/activate',json={'license_key':'OL-AAAAAA-BBBBBB-CCCCCC-DDDDDD','device_id':'forged-installation-1234'}).status_code==429


def test_new_checkout_attempts_are_throttled(setup):
 c,e,s=setup
 e.DB.db.execute("INSERT INTO rate_limits(bucket,attempts) VALUES (?,6)",(f'checkout:{m.digest("testclient")}:{int(time.time())//600}',));e.DB.db.commit()
 r=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':e.SITE_URL})
 assert r.status_code==429 and availability(c)['remaining']==10


def test_clean_live_inventory_starts_with_only_real_purchases(setup):
 c,e,s=setup;e.PAYMENT_MODE='live'
 assert availability(c)['issued']==0 and availability(c)['remaining']==10
 assert not any(p['enabled'] for p in availability(c)['catalogue']['plans'].values())
 assert c.post('/api/purchase/start',json={'accepted':m.VERSION},headers=cancellation_headers(e)).status_code==503

def test_live_start_rejects_test_database_even_with_only_unpaid_sessions(setup):
 c,e,s=setup;purchase(c);e.PAYMENT_MODE='live'
 r=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers={'x-outloud-gateway':'gateway-test-only','origin':e.SITE_URL})
 assert r.status_code==503


@pytest.mark.parametrize('slot,expected', [(1,50),(2,51),(151,200),(None,None)])
def test_live_founding_numbers_follow_the_49_paid_direct_members(setup,slot,expected):
 c,e,s=setup;e.PAYMENT_MODE='live'
 assert m.founding_number(slot,e)==expected

def test_late_success_needs_review(setup):
 c,e,s=setup
 purchase(c)
 s.update(status='expired')
 assert webhook(c,e,s,'checkout.session.expired','evt_expired').status_code==200
 s.update(payment_status='paid')
 assert webhook(c,e,s).status_code==409
 assert e.DB.db.execute('select count(*) from payment_review').fetchone()[0]==1
 assert availability(c)['issued']==0

def cancellation_headers(e):
 return {'x-outloud-gateway':e.GATEWAY_SECRET,'origin':e.SITE_URL}

def mock_checkout_state(monkeypatch,s,pi_status='requires_payment_method',race=False):
 calls=[]
 async def upstream(env,method,path,data=None,idem=None):
  calls.append((method,path))
  if path.startswith('payment_intents/'):
   return {'id':'pi_fixture','status':pi_status}
  if path.startswith('checkout/sessions?'):
   return {'data':[s.copy()]}
  if path.endswith('/expire'):
   if race:
    s.update(payment_status='paid',status='complete')
    raise m.HTTPException(502,'Stripe session completed during cancellation')
   s['status']='expired'
  return s.copy()
 monkeypatch.setattr(m,'stripe',upstream)
 return calls

def test_return_to_site_expires_only_own_unpaid_checkout(setup,monkeypatch):
 c,e,s=setup;purchase(c);s['status']='open';calls=mock_checkout_state(monkeypatch,s)
 r=c.post('/api/purchase/cancel',headers=cancellation_headers(e))
 assert r.status_code==200 and r.json()['released']
 assert availability(c)['remaining']==10 and availability(c)['held']==0
 assert ('POST','checkout/sessions/'+s['id']+'/expire') in calls
 assert c.post('/api/purchase/cancel',headers=cancellation_headers(e)).status_code==200
 assert len([x for x in calls if x[0]=='POST'])==1
 assert e.DB.db.execute('select count(*) from licenses').fetchone()[0]==0

def test_cancel_cannot_target_another_browser_or_cross_site(setup,monkeypatch):
 c,e,s=setup;purchase(c);s['status']='open';calls=mock_checkout_state(monkeypatch,s)
 assert c.post('/api/purchase/cancel',headers={**cancellation_headers(e),'origin':'https://other.example'}).status_code==403
 c.cookies.clear()
 assert c.post('/api/purchase/cancel',json={'session_id':s['id']},headers=cancellation_headers(e)).json()['released']
 assert availability(c)['held']==1 and calls==[]

@pytest.mark.parametrize('race',[False,True])
def test_cancel_never_releases_payment_completed_before_or_during_return(setup,monkeypatch,race):
 c,e,s=setup;purchase(c);s['status']='open'
 if not race:s.update(payment_status='paid',status='complete')
 mock_checkout_state(monkeypatch,s,race=race)
 r=c.post('/api/purchase/cancel',headers=cancellation_headers(e))
 assert r.status_code==200 and r.json()['released']
 assert availability(c)['issued']==1 and availability(c)['remaining']==9
 assert c.get('/api/purchase/license?session_id='+s['id'],headers={'x-outloud-gateway':e.GATEWAY_SECRET}).status_code==200

def test_pending_bank_payment_keeps_reservation_until_definitive_result(setup,monkeypatch):
 c,e,s=setup;purchase(c);s.update(status='complete',payment_status='unpaid')
 mock_checkout_state(monkeypatch,s)
 r=c.post('/api/purchase/cancel',headers=cancellation_headers(e))
 assert r.status_code==202 and r.json()['released'] is False
 assert availability(c)['held']==1

def test_card_decline_webhook_closes_session_and_restores_place_once(setup,monkeypatch):
 c,e,s=setup;purchase(c);s['status']='open';calls=mock_checkout_state(monkeypatch,s)
 pi={'id':'pi_fixture','metadata':{'outloud_offer':m.OFFER,'terms_version':m.VERSION},'status':'requires_payment_method'}
 assert webhook(c,e,pi,'payment_intent.payment_failed','evt_declined').status_code==200
 assert availability(c)['held']==0 and availability(c)['remaining']==10
 assert webhook(c,e,pi,'payment_intent.payment_failed','evt_declined').status_code==200
 assert len([x for x in calls if x[0]=='POST'])==1

@pytest.mark.parametrize('status',['processing','requires_action','succeeded'])
def test_delayed_failure_event_does_not_interrupt_a_new_payment_attempt(setup,monkeypatch,status):
 c,e,s=setup;purchase(c);s['status']='open';calls=mock_checkout_state(monkeypatch,s,pi_status=status)
 pi={'id':'pi_fixture','metadata':{'outloud_offer':m.OFFER,'terms_version':m.VERSION},'status':'requires_payment_method'}
 assert webhook(c,e,pi,'payment_intent.payment_failed','evt_old_failure').status_code==200
 assert availability(c)['held']==1
 assert not any(method=='POST' for method,path in calls)

@pytest.mark.parametrize('paid',[False,True])
def test_due_checkout_reconciles_with_stripe_when_expiry_webhook_is_delayed(setup,monkeypatch,paid):
 c,e,s=setup;purchase(c)
 e.DB.db.execute('update release_slots set hold_expires_at=?',(int(time.time())-10,));e.DB.db.commit()
 s.update(status='complete' if paid else 'expired',payment_status='paid' if paid else 'unpaid')
 mock_checkout_state(monkeypatch,s)
 data=availability(c)
 assert data['held']==0 and data['issued']==int(paid) and data['remaining']==(9 if paid else 10)

def test_due_checkout_is_not_freed_when_stripe_cannot_confirm_status(setup,monkeypatch):
 c,e,s=setup;purchase(c)
 e.DB.db.execute('update release_slots set hold_expires_at=?',(int(time.time())-10,));e.DB.db.commit()
 async def unavailable(*args,**kwargs):raise m.HTTPException(502,'Stripe temporarily unavailable')
 monkeypatch.setattr(m,'stripe',unavailable)
 assert availability(c)['held']==1
 assert c.post('/api/purchase/cancel',headers=cancellation_headers(e)).status_code==502
 assert e.DB.db.execute('select count(*) from release_slots where session_id is not null').fetchone()[0]==1

def test_consent_and_claim_replay(setup):
 c,e,s=setup
 assert c.post('/api/purchase/start',headers=cancellation_headers(e),json={}).status_code==422
 assert availability(c)['held']==0
 h=purchase(c)
 s['payment_status']='paid'
 assert claim(c,h).status_code==200
 c.cookies.delete('__Host-outloud-delivery')
 assert claim(c,h).status_code==403
 assert webhook(c,e,{'payment_intent':'pi_fixture','refunded':False},'charge.refunded','evt_partial').status_code==200
 assert e.DB.db.execute('select status from licenses').fetchone()[0]=='active'


@pytest.mark.parametrize("plan",["launch","growth","scale"])
@pytest.mark.parametrize("live",[False,True])
def test_verified_cycle_only_once(setup,monkeypatch,plan,live):
 c,e,s=setup
 price=m.PLANS[plan][1]
 e.OUTLOUD_SANDBOX_BILLING="1"
 setattr(e,"STRIPE_"+plan.upper()+"_PRICE","price_monthly")
 if live:
  e.PAYMENT_MODE='live'
  e.STRIPE_SECRET_KEY='sk_live_fixture'
  e.STRIPE_PORTAL_CONFIGURATION='bpc_fixture'
  e.OUTLOUD_LIVE_BILLING=m.VERSION
  s.update(id='cs_live_fixture',livemode=True)
 assert m.catalogue(e)['plans'][plan]['enabled']
 now=int(time.time())
 invoice={'id':'in_1','customer':'cus_fixture','customer_email':'buyer@example.com','livemode':live,
          'currency':'gbp','amount_paid':price,'status':'paid','billing_reason':'subscription_create',
          'parent':{'subscription_details':{'subscription':'sub_1'}},
          'lines':{'data':[{'quantity':1,'period':{'start':now-120,'end':now+2592000},
                   'pricing':{'price_details':{'price':'price_monthly'}}}]}}
 subscription={'id':'sub_1','customer':'cus_fixture','livemode':live,'latest_invoice':'in_1','status':'active'}
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST':
   assert data['mode']=='subscription'
   subscription['metadata']={'billing_order':data['client_reference_id']}
   s.update(mode='subscription',subscription='sub_1',amount_total=price,amount_subtotal=price,
            metadata={'billing_order':data['client_reference_id'],'terms_version':m.VERSION},
            client_reference_id=data['client_reference_id'],status='open')
  if path.startswith('subscriptions/'):return subscription
  if path.startswith('invoices/'):return invoice
  if 'line_items' in path:return {'data':[{'quantity':1,'price':{'id':'price_monthly'}}]}
  return s.copy()
 monkeypatch.setattr(m,'stripe',stripe)
 for _ in range(2):
  assert c.post('/api/purchase/start',headers=cancellation_headers(e),json={'plan':plan,'accepted':m.VERSION,'operation':'a'*64}).status_code==200
 assert e.DB.db.execute("SELECT count(*) FROM billing_orders").fetchone()[0]==1
 s.update(payment_status='paid',status='complete')
 assert webhook(c,e,s).status_code==200
 assert webhook(c,e,invoice,'invoice.paid','evt_invoice').status_code==200
 subscription.update(cancel_at_period_end=True)
 assert webhook(c,e,subscription,'customer.subscription.updated','evt_cancel').status_code==200
 assert e.DB.db.execute("SELECT count(*) FROM billing_periods").fetchone()[0]==1
 assert e.DB.db.execute("SELECT cancelled FROM billing_orders").fetchone()[0]==1
 assert e.DB.db.execute("SELECT count(*) FROM licenses WHERE status='active' AND livemode=?",(int(live),)).fetchone()[0]==1


def test_verified_topup_and_refund_only_affects_pack(setup,monkeypatch):
 c,e,s=setup
 h=purchase(c)
 s['payment_status']='paid'
 key=claim(c,h).json()['license_key']
 token=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'installation-123456789'}).json()['device_token']
 e.OUTLOUD_SANDBOX_BILLING="1"
 e.STRIPE_TOPUP_1000_PRICE="price_topup"
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST':
   assert data['customer']=='cus_fixture' and data['mode']=='payment'
   s.update(id='cs_test_pack',amount_total=1000,amount_subtotal=1000,payment_intent='pi_pack',status='open',
             client_reference_id=data['client_reference_id'],metadata={'billing_order':data['client_reference_id'],'terms_version':m.VERSION})
  if 'line_items' in path:return {'data':[{'quantity':1,'price':{'id':'price_topup'}}]}
  return s.copy()
 monkeypatch.setattr(m,'stripe',stripe)
 body={'device_token':token,'accepted':m.VERSION,'pack':'1000','operation':'a'*36}
 assert c.post('/v1/billing/topup',json=body).status_code==200
 assert webhook(c,e,s).status_code==200
 assert webhook(c,e,s,eid='evt_again').status_code==200
 def check():return c.post('/v1/licenses/check',json={'device_token':token}).json()
 assert [(p['amount'],p['state']) for p in check()['payments']]==[(1000,'paid')]
 assert webhook(c,e,{'payment_intent':'pi_pack'},'charge.refunded','evt_reverse').status_code==200
 assert check()['payments'][0]['state']=='reversed' and check()['unlocked']


@pytest.mark.parametrize('field,value',[('currency','eur'),('amount_total',1),('livemode',True),('line_items',{'data':[]})])
def test_misconfigured_checkout_never_redirects(setup,field,value):
 c,e,s=setup
 s[field]=value
 response=c.post('/api/purchase/start',json={'accepted':m.VERSION},headers=cancellation_headers(e))
 assert response.status_code==409 and 'url' not in response.json()
 assert availability(c)['held']==1
 assert e.DB.db.execute("SELECT count(*) FROM payment_review").fetchone()[0]==1


def test_release_restore_concurrent_final_slot(setup,tmp_path):
 from concurrent.futures import ThreadPoolExecutor
 c,e,s=setup
 path=tmp_path/'restore.db'
 migration=(Path(__file__).parents[1]/'migrations/2026-12-16-release.sql').read_text()
 with sqlite3.connect(path) as db:
  e.DB.db.backup(db)
  db.executescript(migration)
  assert db.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
  assert db.execute('SELECT COUNT(*) FROM release_slots').fetchone()[0]==10
  db.execute("UPDATE release_slots SET issued_at='prior' WHERE slot<10")
 def attempt(i):
  with sqlite3.connect(path) as db:
   return db.execute(m.RESERVE_SLOT,(str(i),int(time.time())+1860,'price_fixture',m.VERSION,m.iso())).fetchone()
 with ThreadPoolExecutor(8) as pool:
  assert list(filter(bool,pool.map(attempt,range(16))))==[(10,)]


def test_lost_stripe_response_reuses_same_attempt(setup,monkeypatch):
 c,e,s=setup
 calls=[]
 async def upstream(env,method,path,data=None,idem=None):
  calls.append((data,idem))
  if len(calls)==1:raise m.HTTPException(502,'timeout')
  s.update(client_reference_id=data['client_reference_id'])
  return s.copy()
 monkeypatch.setattr(m,'stripe',upstream)
 args=dict(headers=cancellation_headers(e),json={'accepted':m.VERSION,'operation':'b'*64})
 assert c.post('/api/purchase/start',**args).status_code==502
 assert c.post('/api/purchase/start',**args).status_code==200
 assert calls[0]==calls[1] and availability(c)['held']==1
 assert e.DB.db.execute("SELECT count(*) FROM payment_review WHERE resolved IS NULL").fetchone()[0]==0


def test_missed_event_reconciliation_no_key_exposure(setup):
 c,e,s=setup
 headers=purchase(c)
 s['payment_status']='paid'
 data=dict(ticket='OPS-22',session_id=s['id'])
 assert c.post('/admin/reconcile',json=data).status_code==403
 for _ in range(2):
  r=c.post('/admin/reconcile',json=data,headers={'Authorization':'Bearer '+e.ADMIN_SECRET})
  assert r.json()=={'license':{'status':'active','collected':0},'billing':None}
 assert e.DB.db.execute("SELECT count(finished) FROM support_reconciliation").fetchone()[0]==2
 assert availability(c)['issued']==1
 assert claim(c,headers).status_code==200


def test_founder_conversion_requires_expiration_and_preserves_subject(setup,monkeypatch):
 c,e,s=setup
 headers=purchase(c)
 s['payment_status']='paid'
 key=claim(c,headers).json()['license_key']
 device=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'retained-installation'}).json()['device_token']
 def lease():return c.post('/v1/licenses/check',json={'device_token':device}).json()
 original=lease()
 db=e.DB.db
 e.OUTLOUD_SANDBOX_BILLING='1'
 e.STRIPE_LAUNCH_PRICE='price_launch'
 db.execute("UPDATE release_slots SET issued_at='sold' WHERE issued_at IS NULL")
 db.execute("""INSERT INTO billing_orders(id,owner_session,plan,price,pence,terms,accepted,state,environment)
    VALUES('original-pack',?,'topup','price_pack',1000,?,0,'paid','test')""",(s['id'],m.VERSION))
 db.commit()
 body=dict(license_key=key,accepted=m.VERSION,operation='a'*64,plan='launch')
 def start(**override):return c.post('/v1/billing/continue',json={**body,**override})
 assert start().status_code==409
 now=int(time.time())
 db.execute("UPDATE licenses SET access_starts_at=?,access_ends_at=?",(m.iso(now-366*86400),m.iso(now-3600)))
 db.commit()
 assert not lease()['unlocked']
 offers=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'retained-installation'}).json()
 assert offers['status']=='expired' and offers['continuation']['launch']['pence']==4999
 assert start(accepted='stale').status_code==403
 assert start(license_key='wrong-license-key').status_code==409
 sub=dict(id='sub_continue',customer=s['customer'],status='active',livemode=False,latest_invoice='in_paid')
 invoice=dict(id='in_paid',customer=s['customer'],customer_email='qa@example.com',amount_paid=4999,currency='gbp',
              status='paid',billing_reason='subscription_create',livemode=False,
              parent={'subscription_details':{'subscription':sub['id']}},
              lines={'data':[dict(quantity=1,period=dict(start=now,end=now+2592000),
                                 pricing={'price_details':{'price':'price_launch'}})]})
 session=dict(s,id='cs_test_continue',mode='subscription',subscription=sub['id'],status='open',
              payment_status='unpaid',amount_total=4999,amount_subtotal=4999)
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST':
   assert data['customer']==s['customer'] and data['mode']=='subscription'
   order=data['client_reference_id']
   sub['metadata']={'billing_order':order}
   session.update(client_reference_id=order,metadata={'billing_order':order,'terms_version':m.VERSION})
  if path.startswith('subscriptions/'):return sub
  if path.startswith('invoices/'):return invoice
  if 'line_items' in path:return {'data':[{'price':{'id':'price_launch'},'quantity':1}]}
  return session.copy()
 monkeypatch.setattr(m,'stripe',stripe)
 assert start().status_code==200
 assert start(operation='b'*64).status_code==409
 assert start().status_code==200
 assert not lease()['unlocked']
 session.update(payment_status='paid',status='complete')
 assert webhook(c,e,session).status_code==200
 assert webhook(c,e,invoice,'invoice.paid','evt_continued').status_code==200
 active=lease()
 assert active['unlocked'] and active['plan_id']=='launch'
 assert active['license_subject']==original['license_subject']
 assert active['payments']==[dict(id='original-pack',amount=1000,state='paid')]
 assert db.execute("SELECT COUNT(*) FROM licenses").fetchone()[0]==1
 assert db.execute("SELECT COUNT(*) FROM plan_transitions").fetchone()[0]==1
 assert start(operation='c'*64).status_code==409
 assert webhook(c,e,{'payment_intent':'pi_fixture','refunded':True},'charge.refunded','evt_previous').status_code==200
 assert lease()['unlocked'] and lease()['plan_id']=='launch'
 assert db.execute("SELECT reason FROM payment_review WHERE session_id='pi_fixture'").fetchone()[0]=='prior_founder_payment'


def test_unmatched_reversal_requires_review(setup):
 c,e,s=setup
 assert webhook(c,e,{'payment_intent':'pi_unknown'},'charge.dispute.created','evt_risk').status_code==200
 assert e.DB.db.execute("SELECT reason FROM payment_review WHERE session_id='pi_unknown'").fetchone()[0]=='unmatched_payment'


def test_device_checks_sustain_five_minute_polling_and_limit_invalid_tokens(setup,monkeypatch):
 now=time.time()
 monkeypatch.setattr(m,"time",SimpleNamespace(time=lambda:now))
 c,e,s=setup
 headers=purchase(c)
 s['payment_status']='paid'
 key=claim(c,headers).json()['license_key']
 token=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'retained-installation'}).json()['device_token']
 for _ in range(251):
  assert c.post('/v1/licenses/check',json={'device_token':token}).json()['unlocked']
 for n in range(121):
  response=c.post('/v1/licenses/check',json={'device_token':f'{n:064x}'})
 assert response.status_code==429
 assert c.post('/v1/licenses/check',json={'device_token':token}).json()['unlocked']

def test_direct_checkout_verifies_hosted_consent_before_issuance(setup, monkeypatch):
 c,e,paid=setup
 original=m.stripe
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST':
   assert data['consent_collection[terms_of_service]']=='required'
   paid['metadata']['hosted_terms']=data['metadata[hosted_terms]']
  return await original(env,method,path,data,idem)
 monkeypatch.setattr(m,'stripe',stripe)
 headers={'x-outloud-gateway':e.GATEWAY_SECRET,'origin':e.SITE_URL}
 assert c.post('/api/purchase/start',json={'hosted_terms':m.VERSION},headers=headers).status_code==200
 accepted=lambda:e.DB.db.execute("select accepted_at from release_slots where session_id is not null").fetchone()[0]
 assert accepted() is None
 paid.update(status='complete',payment_status='paid')
 assert claim(c,headers).status_code==422
 assert accepted() is None
 paid['consent']={'terms_of_service':'accepted'}
 assert claim(c,headers).status_code==200
 assert accepted()

def test_history_return_does_not_expire_another_tab(setup):
 c,e,paid=setup
 headers=dict(purchase(c),origin=e.SITE_URL)
 result=c.post('/api/purchase/cancel',headers={**headers,'x-outloud-return':'0'*64})
 assert result.json()=={'released':True}
 assert c.get('/api/purchase/availability',headers=headers).json()['held']==1


@pytest.mark.parametrize("amount",[1001,12345,100000])
def test_custom_credit_price_and_replay(setup,monkeypatch,amount):
 c,e,s=setup
 h=purchase(c)
 s['payment_status']='paid'
 key=claim(c,h).json()['license_key']
 token=c.post('/v1/licenses/activate',json={'license_key':key,'device_id':'installation-123456789'}).json()['device_token']
 e.OUTLOUD_SANDBOX_BILLING="1"
 body=dict(device_token=token,accepted=m.VERSION,operation='b'*36,pack=str(amount))
 price=dict(id='price_generated',unit_amount=amount,currency='gbp')
 creates=[]
 async def stripe(env,method,path,data=None,idem=None):
  if method=='POST':
   creates.append(idem)
   assert data['success_url'].endswith('/billing/return/#'+m.return_ticket(env,data['client_reference_id'],False))
   assert data['cancel_url'].endswith('/billing/return/?cancelled=1#'+m.return_ticket(env,data['client_reference_id'],True))
   assert data['line_items[0][price_data][unit_amount]']==str(amount)
   assert data['line_items[0][price_data][currency]']=='gbp'
   assert data['customer']=='cus_fixture'
   s.update(id='cs_test_custom',amount_total=amount,amount_subtotal=amount,payment_intent='pi_custom',
      status='open',payment_status='unpaid',client_reference_id=data['client_reference_id'],
      metadata={'billing_order':data['client_reference_id'],'terms_version':m.VERSION},
      line_items={'data':[{'quantity':1,'price':price}]})
  if 'line_items' in path:return s['line_items']
  return s.copy()
 monkeypatch.setattr(m,'stripe',stripe)
 url='/v1/billing/topup'
 e.OUTLOUD_SANDBOX_BILLING='0'
 assert c.post(url,json=body).status_code==503
 assert m.catalogue(e)['custom_limit']==0
 e.OUTLOUD_SANDBOX_BILLING='1'
 assert m.catalogue(e)['custom_limit']==100000
 assert c.post(url,json=dict(body,accepted='stale')).status_code==422
 assert c.post(url,json=dict(body,device_token='z'*48)).status_code==403
 assert not creates
 for bad in ('999','-1000','1e4','100001','1000.1','01000',' 1200'):
  assert c.post(url,json=dict(body,pack=bad)).status_code==422
 assert c.post(url,json=body).status_code==200
 assert c.post(url,json=body).status_code==200 and len(creates)==1
 assert c.post(url,json=dict(body,pack='12346')).status_code==409
 s.update(status='complete',payment_status='paid')
 price['id']='price_wrong'
 with pytest.raises(m.HTTPException):
  asyncio.run(m.billing_paid(m.DB(e.DB),e,s['id']))
 price['id']='price_generated'
 assert webhook(c,e,s).status_code==200
 assert webhook(c,e,s,eid='evt_replay_custom').status_code==200
 payments=c.post('/v1/licenses/check',json={'device_token':token}).json()['payments']
 assert [(p['amount'],p['state']) for p in payments]==[(amount,'paid')]

def test_live_founder_uses_verified_price_and_reserves_until_delivery(setup,monkeypatch):
 c,e,s=setup
 e.PAYMENT_MODE='live'
 e.OUTLOUD_FOUNDING_PREORDER=m.VERSION
 assert not m.catalogue(e)['plans']['founding']['enabled']
 e.STRIPE_SECRET_KEY='rk_live_fixture'
 e.STRIPE_PAYMENT_METHOD_CONFIGURATION=''
 assert m.catalogue(e)['plans']['founding']['enabled']
 s.update(livemode=True,id='cs_live_fixture')
 original=m.stripe
 async def stripe(*args,**kwargs):
  if args[1]=='POST':
   params=args[3]
   assert params['allowed_payment_method_types[0]']=='card'
   assert params['branding_settings[button_color]']=='#302924'
   assert params['branding_settings[icon][url]'].endswith('outloud-mascot.png')
   assert params['consent_collection[terms_of_service]']=='required'
  return await original(*args,**kwargs)
 monkeypatch.setattr(m,'stripe',stripe)
 h=cancellation_headers(e)
 assert c.post('/api/purchase/start',json={'plan':'launch','accepted':m.VERSION},headers=h).status_code==503
 r=c.post('/api/purchase/start',json={'hosted_terms':m.VERSION},headers=h)
 assert r.status_code==200 and r.json()['environment']=='live'
 s.update(payment_status='paid',status='complete')
 path='/api/purchase/license?session_id=cs_live_fixture'
 assert c.get(path,headers=h).status_code==422
 s['consent']={'terms_of_service':'accepted'}
 result=c.get(path,headers=h).json()
 assert result['license_key'].startswith('OL-') and result['status']=='reserved'
 assert result['access_starts_at'] is None and result['access_ends_at'] is None
 assert availability(c)['remaining']==9 and result['founding_number']==1
 assert c.get(path,headers=h).json()['status']=='reserved'
 r=c.post('/admin/release',headers={'authorization':'Bearer '+e.ADMIN_SECRET},json={'session_id':s['id']})
 assert r.json()['status']=='active'
 assert c.get(path,headers=h).json()['access_ends_at']==m.year_after(r.json()['access_starts_at'])


def test_single_release_migration():
 db=Binding().db
 base=Path(__file__).parents[1]/'migrations'
 old=(base/'2026-12-16-release.sql').read_text()
 new=(base/'2026-12-17-single.sql').read_text()
 db.executescript(old)
 db.execute("UPDATE release_slots SET session_id='held' WHERE slot=3")
 with pytest.raises(sqlite3.IntegrityError):
  db.executescript(new)
 assert db.execute("SELECT count(*) FROM release_slots").fetchone()[0]==10
 db.execute("UPDATE release_slots SET session_id=NULL")
 for script in (new,old,new): db.executescript(script)
 assert db.execute("SELECT count(*) FROM release_slots").fetchone()[0]==1


def test_credit_return_scopes_cancel_and_replays(setup,monkeypatch):
 c,e,_=setup
 order='a'*64
 e.DB.db.execute("""INSERT INTO billing_orders(id,owner_session,plan,price,pence,terms,accepted,customer,environment,session)
    VALUES(?, 'owner','topup','price_1',1000,?,1,'cus_one','test','cs_test_1')""",(order,m.VERSION))
 e.DB.db.commit()
 calls=[]
 async def stripe(env,method,path,*args):
  calls.append(method)
  return dict(livemode=False,customer='cus_one',client_reference_id=order,id='cs_test_1',
              payment_status='unpaid',status='open' if method=='GET' else 'expired')
 monkeypatch.setattr(m,'stripe',stripe)
 def result(cancel,ticket):
  return c.post('/api/purchase/credit-result',headers={'x-outloud-gateway':e.GATEWAY_SECRET},
                json={'ticket':ticket,'cancel':cancel})
 read=m.return_ticket(e,order,False)
 close=m.return_ticket(e,order,True)
 assert result(True,read).status_code==403 and not calls
 assert result(False,read).json()['state']=='pending'
 assert result(True,close).json()['state']=='expired'
 assert result(True,close).json()['state']=='expired'
 assert calls==['GET','GET','POST']
 e.DB.db.execute("UPDATE billing_orders SET state='paid'")
 assert result(False,read).json()['state']=='paid'
