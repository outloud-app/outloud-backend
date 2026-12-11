"""Read-only recovery of the original benchmark sources with free inference."""
import asyncio
from collections import Counter
from itertools import islice
import json
import time

import httpx

from agentic_providers import DEFAULT_MODEL, OpenRouterFreeModel, ProviderFailure
from agentic_research import Limits, ResearchSession, checked_original, original_key

ALTERNATIVE = 'nvidia/nemotron-3.5-lightning:free'


def saved_corpus(runs):
    """Preserve prior verdicts, deduplicating author records by platform identity."""
    records, evaluated, prior = {}, {}, []
    for report_path, originals_path in runs:
        report = json.loads(report_path.read_text())
        sources = json.loads(originals_path.read_text())
        ids = {}
        for source in sources:
            key = original_key(source['url'])
            if key:
                records.setdefault(key, source)
                ids[source['id']] = key
        for entry in report['trace']:
            for kind in ('rejected_ids', 'accepted_ids'):
                for source_id in (entry.get('outcome') or {}).get(kind, []):
                    if source_id in ids:
                        key = ids[source_id]
                        if kind == 'accepted_ids' or key not in evaluated:
                            evaluated[key] = kind
        prior.append({'qualified': report['qualified_count'], 'pending': report['state']['unevaluated'],
                      'record_count': len(sources), 'stop_reason': report['stop_reason']})
    return records, evaluated, prior


async def recover(project, runs, client, key, allowance_path):
    records, evaluated, prior = saved_corpus(runs)
    pending = [source for identity, source in records.items()
               if identity not in evaluated and checked_original(source)]
    unavailable = len(records)-len(evaluated)-len(pending)
    models = {}
    catalogue = {}
    for name in (DEFAULT_MODEL, ALTERNATIVE):
        try:
            model = OpenRouterFreeModel(client, key, name, allowance_path)
            catalogue[name] = await model.preflight()
        except (ProviderFailure, httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            catalogue[name] = {'error': str(error) if isinstance(error, ProviderFailure) else type(error).__name__}
        else:
            models[name] = model
    # A deterministic, interleaved sample avoids hand-picking promising posts.
    sample = [pending[i] for i in range(0, len(pending), max(1, len(pending)//6))][:6]
    diagnostics, completed, accepted = [], {}, {}

    async def one(model, sources, purpose):
        session = ResearchSession(project, model, None, Limits(model_requests=1))
        session.collect(sources)
        ids = list(session.candidates)
        before = dict(model.usage)
        started = time.monotonic()
        outcome = {}
        try:
            outcome = await session.evaluate(ids)
        except (ProviderFailure, httpx.HTTPError) as error:
            outcome = {'error': str(error) if isinstance(error, ProviderFailure) else type(error).__name__}
        receipt = {name: model.usage[name]-before[name] for name in before}
        diagnostics.append({'purpose': purpose, 'model': model.name, 'ids': ids,
                            'requested': len(ids), 'seconds': round(time.monotonic()-started, 3),
                            'requests': session.requests, 'usage': receipt,
                            'candidate_states': session.review_states, **outcome})
        for candidate_id in session.reviewed:
            if candidate_id in completed:
                continue
            completed[candidate_id] = session.review_states[candidate_id]
            if candidate_id in session.qualified:
                accepted[candidate_id] = session.qualified[candidate_id]

    # Two shared benchmark inputs at different batch sizes; both models see identical evidence.
    def terminal_provider_error():
        return bool(diagnostics and diagnostics[-1].get('error') in {
            'openrouter: http_429', 'openrouter: local_daily_limit', 'openrouter: local_minute_limit',
            'openrouter: unexpected_model', 'openrouter: unexpected_nonzero_cost',
        })

    primary = models.get(DEFAULT_MODEL) or next(iter(models.values()), None)
    if primary and sample:
        if len(models) == 2 and primary.remaining() >= 7:
            for group in (sample[:2], sample[2:]):
                if group:
                    for model in models.values():
                        if terminal_provider_error():
                            break
                        await one(model, group, 'same_corpus_model_comparison')
        while primary.remaining() and not terminal_provider_error():
            unresolved = [source for source in pending if source['id'] not in completed]
            already = Counter(candidate_id for run in diagnostics if run['model'] == primary.name
                              for candidate_id in run['ids'])
            unresolved = sorted((source for source in unresolved if already[source['id']] < 2),
                                key=lambda source: already[source['id']])
            if not unresolved:
                break
            batch_size = 3 if already[unresolved[0]['id']] else 5
            await one(primary, list(islice(unresolved, batch_size)), 'saved_corpus_recovery')

    return {'mode': 'saved_corpus_recovery', 'prior_timed_runs': prior,
            'unique_originals': len(records), 'previously_completed': len(evaluated),
            'initially_pending_eligible': len(pending), 'pending_expired_or_ineligible': unavailable,
            'new_completed': len(completed), 'new_qualified': len(accepted),
            'still_pending': len(pending)-len(completed), 'candidate_states': completed,
            'recovered_originals': list(accepted.values()), 'catalogue_preflight': catalogue,
            'local_account_requests_remaining': primary.remaining() if primary else None,
            'calls': diagnostics, 'new_social_collection_requests': 0}
