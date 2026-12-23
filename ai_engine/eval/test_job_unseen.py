import csv
import copy
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.job import job_pipeline as job


class UnseenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queries = {q['query_id']: q for q in job.load_workload()}
        with (job.RESULTS_DIR / 'job_initial.csv').open(newline='', encoding='utf8') as f:
            cls.rows = list(csv.DictReader(f))

    def test_split_excludes_sibling_variants_and_covers_every_query_once(self):
        import job_unseen as study
        folds = study.folds(self.queries)
        self.assertEqual(5, len(folds))
        tested = []
        for train, test in folds:
            self.assertEqual(set(self.queries), train | test)
            self.assertFalse({i[:-1] for i in train} & {i[:-1] for i in test})
            self.assertTrue(train and test)
            tested += list(test)
        self.assertCountEqual(self.queries, tested)

    def test_training_rejects_even_one_out_of_fold_measurement(self):
        allowed = {k: q['sha256'] for k, q in self.queries.items() if k[:-1] != '1'}
        with self.assertRaises(ValueError):
            job.training_examples(self.rows, allowed)
        train = [r for r in self.rows if r['query_id'] in allowed]
        examples = job.training_examples(train, allowed)
        self.assertFalse(set(examples) & {'1a', '1b', '1c', '1d'})
        self.assertIn('2a', examples)
        with self.assertRaisesRegex(RuntimeError, 'policy-sample'):
            job.training_examples([r for r in train if r['query_id'] != '2a'], allowed)

    def test_full_archive_keeps_original_training_population(self):
        examples = job.training_examples(self.rows, {k: q['sha256'] for k, q in self.queries.items()})
        self.assertEqual(83, len(examples))
        self.assertTrue(all(math.isfinite(e['reward']) and abs(e['reward']) <= 3 for e in examples.values()))

    def test_each_changed_plan_runs_both_orders_and_fallback_is_one_real_read(self):
        import job_unseen as study
        self.assertEqual(['postgres'], study.sequence('cost_veto', False))
        self.assertEqual(['postgres'], study.sequence('same_plan', True))
        self.assertEqual(['postgres', 'ppo', 'ppo', 'postgres'], study.sequence('ppo', False))
        self.assertEqual(['ppo', 'postgres', 'postgres', 'ppo'], study.sequence('ppo', True))

    def test_digest_includes_column_types_and_values(self):
        import job_unseen as study
        original = study.output_digest([('title', 25)], [('x',)])
        self.assertNotEqual(original, study.output_digest([('title', 25)], [(None,)]))
        self.assertNotEqual(original, study.output_digest([('title', 1043)], [('x',)]))
        self.assertNotEqual(original, study.output_digest([('name', 25)], [('x',)]))

    def test_initial_policy_changes_are_separate_from_cost_gate_changes(self):
        import job_unseen_report as report
        data = dict(initial_orders={'1a': ['a', 'b'], '2a': ['x', 'y'], '3a': ['t', 'm']},
                    plans={'1a': dict(choice='ppo', order=['a', 'b']),
                           '2a': dict(choice='cost_veto', order=['y', 'x']),
                           '3a': dict(choice='ppo', order=['m', 't'])})
        self.assertEqual((2, 1), report.order_changes(data))
        data['initial_orders']['2a'] = ['x', 'x']
        with self.assertRaises(ValueError):
            report.order_changes(data)

    def test_decision_audit_rejects_changed_order_or_different_model(self):
        import job_unseen as study
        old = dict(folds=[{'weights_sha256': 'abc'}], plans={'1a': {'order': ['x', 'y']}})
        with self.assertRaises(ValueError):
            study.check_replay(old, old['folds'], {'1a': {'order': ['y', 'x']}})
        with self.assertRaises(ValueError):
            study.check_replay(old, [{'weights_sha256': 'xyz'}], old['plans'])


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.runs = [dict(arm=arm, status='ok', output='a' * 64, ms=ms)
                     for arm, ms in [('postgres', 105), ('ppo', 70), ('ppo', 90), ('postgres', 95)]]

    def test_crossover_scores_one_median_per_query(self):
        import job_unseen_report as report
        self.assertEqual(('matched', 100, 80), report.score(self.runs))
        self.assertEqual(('shared', 105, 105), report.score(self.runs[:1]))
        self.assertEqual(('matched', 100, 80), report.score(self.runs[2:] + self.runs[:2]))

    def test_partial_results_and_different_outputs_never_contribute_speedups(self):
        import job_unseen_report as report
        self.runs[1] = dict(arm='ppo', status='timeout')
        self.assertEqual(('timeout', 100, None), report.score(self.runs))
        self.runs[2]['output'] = 'b' * 64
        self.assertEqual(('different', None, None), report.score(self.runs))
        self.assertEqual(('timeout', None, None), report.score([dict(arm='postgres', status='timeout')]))

    def test_duplicate_arms_and_invalid_times_are_rejected(self):
        import job_unseen_report as report
        for bad in (self.runs[:2], self.runs[:2] * 2,
                    [dict(self.runs[0], ms=float('nan'))], [dict(self.runs[0], output='')]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                report.score(bad)

    def test_shared_read_does_not_count_as_a_ppo_win(self):
        import job_unseen_report as report
        rows = [dict(id='1a', result='matched', pg=100, policy=80),
                dict(id='2a', result='shared', pg=200, policy=200),
                dict(id='3a', result='timeout', pg=300, policy=None)]
        s = report.stats(rows)
        self.assertEqual((2, 300, 280, 1, 0, 0), (s['n'], s['pg'], s['policy'], *s['changed_outcomes']))
        self.assertAlmostEqual(math.sqrt(1.25), s['gm'])
        self.assertAlmostEqual(-100 / 15, s['delta_pct'])
        self.assertIsNone(report.stats(rows[2:]))

    def test_crossover_win_must_hold_in_both_orders(self):
        import job_unseen_report as report
        self.assertTrue(report.won_both_rounds(self.runs))
        self.runs[-1]['ms'] = 80
        self.assertFalse(report.won_both_rounds(self.runs))
        self.assertFalse(report.won_both_rounds(self.runs[:1]))


class PublishedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = Path(__file__).parent / 'results'
        cls.data = json.loads((cls.results / 'job_unseen.json').read_text(encoding='utf8'))

    def test_report_rebuilds_from_published_records(self):
        import job_unseen_report as report
        rows = report.validate(self.data)
        self.assertEqual(113, len(rows))
        self.assertEqual((self.results / 'job_unseen_report.md').read_text(encoding='utf8'),
                         report.render(self.data, rows))

    def test_leakage_missing_read_and_reassigned_query_are_detected(self):
        import job_unseen_report as report
        for change in ('split', 'experience', 'trial', 'query', 'arm'):
            data = copy.deepcopy(self.data)
            fold = data['folds'][0]
            if change == 'split':
                fold['training_ids'].append(fold['test_ids'][0])
            elif change == 'experience':
                fold['experience_ids'].append(fold['test_ids'][0])
            elif change == 'trial':
                data['trials'].pop()
            elif change == 'query':
                data['plans']['1a']['sql_sha256'] = '0' * 64
            else:
                data['trials'][0]['runs'].pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                report.validate(data)
