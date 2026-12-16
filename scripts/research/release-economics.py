"""Offline stress scenarios. No network, credentials or configuration changes."""
import ast
from pathlib import Path

root = Path(__file__).resolve().parents[2]
source = ast.parse((root / 'licensing/src/main.py').read_text())
config = {node.targets[0].id: ast.literal_eval(node.value) for node in source.body
          if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
          and node.targets[0].id in ('PLANS', 'COSTS')}
costs = config['COSTS']
bundle = sum(costs.values())
assert bundle == 400 and costs == dict(conversations=150, competitors=150, for_you=100)

print("""# Release economics · scenario estimates in GBP

Rebuild from the backend root with `python3 scripts/research/release-economics.py > docs/release-economics.md`.
No approvals, live quotes or new expenditure. The [historical benchmark](agentic-macrofactor-benchmark-2026-12-12.md) missed two floors. A commercially successful run at that cost remains hypothetical.

## Inputs

Each row covers one customer's paid term. Light, expected and full mean 20%, 60% and 100% use in 400-credit equivalents. Expected is a scenario, without observed customer demand. Also stress full utilisation at 250 settled (two qualifying sections), either 150 section alone or 100 alone. Every job bears the full stack cost because section-specific savings are unverified. Fractional jobs are portfolio averages. A 3,000 grant funds seven whole bundles plus 200 credits. Without mixing sections or buying more, founders can run 84 whole bundles over 12 months. Ten founders get 360,000 credits or 900 bundle equivalents against £999.90, at most £1.111 gross per equivalent. Top-ups yield £4 per equivalent.

Illustrative deductions are 20% tax included in price and 3% plus £0.30 per payment. Assume £0.80 per USD including conversion. Replace these with verified market taxes, actual settlement FX, Stripe balance transaction fees and payout timing before approval. Use $0.2044 Actor receipts per attempt with a hypothetical $0.05 minimum, $0.0583 paid inference equivalent and 11 discovery calls at an assumed $0.005 each. Include £0.04 worker cost per attempt and £0.25 monthly storage per account plus £0.05 per modelled project. Assume maximum projects for capped plans and ten for Scale. One active worker serialises jobs. No volume savings or promotional capacity. One unconverted preview per new plan sale, 10 extra empty jobs and 10 retries per 100 delivered jobs. Model preview and retry attempts at the same cost. Fixed business overhead, support, disputes and refunds still need funding.

Gross margin uses revenue after tax less providers, worker and storage. Contribution also subtracts payment fees. Break-even is the **total provider** allowance per attempt after all other modelled costs. Cash assumes pre-funding the entire term's service before a payout, with fees withheld. Unit cost uses minimum qualifying counts, including overhead of attempts yielding zero. Stress replaces Actor cost with $1 per attempt, the historical experiment ceiling. This is neither an approved cap nor a worst-case bound. Empty attempts do not exhaust credits. Without frequency, shared capacity and cost controls, maximum liability is unknown.

| Offer | Usage | Jobs | Attempts | Cash £ | £/qualified | Gross % | Contribution £ | Contribution % | Break-even £/attempt | Stress contribution £ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|""")
provider = (.2044 + .0583 + 11*.005)*.8
plans = dict(config['PLANS'])
cohort = []
for pack in (1000,2000,5000,10000):
    plans[str(pack)] = (f'£{pack//100} pack',pack,0,pack)
for key,(name,pence,projects,credits) in plans.items():
    months = 12 if key=='founding' else 1
    net = pence/120
    fee = pence*.0003+.30
    storage = months*(.25+.05*(projects or 10)) if projects!=0 else 0
    for label,use,debit,sections in [('Light',.2,bundle,3),('Expected',.6,bundle,3),
                                     ('Full',1,bundle,3),('Partial',1,250,2),
                                     ('150 only',1,150,1),('100 only',1,100,1)]:
        jobs = credits*months*use/debit
        attempts = jobs*1.2+int(projects!=0)
        cash = storage + attempts*(provider+.04)
        gross = net-cash
        contribution = gross-fee
        ceiling = (net-fee-storage)/attempts-.04
        stress = contribution-attempts*(1-.2044)*.8
        print(f'| {name} | {label} | {jobs:g} | {attempts:g} | {cash:.2f} | {cash/(jobs*sections*15):.4f} | {gross/net:.1%} | {contribution:.2f} | {contribution/net:.1%} | {ceiling:.4f} | {stress:.2f} |')
        if key=='founding' and label in ('Full','100 only'):
            cohort.append(f'{label} across ten needs £{cash*10:.2f} in service cash and yields £{10*contribution:.2f} contribution, or £{10*stress:.2f} under stress.')
print('\n'+'\n\n'.join(cohort))
print("""
At the assumed stack cost each extra empty attempt costs £0.29416 with zero debit. An all-empty workload gives no finite cost per useful result. Packs are incremental, with existing storage and no new preview. Purchased balances can be used later, so retain reserves against unused packs. Scale storage can grow beyond this scenario. Hold sales until measured section costs fit the threshold, or fund the deficit explicitly. Options include cheaper verified collection, bounded retries and a founder-approved future price revision. Preserve existing allowances.""")
