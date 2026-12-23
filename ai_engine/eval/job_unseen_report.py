"""Audit and summarize the held-out JOB measurements without touching PostgreSQL."""
import argparse
import csv
import json
import math
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import geometric_mean, median

import job_final_report as baseline
import job_unseen as study


def score(runs):
    arms = [r['arm'] for r in runs]
    if arms not in (['postgres'], study.sequence('ppo', False), study.sequence('ppo', True)):
        raise ValueError('Missing or unbalanced measurements')
    outputs = set()
    for run in runs:
        if run['status'] == 'timeout' and set(run) == {'arm', 'status'}:
            continue
        if (run['status'] != 'ok' or not 0 < run['ms'] < math.inf
                or not re.fullmatch('[0-9a-f]{64}', run['output'])):
            raise ValueError('Invalid measurement')
        outputs.add(run['output'])
    if len(outputs) > 1:
        return 'different', None, None

    def complete_time(arm):
        group = [r for r in runs if r['arm'] == arm]
        if any(r['status'] == 'timeout' for r in group):
            return None
        return median(r['ms'] for r in group)

    pg = complete_time('postgres')
    if len(runs) == 1:
        return 'shared' if pg else 'timeout', pg, pg
    policy = complete_time('ppo')
    return 'matched' if pg and policy else 'timeout', pg, policy


def won_both_rounds(runs):
    if score(runs)[0] != 'matched':
        return False
    for i in (0, 2):
        ms = {r['arm']: r['ms'] for r in runs[i:i+2]}
        if ms['ppo'] >= .95 * ms['postgres']:
            return False
    return True


def stats(rows):
    complete = [r for r in rows if r['result'] in ('shared', 'matched')]
    if not complete:
        return None
    changed = [r for r in complete if r['result'] == 'matched']
    faster = sum(r['policy'] < r['pg'] * .95 for r in changed)
    slower = sum(r['policy'] > r['pg'] * 1.05 for r in changed)
    pg = sum(r['pg'] for r in complete)
    policy = sum(r['policy'] for r in complete)
    return dict(n=len(complete), pg=pg, policy=policy, delta_pct=100 * (policy / pg - 1),
                changed_outcomes=(faster, len(changed) - faster - slower, slower),
                gm=math.exp(sum(math.log(r['pg'] / r['policy']) for r in complete) / len(complete)))


def order_changes(data):
    initial = data['initial_orders']
    if set(initial) != set(data['plans']):
        raise ValueError('Incomplete initial orders')
    changed = applied = 0
    for name, plan in data['plans'].items():
        if sorted(initial[name]) != sorted(plan['order']):
            raise ValueError(f'Invalid initial order for {name}')
        if initial[name] != plan['order']:
            changed += 1
            applied += plan['choice'] == 'ppo'
    return changed, applied


def validate(data, refit=False):
    job = study.job
    queries = {q['query_id']: q for q in job.load_workload()}
    study.verify_sources(queries)
    order_changes(data)
    if (data['seed'] != study.SEED or data['guard'] != job.GUARD_RATIO
            or data['sources'] != {p.name: h for p, h in study.INPUTS.items()}
            or data['server']['timeout'] != '50s' or set(data['plans']) != set(queries)
            or datetime.fromisoformat(data['started']) >= datetime.fromisoformat(data['finished'])):
        raise ValueError('Unexpected run or workload')
    with study.ARCHIVE.open(encoding='utf8', newline='') as f:
        records = list(csv.DictReader(f))
    if refit:
        study.torch.set_num_threads(1)
        study.torch.manual_seed(study.SEED)
    for n, (info, (train, test)) in enumerate(zip(data['folds'], study.folds(queries), strict=True), 1):
        subset = [r for r in records if r['query_id'] in train]
        examples = job.training_examples(subset, {i: queries[i]['sha256'] for i in train})
        if (info['fold'] != n or info['test_ids'] != sorted(test) or info['training_ids'] != sorted(train)
                or info['experience_ids'] != sorted(examples) or info['epochs'] != job.PPOTrainer.PPO_EPOCHS
                or info['nonzero_rewards'] != sum(e['reward'] != 0 for e in examples.values())
                or not re.fullmatch('[0-9a-f]{64}', info['weights_sha256'])):
            raise ValueError(f'Invalid training split in fold {n}')
        if refit and study.fit(train, queries, subset)[1]['weights_sha256'] != info['weights_sha256']:
            raise ValueError(f'Weights did not reproduce in fold {n}')
        for name in test:
            plan, q = data['plans'][name], queries[name]
            ratio, choice = plan['cost_ratio'], plan['choice']
            if (plan['id'] != name or plan['fold'] != n or plan['sql_sha256'] != q['sha256']
                    or sorted(plan['order']) != sorted(q['aliases'])
                    or not 0 < ratio < math.inf or (choice == 'same_plan' and ratio != 1)
                    or (choice == 'cost_veto') != (ratio > job.GUARD_RATIO)):
                raise ValueError(f'Invalid decision for {name}')
    rows = []
    for (name, arms), trial in zip(study.schedule(data['plans']), data['trials'], strict=True):
        if name != trial['id'] or arms != [r['arm'] for r in trial['runs']]:
            raise ValueError(f'Unexpected trial schedule for {name}')
        result, pg, policy = score(trial['runs'])
        rows.append(dict(**data['plans'][name], result=result, pg=pg, policy=policy))
    return rows


