"""Explicit opt-in provisioning for Outloud's isolated Stripe sandbox only."""
import argparse
import json
from contextlib import closing
from pathlib import Path
import sys
import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from main import PLANS,VERSION

def sandbox():
    key=next(json.loads(line.split('=',1)[1]) for line in (ROOT/'.dev.vars').read_text().splitlines()
             if line.startswith('STRIPE_SECRET_KEY='))
    if not key.startswith(('sk_test_','rk_test_')):
        raise RuntimeError('Test key required')
    client=httpx.Client(base_url='https://api.stripe.com/v1/',trust_env=False,timeout=20,
        headers={'Authorization':'Bearer '+key,'Stripe-Version':'2026-09-30.endive'})
    account=client.get('account').raise_for_status().json()
    if (account.get('business_profile',{}).get('name')!='outloud sandbox'
            or client.get('balance').raise_for_status().json().get('livemode') is not False):
        raise RuntimeError('Unexpected sandbox')
    return client

def create(client,path,tag,data):
    response=client.post(path,data=data,headers={'Idempotency-Key':f'outloud-{VERSION}-{tag}'})
    if not response.is_success:
        error=response.json()['error']
        raise RuntimeError((error.get('code'),error.get('param'),error.get('message','')[:160]))
    obj=response.json()
    if obj.get('livemode') is not False:raise RuntimeError('Unexpected environment')
    return obj

def provision(client):
    config={}
    offers={k:(v[0],v[1],k!='founding') for k,v in PLANS.items()}
    offers.update({f'topup_{n}':(f'{n:,} research credits',n,False) for n in [1000,2000,5000,10000]})
    for sku,(name,pence,monthly) in offers.items():
        lookup='outloud_'+VERSION.replace('.','_')+'_'+sku
        available=client.get('prices',params={'lookup_keys[]':lookup}).raise_for_status().json()['data']
        args={'currency':'gbp','unit_amount':str(pence),'lookup_key':lookup,
              'product_data[name]':'Outloud · '+name,'metadata[version]':VERSION}
        if monthly:args['recurring[interval]']='month'
        price=available[0] if available else create(client,'prices',sku,args)
        cycle=price['recurring']
        if (price['livemode'] is not False or not price['active'] or price['unit_amount']!=pence
                or price['currency']!='gbp' or bool(cycle)!=monthly
                or monthly and (cycle['interval']!='month' or cycle['interval_count']!=1)):
            raise RuntimeError('Price mismatch '+sku)
        config['STRIPE_'+sku.upper()+'_PRICE']=price['id']
        print(sku,pence,'monthly' if monthly else 'once',flush=True)
    portal=next((r for r in client.get('billing_portal/configurations').raise_for_status().json()['data']
                 if r['metadata'].get('outloud_version')==VERSION and r['active']),None)
    portal=portal or create(client,'billing_portal/configurations','portal',{
        'metadata[outloud_version]':VERSION,'features[invoice_history][enabled]':'true',
        'features[subscription_cancel][enabled]':'true','features[subscription_cancel][mode]':'at_period_end',
        'features[payment_method_update][enabled]':'true','features[subscription_update][enabled]':'false',
        'business_profile[headline]':'Manage your Outloud subscription'})
    config['STRIPE_PORTAL_CONFIGURATION']=portal['id']
    configs=client.get('payment_method_configurations').raise_for_status().json()['data']
    name='Outloud '+VERSION
    methods=next((p for p in configs if p['name']==name),None)
    if not methods:
        args={'name':name,'card[display_preference][preference]':'on'}
        for k,v in configs[0].items():
            if isinstance(v,dict) and 'available' in v and k!='card':
                args[k+'[display_preference][preference]']='off'
        methods=create(client,'payment_method_configurations','methods',args)
    if {k for k,v in methods.items() if isinstance(v,dict) and v.get('available')}!={'card'}:
        raise RuntimeError('Review sandbox methods')
    config['STRIPE_PAYMENT_METHOD_CONFIGURATION']=methods['id']
    path=ROOT/'.dev.vars.release-test'
    path.write_text(''.join(k+'='+json.dumps(v)+'\n' for k,v in config.items()))
    print('Verified sandbox prices, card configuration and portal. Local test IDs saved.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--provision-test',action='store_true',required=True)
    parser.parse_args()
    with closing(sandbox()) as client:provision(client)
