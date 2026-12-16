"""Opt-in Stripe sandbox test clocks. No live keys, production stores or real customers."""
import argparse
import asyncio
import json
import secrets
import sys
import time
from types import SimpleNamespace
import sqlite3
from contextlib import closing

from release_sandbox import ROOT, PLANS, VERSION, sandbox
sys.path[:0]=[str(ROOT/'tests'),str(ROOT.parent/'research')]
from test_licensing import Binding,m
import wallet

def require(condition,msg):
    if not condition:
        raise RuntimeError(msg)

def exercise(client):
    config=dict((k,json.loads(v)) for k,v in (line.split('=',1) for line in
                (ROOT/'.dev.vars.release-test').read_text().splitlines()))
    env=SimpleNamespace(DB=Binding(),PAYMENT_MODE='test',LICENSE_ISSUER_V1=secrets.token_hex(32),
        STRIPE_SECRET_KEY=client.headers['Authorization'].removeprefix('Bearer '),**config)
    local=env.DB.db
    local.executescript((ROOT/'migrations/2026-12-16-release.sql').read_text())
    db=m.DB(env.DB)
    ledger=sqlite3.connect(':memory:')
    def call(path,**data):
        response=(client.post(path,data=data,headers={'Idempotency-Key':secrets.token_hex(24)})
                  if data else client.get(path))
        obj=response.json()
        if not response.is_success:
            raise RuntimeError((response.status_code,obj.get('error',{}).get('code'),obj.get('error',{}).get('param')))
        if obj.get('livemode') is not False:
            raise RuntimeError('Test resources required')
        return obj
    now=int(time.time())-60
    clock=call('test_helpers/test_clocks',frozen_time=now,name='Outloud '+VERSION+' cycle check')['id']
    def advance(target):
        nonlocal now
        path='test_helpers/test_clocks/'+clock
        call(path+'/advance',frozen_time=target)
        for _ in range(60):
            time.sleep(2)
            current=call(path)
            if current['status']=='ready' and current['frozen_time']==target:
                now=target
                return
        raise RuntimeError('Clock did not settle')
    def reconcile(plan,invoice=None):
        order=dict(local.execute("SELECT * FROM billing_orders WHERE plan=?",(plan,)).fetchone())
        previous=m.time
        try:
            m.time=SimpleNamespace(time=lambda:now)
            return asyncio.run(m.reconcile_subscription(db,env,order,invoice))
        finally:
            m.time=previous
    def verify(plan,cycles):
        row=reconcile(plan)
        require(row and row['status']=='active','Missing license '+plan)
        with ledger:
            terms={**row,'plan_id':plan,'credits':PLANS[plan][3]}
            balance=wallet.sync(ledger,plan,terms,now)
            wallet.sync(ledger,plan,terms,now)
            require(balance['included']==PLANS[plan][3],'Wrong cycle allowance')
            require(ledger.execute("SELECT count(*) FROM credit_entries WHERE owner=? AND kind='grant'",(plan,)).fetchone()[0]==cycles,'Duplicate or missing grant')
        print(plan,cycles,'paid cycle(s)',balance['included'],'included',flush=True)
    subs={}
    for plan in ('launch','growth','scale'):
        price=config['STRIPE_'+plan.upper()+'_PRICE']
        buyer=call('customers',test_clock=clock,email='outloud-qa@example.com',payment_method='pm_card_visa')
        customer=buyer['id']
        card=client.get('payment_methods',params={'customer':customer,'type':'card'}).raise_for_status().json()['data'][0]
        require(card['livemode'] is False and card['customer']==customer,'Card ownership mismatch')
        order=secrets.token_hex(32)
        sub=call('subscriptions',customer=customer,default_payment_method=card['id'],
                 **{'items[0][price]':price,'metadata[billing_order]':order})
        require(sub['test_clock']==clock and sub['status']=='active','Unexpected subscription')
        sid='cs_test_fixture_'+order
        local.execute("""INSERT INTO billing_orders(id,plan,price,pence,terms,accepted,customer,session,subscription,environment)
            VALUES(?,?,?,?,?,?,?,?,?,'test')""",(order,plan,price,PLANS[plan][1],VERSION,now,customer,sid,sub['id']))
        local.commit()
        subs[plan]=sub,card['id']
        verify(plan,1)
    edge=subs['growth'][0]['items']['data'][0]['current_period_end']
    growth,good=subs['growth']
    bad=call('payment_methods/pm_card_chargeCustomerFail/attach',customer=growth['customer'])
    call('subscriptions/'+growth['id'],default_payment_method=bad['id'])
    call('subscriptions/'+subs['scale'][0]['id'],cancel_at_period_end='true')
    verify('scale',1)
    advance(edge+120)
    advance(edge+7500)
    verify('launch',2)
    require(reconcile('scale') is None,'Canceled plan unexpectedly active')
    require(wallet.balance(ledger,'scale',now)['included']==0,'Expired allowance retained')
    print('Scale cancellation preserved paid term then expired',flush=True)
    failed=call('subscriptions/'+growth['id'])
    require(failed['status']=='past_due' and reconcile('growth') is None,'Expected past-due subscription')
    require(wallet.balance(ledger,'growth',now)['included']==0,'Failed payment granted credits')
    print('Growth payment failed, no new grant',flush=True)
    call('subscriptions/'+growth['id'],default_payment_method=good)
    inv=call('invoices/'+failed['latest_invoice'])
    if inv['status']!='paid':
        call('invoices/'+inv['id']+'/pay',payment_method=good)
    verify('growth',2)
    for plan in ('launch','growth'):
        sub=subs[plan][0]
        call('subscriptions/'+sub['id'],cancel_at_period_end='true')
        reconcile(plan,sub['latest_invoice'])
        verify(plan,2)
    print('PASS renewal, failure, recovery, expiration and out-of-order replay',flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--test-clock',action='store_true',required=True)
    parser.parse_args()
    with closing(sandbox()) as client:exercise(client)
