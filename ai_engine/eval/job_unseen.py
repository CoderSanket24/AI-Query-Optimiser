"""Five-fold JOB transfer test. Never load a fitted JOB checkpoint or plan profile."""
import argparse
import csv
import hashlib
import json
import math
import random
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
import torch
from sklearn.model_selection import GroupKFold

import job_ranking
import workload

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent import project_checkpoint_14_to_12 as projection
from benchmarks.job import job_pipeline as job

SEED = 1331
ARCHIVE = job.RESULTS_DIR / 'job_initial.csv'
# Freeze pre-JOB inputs. A post-JOB checkpoint or updated reward file is not interchangeable.
INPUTS = {
    projection.SOURCE: 'b74b1cceffec3c665720c1e1e4554756497c66e113c2c0a894448c8b7be696d9',
    job.BOOTSTRAP: '59ba485ef4e8f551d4c77ee63a70cfa1f47722dacf4d19cb00a1f907a54c0e97',
    ARCHIVE: '03553595a4934e9abc20973d056549781917cc6b49418f54d413920a0da0bc1a',
}


def folds(queries):
    ids = sorted(queries)
    groups = [job_ranking.structure(i) for i in ids]
    if len(ids) != 113 or set(groups) != set(range(1, 34)):
        raise ValueError('Expected 113 variants of 33 JOB templates')
    return [({ids[i] for i in train}, {ids[i] for i in test})
            for train, test in GroupKFold(5).split(ids, groups=groups)]


def verify_sources(queries):
    for path, expected in INPUTS.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Input changed: {path.name}')
    original = torch.load(projection.SOURCE, weights_only=True, map_location='cpu')
    projected = projection.project_state_dict(original['model_state_dict'])
    model, _ = job.load_model(job.BOOTSTRAP)
    if not all(torch.equal(t, projected[k]) for k, t in model.state_dict().items()):
        raise ValueError('Expected the pre-JOB B2 projection')
    previous = {tuple(sorted(workload.ALIAS_TO_TABLE[a] for a in t['tables']))
                for t in workload.get_templates(extra_unseen=True)}
    relations = {}
    for name, q in queries.items():
        tables = tuple(sorted(ref['real_name'] for ref in q['refs']))
        if tables in previous or relations.setdefault(tables, name[:-1]) != name[:-1]:
            raise ValueError(f'Repeated table combination for {name}')


def fit(train, queries, records):
    expected = {k: queries[k]['sha256'] for k in train}
    examples = job.training_examples(records, expected)
    model, trainer = job.load_model(job.BOOTSTRAP)
    # Action probabilities in the archived experience must refer to this initial policy.
    with torch.no_grad():
        for name, e in examples.items():
            q = queries[name]
            if (e['aliases'] != q['aliases'] or sorted(e['chosen_order']) != sorted(q['aliases'])
                    or e['join_conditions'] != [f'{a},{b}' for a, b in q['edges']]):
                raise ValueError(f'Incorrect graph or action for {name}')
            prob = trainer.sequence_log_prob(e['state_tensor'], e['aliases'], e['chosen_order'],
                                             e['join_conditions']).item()
            if not math.isclose(prob, e['log_prob_old'], abs_tol=1e-4):
                raise ValueError(f'Wrong behavior policy for {name}')
    metrics = trainer.train_batch(list(examples.values()))
    weights = b''.join(t.numpy().tobytes() for t in model.state_dict().values())
    info = dict(training_ids=sorted(train), experience_ids=sorted(examples),
                nonzero_rewards=sum(e['reward'] != 0 for e in examples.values()),
                epochs=metrics['ppo_epochs'], weights_sha256=hashlib.sha256(weights).hexdigest())
    return trainer, info


def prepare(conn, queries, initial_orders=None):
    verify_sources(queries)
    with ARCHIVE.open(encoding='utf8', newline='') as f:
        records = list(csv.DictReader(f))
    job.assert_schema(conn, list(queries.values()))
    tables = sorted({ref['real_name'] for q in queries.values() for ref in q['refs']})
    stats = job.fetch_catalog_stats(conn, tables)
    if initial_orders is not None:
        _, initial = job.load_model(job.BOOTSTRAP)
    manifest, plans = [], {}
    for n, (train, test) in enumerate(folds(queries), 1):
        trainer, info = fit(train, queries, [r for r in records if r['query_id'] in train])
        manifest.append(dict(fold=n, test_ids=sorted(test), **info))
        for name in sorted(test):
            q = queries[name]
            state, _ = job.build_query_state(conn, q, stats)
            edges = [f'{a},{b}' for a, b in q['edges']]
            order, _ = trainer.greedy_action(state, q['aliases'], edges)
            if initial_orders is not None:
                initial_orders[name], _ = initial.greedy_action(state, q['aliases'], edges)
            candidate = job.hinted_sql(q['sql'], order)
            _, ratio, _, veto, same = job._plan_and_guard(conn, q['sql'], candidate)
            if not 0 < ratio < math.inf:
                raise ValueError(f'Invalid planner estimates for {name}')
            choice = 'same_plan' if same else 'cost_veto' if veto else 'ppo'
            plans[name] = dict(id=name, fold=n, sql_sha256=q['sha256'], order=order,
                               cost_ratio=ratio, choice=choice)
        print(f"Fold {n}: {len(info['experience_ids'])} experiences, {len(test)} held out", flush=True)
    return manifest, plans