def comparison(label, rows):
    s = stats(rows)
    if s is None:
        return f'| {label} | 0 | — | — | — | — | — | — |'
    pairs = [dict(id=r['id'], postgres=dict(client_ms=r['pg']), optimized=dict(client_ms=r['policy']))
             for r in rows if r['result'] in ('shared', 'matched')]
    low, high = baseline.bootstrap(pairs)
    outcomes = ' / '.join(map(str, s['changed_outcomes']))
    return (f"| {label} | {s['n']} | {s['pg']/1000:.2f} | {s['policy']/1000:.2f} | "
            f"{s['delta_pct']:+.2f}% | {s['gm']:.3f}× | {low:.3f}–{high:.3f}× | {outcomes} |")


def render(data, rows):
    proposed, admitted = order_changes(data)
    choices = Counter(r['choice'] for r in rows)
    counts = Counter(r['result'] for r in rows)
    changed = [r for r in rows if r['choice'] == 'ppo']
    outcomes = stats(changed)
    timeouts = [r['id'] for r, t in zip(rows, data['trials']) if any(a['status'] == 'timeout' for a in t['runs'])]
    lines = [
        '# Experiment 1 · PPO on held-out JOB templates',
        '',
        f"Five models proposed orders for **{len(rows)} queries across 33 templates**. Each model saw "
        'only other templates during JOB training. Every decision was fixed before timing began.',
        '',
        f"The offline cost check admitted **{choices['ppo']}** changes, rejected {choices['cost_veto']} "
        f"on cost and found {choices['same_plan']} unchanged plans. Of the admitted changes, "
        f"{counts['matched']} had four complete reads with matching output. "
        f"Another {counts['shared']} queries completed one shared PostgreSQL read.",
        '',
        f"**{counts['different']} output mismatches.** "
        + (f"{len(timeouts)} queries had at least one timeout ({', '.join(timeouts)})."
           if timeouts else 'No queries timed out.'),
        '',
        '### What did the training update change?',
        '',
        f"Compared with the pre-JOB B2 policy on identical features, training changed {proposed} "
        f"of {len(rows)} proposed orders. Of the {len(changed)} admitted proposals, {admitted} "
        'differed from B2. This post-run check compares orders only. It cannot isolate the latency '
        'benefit of the training update.',
        '',
        '## Paired read latency',
        '',
        '| Scope | Queries | PG total s | Policy total s | Change in time | Geometric mean | 95% interval | Changed only, faster / similar / slower |',
        '|---|---:|---:|---:|---:|---:|---:|---:|',
        comparison('Policy including shared defaults', rows),
        comparison('Changed plans only', changed),
        '',
        'A positive change means more time. Ratios divide PostgreSQL by policy time. Above 1× favors the policy. Totals sum one median '
        'per query. Faster and slower require more than a 5% difference. Shared defaults add the same '
        'measured time to both totals and count as neither wins nor comparisons of separate results.',
        '',
    ]
    if outcomes:
        consistent = [t['id'] for t in data['trials'] if won_both_rounds(t['runs'])]
        ratios = {'postgres': [], 'ppo': []}
        for row, trial in zip(rows, data['trials']):
            if row['result'] == 'matched':
                for i in (0, 2):
                    pair = trial['runs'][i:i+2]
                    times = {r['arm']: r['ms'] for r in pair}
                    ratios[pair[0]['arm']].append(times['postgres'] / times['ppo'])
        lines += [
            f"On the same {outcomes['n']} complete changed queries, the geometric mean was "
            f"{geometric_mean(ratios['postgres']):.3f}× with PostgreSQL first and "
            f"{geometric_mean(ratios['ppo']):.3f}× with PPO first. Cache state can affect both.",
            '',
            f"More than 5% faster in both orders — {', '.join(consistent) or 'none'}.",
            '',
        ]
    lines += [
        '## Split audit',
        '',
        '| Fold | Held-out templates | Train IDs | Usable rewards | Nonzero rewards | Test IDs | Changed | Matched changes |',
        '|---|---|---:|---:|---:|---:|---:|---:|',
    ]
    for f in data['folds']:
        templates = ', '.join(map(str, sorted({int(i[:-1]) for i in f['test_ids']})))
        subset = [r for r in changed if r['fold'] == f['fold']]
        matched = sum(r['result'] == 'matched' for r in subset)
        lines.append(f"| {f['fold']} | {templates} | {len(f['training_ids'])} | {len(f['experience_ids'])} "
                     f"| {f['nonzero_rewards']} | {len(f['test_ids'])} | {len(subset)} | {matched} |")
    lines += [
        '',
        '## Interpretation',
        '',
        '- This isolates the offline PPO proposal plus its original 1.24 cost cutoff. The live measured '
        'guard requires an exact profile and keeps PostgreSQL on a cold query. Search and cardinality '
        'profiles were excluded. This experiment cannot establish a cold-start service speedup.',
        '- These are fresh measurements on the same IMDb database. Templates were unseen by the model '
        'that predicted them. The research team had already studied JOB. This is grouped cross-validation '
        'on a known benchmark, with no independent test of transfer to another database.',
        '- Each changed query ran in both orders. Time covers the local PostgreSQL driver from execute '
        'through fetching the single aggregate row. It excludes feature extraction, inference, the two '
        'planning probes, the HTTP stack and output hashing. Do not combine with the live benchmark.',
        '- A 50-second timeout or changed output excludes the entire query from ratios and totals. '
        'A timeout has no assigned elapsed time. The 95% descriptive interval resamples complete '
        'templates 10,000 times. It does not cover model retraining or all sources of runtime variation.',
        '',
        '[Reproduction instructions](../README.md#experiment-1-held-out-job-templates) · '
        '[Decisions and raw timings](job_unseen.json)',
        '',
        '## Individual decisions',
        '',
        'A dash denotes an unavailable median or a shared default with no second read. '
        'The cost ratio is the estimate for the proposed plan divided by the default estimate.',
        '',
        '| JOB | Fold | Decision | Order vs B2 | Cost ratio | PG ms | PPO ms | Result |',
        '|---|---:|---|---|---:|---:|---:|---|',
    ]
    for row in sorted(rows, key=lambda r: (int(r['id'][:-1]), r['id'])):
        pg = '—' if row['pg'] is None else f"{row['pg']:.1f}"
        ppo = '—' if row['policy'] is None or row['choice'] != 'ppo' else f"{row['policy']:.1f}"
        change = 'same' if row['order'] == data['initial_orders'][row['id']] else 'changed'
        lines.append(f"| {row['id']} | {row['fold']} | {row['choice']} | {change} | {row['cost_ratio']:.3f} "
                     f"| {pg} | {ppo} | {row['result']} |")
    return '\n'.join(lines) + '\n'


def publish(source, destination, refit=False):
    data = json.loads(source.read_text(encoding='utf8'))
    rows = validate(data, refit)
    report = render(data, rows)
    destination.mkdir(exist_ok=True, parents=True)
    (destination / 'job_unseen.json').write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf8')
    (destination / 'job_unseen_report.md').write_text(report, encoding='utf8')
    print('\n'.join(report.splitlines()[:13]))
    return all(row['result'] != 'different' for row in rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    parser.add_argument('--refit', action='store_true', help='Rebuild each model and compare its weights')
    args = parser.parse_args()
    raise SystemExit(0 if publish(args.source, args.destination, args.refit) else 1)
