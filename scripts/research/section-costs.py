"""Reproducible allocation scenarios. No billable calls."""
from math import ceil
from pathlib import Path
from runpy import run_path
from contextlib import redirect_stdout
import io

with redirect_stdout(io.StringIO()):
    cfg = run_path(str(Path(__file__).with_name("release-economics.py")))["config"]

print("""# Section costs and break-even scenarios

[Historical evidence](agentic-macrofactor-benchmark-2026-12-12.md) recorded $0.1370 and $0.0674 of Actor receipts on Conversations and For You. Competitors failed and its zero receipt is unsuitable as a forecast. Allow $0.15 for competitor retrieval. These estimates allocate the historical paid-equivalent inference assumption of $0.0583 by approximate token share, including ranking. Divide eleven assumed $0.005 discovery calls across the lanes. Allow £0.80 per dollar and £0.04 per invocation for processing overhead. Shared prompts and re-fetches may raise standalone costs. No new receipts were obtained.

| Operation | Actor USD | Discovery USD | Model USD | Cost GBP |
|---|---:|---:|---:|---:|""")
lanes=[("Conversations",.137,3,.009),("Competitors",.15,5,.041),("For You",.0674,3,.0083),("Full",.3544,11,.0583)]
cost={}
for name,actor,calls,inference in lanes:
    cost[name]=.8*(actor+.005*calls+inference)+.04
    print(f"| {name} | {actor:.4f} | {calls*.005:.4f} | {inference:.4f} | {cost[name]:.5f} |")
print(f"""
Scheduled and manual operations use the same lane costs. A preview, failed or partial full run, or a full retry can each cost £{cost["Full"]:.5f}. Failure earns no credits from customers. A partial run earns only the completed lanes. A second full attempt doubles the cost. An attachment to existing results uses no new provider calls.

## Full utilisation

One cohort of ten paying customers per row. Founding covers twelve months, others one month. Assumptions match [the stress model](release-economics.md) with 20% inclusive tax, 3% + £0.30 processing, storage by plan, one full preview per sale and 20% extra attempts. Also allocate £12 per month per cohort for one shared server and backup reserve. Fixed costs would be shared across simultaneous cohorts. Count every credit as usable, including fractional equivalents. For partial runs assume only For You qualifies on every full attempt. This is an adverse scenario, not a measured probability. Contribution excludes support and disputes.

| Plan | Pattern | Gross £ | Operating costs incl. fees excl. tax £ | Contribution £ | Min. gross per customer £ |
|---|---|---:|---:|---:|---:|""")
for key,(name,pence,projects,credits) in cfg["PLANS"].items():
    term=12 if key=="founding" else 1
    gross=10*pence/100
    for kind,debit in zip([row[0] for row in lanes]+["Partial"],[150,150,100,400,100]):
        c=cost.get(kind,cost["Full"])
        fixed=term*(12+10*(.25+.05*(projects or 10)))+10*(cost["Full"]+.30)
        subtotal=fixed+10*term*credits/debit*1.2*c
        minimum=ceil(100*subtotal/(1/1.2-.03)/10)/100
        spend=subtotal+.03*gross
        print(f"| {name} | {kind} | {gross:.2f} | {spend:.2f} | {gross/1.2-spend:.2f} | {minimum:.2f} |")
print("""
Break-even prices round up to a penny and hold usage constant. No entitlement or price changes are applied. No finite price covers unlimited failed operations. Before activation require bounded retries, a global spend limit, and a measured ceiling on provider cost per settled credit including failures. Treat the estimates as screening scenarios only.

## Proposed validation requiring separate approval

Use three representative products (nutrition tracker, newsletter service and video editor). For each, run one complete job and each lane separately, with fresh evidence, a 300-second deadline and zero automatic retries. Maximum proposed incremental cost $15 across twelve attempts, $1 Actors, $0.15 inference and $0.10 discovery per attempt. Require enforceable provider caps and a reserved global budget before enabling any run. Reconcile uncertain receipts before another transport or run. Record elapsed time, raw candidates, distinct original sources, author evidence, qualified counts and every receipt. Require at least 15 in every requested lane without truncating larger results. Check scheduling and failure paths by replay. No budget is authorised by this proposal.""")