def sequence(choice, ppo_first):
    if choice in ('same_plan', 'cost_veto'):
        return ['postgres']
    if choice != 'ppo':
        raise ValueError('Unknown decision')
    pair = ['ppo', 'postgres'] if ppo_first else ['postgres', 'ppo']
    return pair + pair[::-1]


def output_digest(columns, rows):
    return hashlib.sha256(json.dumps([columns, rows], ensure_ascii=True).encode()).hexdigest()


def read(cur, sql):
    start = time.perf_counter()
    try:
        cur.execute(sql)
        rows = cur.fetchall()
    except psycopg2.errors.QueryCanceled as err:
        if 'statement timeout' not in str(err):
            raise
        return dict(status='timeout')
    ms = (time.perf_counter() - start) * 1000
    if len(rows) != 1:
        raise ValueError('Expected a single JOB aggregate')
    columns = [(col.name, col.type_code) for col in cur.description]
    return dict(status='ok', ms=round(ms, 3), output=output_digest(columns, rows))


def schedule(plans):
    ids = sorted(plans)
    random.Random(SEED).shuffle(ids)
    changed = 0
    for name in ids:
        choice = plans[name]['choice']
        yield name, sequence(choice, bool(changed % 2))
        changed += choice == 'ppo'


def now():
    return datetime.now(timezone.utc).isoformat()


def check_replay(data, manifest, plans):
    if data['folds'] != manifest or data['plans'] != plans:
        raise ValueError('Fold weights, proposed orders or plan decisions changed since the run')


def audit(path):
    """Replay planning after the benchmark, keeping the original measurements immutable."""
    data = json.loads((path / 'unseen.json').read_text(encoding='utf8'))
    decisions = json.loads((path / 'decisions.json').read_text(encoding='utf8'))
    check_replay(data, decisions['folds'], decisions['plans'])
    with (path / 'trials.jsonl').open(encoding='utf8') as log:
        if data['trials'] != [json.loads(line) for line in log]:
            raise ValueError('Mismatch with incremental timing log')
    initial_orders = {}
    queries = {q['query_id']: q for q in job.load_workload()}
    with closing(job_ranking.connect()) as conn:
        manifest, plans = prepare(conn, queries, initial_orders)
    check_replay(data, manifest, plans)
    data['initial_orders'] = initial_orders
    with (path / 'audited.json').open('x', encoding='utf8') as out:
        json.dump(data, out, allow_nan=False)
    print('Verified all five fits, 113 decisions and the measurement log.')


def run(path):
    if path.exists():
        raise FileExistsError('Choose a new directory for each run')
    path.mkdir(parents=True)
    queries = {q['query_id']: q for q in job.load_workload()}
    with closing(job_ranking.connect()) as conn, conn.cursor() as cur:
        cur.execute("""SELECT current_setting('server_version'), extversion,
                       current_setting('statement_timeout'), current_setting('jit'),
                       current_setting('max_parallel_workers_per_gather'), current_setting('geqo_threshold')
                       FROM pg_extension WHERE extname='pg_hint_plan'""")
        server = dict(zip(('postgres', 'pg_hint_plan', 'timeout', 'jit', 'parallel', 'geqo'), cur.fetchone()))
        manifest, plans = prepare(conn, queries)
        # All predictions and decisions are fixed before observing the first test latency.
        data = dict(seed=SEED, server=server, torch=str(torch.__version__), guard=job.GUARD_RATIO,
                    sources={p.name: h for p, h in INPUTS.items()}, folds=manifest, plans=plans)
        (path / 'decisions.json').write_text(json.dumps(data, indent=2), encoding='utf8')
        print('Changed plans:', sum(p['choice'] == 'ppo' for p in plans.values()), flush=True)
        data.update(started=now(), trials=[])
        with (path / 'trials.jsonl').open('x', encoding='utf8') as log:
            for i, (name, arms) in enumerate(schedule(plans), 1):
                sql = queries[name]['sql']
                options = {'postgres': sql, 'ppo': job.hinted_sql(sql, plans[name]['order'])}
                runs = [dict(arm=arm, **read(cur, options[arm])) for arm in arms]
                trial = dict(id=name, runs=runs)
                data['trials'].append(trial)
                print(json.dumps(trial), file=log, flush=True)
                print(i, name, plans[name]['choice'], [r.get('ms') for r in runs], flush=True)
        data['finished'] = now()
        (path / 'unseen.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Private run directory outside the repository')
    parser.add_argument('--audit', action='store_true', help='Rebuild and verify an existing run without retiming')
    args = parser.parse_args()
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    if args.audit:
        audit(args.output)
    else:
        run(args.output)
