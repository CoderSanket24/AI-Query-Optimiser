import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import job_final as job
import job_final_report as base
from test_job_final import example


class RoundTests(unittest.TestCase):
    def test_four_rounds_reverse_every_pair_without_changing_the_original_schedule(self):
        original = list(job.workload())
        self.assertEqual(57, sum(m == 'postgres' for _, _, m in original))
        for number, first in enumerate(('postgres', 'optimized', 'postgres', 'optimized'), 1):
            cases = list(job.workload(number))
            self.assertEqual([(i, sql, first) for i, sql, _ in original], cases)
        for number in (0, 5):
            with self.assertRaises(ValueError):
                list(job.workload(number))

    def test_capture_round_keeps_missing_results_and_checks_recorded_order(self):
        reads = []

        def read(url, sql, mode):
            reads.append((sql, mode))
            if sql != job.WARMUP and mode == 'postgres':
                return {'status': 'timeout'}
            return dict(status='ok', output='b' * 64, rows=1, source='postgres', method='postgres',
                        reason='unprofiled', applied=False, suspended=False, client_ms=5,
                        handler_ms=4, jdbc_ms=3, execute_ms=2, fetch_ms=1,
                        wait_ms=0, selection_ms=.5, feedback_ms=.1)

        with tempfile.TemporaryDirectory() as folder, patch.object(job, 'request', side_effect=read):
            path = Path(folder) / 'round.json'
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertFalse(job.run(path, 5173, round_number=2))
            raw = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(2, raw['round'])
            self.assertEqual(113, len(raw['pairs']))
            self.assertEqual(['optimized', 'postgres'] * 113, [m for _, m in reads[2:]])
            self.assertTrue(all(p['result'] == 'incomplete' for p in raw['pairs']))
            base.validate(raw, round_number=2)
            with self.assertRaises(ValueError):
                base.validate(raw, round_number=1)
            raw['pairs'][0]['first'] = 'postgres'
            with self.assertRaises(ValueError):
                base.validate(raw, round_number=2)
            with self.assertRaises(FileExistsError):
                job.run(path, 5173, round_number=2)


class RepeatedAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        profiles = job.PROFILES.read_text(encoding='utf8')
        cls.rounds = []
        for n in range(1, 5):
            pairs = []
            for name, sql, first in job.workload(n):
                p = example(name, 100, 80 if n % 2 else 110)
                pairs.append(dict(p, first=first, sql_sha256=job.digest(sql)))
            cls.rounds.append(dict(round=n, seed=1331, pairs=pairs, warmup_output='a' * 64,
                                   started_utc=f'2026-12-01T0{n}:00:00+00:00',
                                   finished_utc=f'2026-12-01T0{n}:10:00+00:00',
                                   checkpoint=json.loads(profiles)['checkpoint'],
                                   profiles_sha256=job.digest(profiles)))

    def test_rejects_duplicate_or_partial_rounds_and_different_initial_state(self):
        import job_repeat_report as report
        for failure in ('missing', 'duplicate', 'partial', 'clock', 'warmup', 'checkpoint', 'order'):
            runs = copy.deepcopy(self.rounds)
            if failure == 'missing':
                runs.pop()
            elif failure == 'duplicate':
                runs[2] = runs[0]
            elif failure == 'partial':
                runs[3]['pairs'].pop()
            elif failure == 'clock':
                runs[1]['started_utc'] = runs[0]['started_utc']
            elif failure == 'order':
                runs[2]['pairs'][2]['first'] = 'optimized'
            else:
                runs[3]['warmup_output' if failure == 'warmup' else 'checkpoint'] = 'f' * 64
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                report.analyze(runs)

    def test_balanced_population_excludes_timeout_even_if_other_rounds_won(self):
        import job_repeat_report as report
        runs = copy.deepcopy(self.rounds)
        pair = runs[0]['pairs'][0]
        pair['result'] = 'incomplete'
        pair['postgres'] = dict(status='timeout')
        analysis = report.analyze(runs)
        self.assertEqual(112, len(analysis['common']))
        self.assertNotIn(pair['id'], analysis['common'])
        self.assertEqual(448, analysis['pooled']['n'])
        self.assertAlmostEqual(-5, report.delta(analysis['pooled']))
        self.assertEqual(110, analysis['pooled']['optimized']['p95_ms'])
        self.assertEqual([0, 112, 0], analysis['outcomes'])

    def test_output_drift_between_rounds_is_detected_even_if_each_pair_matches(self):
        import job_repeat_report as report
        runs = copy.deepcopy(self.rounds)
        pair = runs[3]['pairs'][1]
        for mode in base.MODES:
            pair[mode]['output'] = 'b' * 64
        result = report.analyze(runs)
        self.assertEqual([pair['id']], result['different'])
        self.assertNotIn(pair['id'], result['common'])

    def test_template_resampling_keeps_all_rounds_of_each_variant_together(self):
        import job_repeat_report as report
        pairs = [example('1a', 100, 50), example('1a', 100, 150), example('1b', 100, 100)]
        self.assertEqual((0.0, 0.0), report.time_interval(pairs))
        pairs.append(example('2a', 100, 50))
        self.assertEqual((-50.0, 0.0), report.time_interval(pairs))

    def test_fallback_timings_are_distinct_from_changed_plan_wins(self):
        import job_repeat_report as report
        runs = copy.deepcopy(self.rounds)
        for run in runs:
            p = run['pairs'][0]
            p['optimized'] = example('1a', 100, 50, applied=False)['optimized']
        result = report.analyze(runs)
        self.assertEqual([1, 112, 0], result['outcomes'])
        self.assertEqual([0, 112, 0], result['alternative_outcomes'])
        self.assertEqual('Default', result['common'][p['id']]['plan'])

    def test_replay_preserves_every_pair_and_reports_order_and_timeout(self):
        import job_repeat_report as report
        runs = copy.deepcopy(self.rounds)
        p = runs[1]['pairs'][0]
        p.update(postgres=dict(status='timeout'), result='incomplete')
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            source = Path(folder)
            for run in runs:
                (source / f"round-{run['round']}.json").write_text(json.dumps(run), encoding='utf8')
            report.publish(source, source / "a")
            data = source / "a/job_repeat.json"
            self.assertEqual(runs, json.loads(data.read_text(encoding='utf8')))
            report.publish(data, source / "b")
            markdown = (source / 'a/job_repeat_report.md').read_text(encoding='utf8')
            self.assertEqual(markdown, (source / 'b/job_repeat_report.md').read_text(encoding='utf8'))
            for value in ('112 of 113', '-20.00%', '+10.00%', '1/452', 'PG timeout', p['id']):
                self.assertIn(value, markdown)

    def test_error_cannot_be_silently_excluded_as_timeout(self):
        import job_repeat_report as report
        runs = copy.deepcopy(self.rounds)
        runs[1]['pairs'][0].update(postgres=dict(status='http_500'), result='incomplete')
        with self.assertRaises(ValueError):
            report.analyze(runs)

    def test_original_comparison_requires_same_outputs_for_same_ids(self):
        import job_repeat_report as report
        a = example('1a', 100, 50)
        b = example('2a', 100, 150)
        c = example('3a', 100, 50)
        for mode in base.MODES:
            c[mode]['output'] = 'c' * 64
        old = [a, b, c]
        new = [example('1a', 100, 110), example('3a', 100, 50)] * 4
        result = report.compare_original(old, new)
        self.assertIn('1 shared', result)
        self.assertIn('-50.00%', result)
        self.assertIn('+10.00%', result)

    def test_archived_measurements_rebuild_report_and_flag_recurrent_regressions(self):
        import job_repeat_report as report
        results = job.HERE / 'results'
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            report.publish(results / 'job_repeat.json', Path(folder))
            text = (Path(folder) / 'job_repeat_report.md').read_text(encoding='utf8')
            self.assertIn('| PPO | 4 | 4 / 0 / 0 | 4 |', text)
            self.assertIn('14b, 17a', text)
            self.assertIn('19d (3/4)', text)
            for file in ('job_repeat.json', 'job_repeat_report.md'):
                self.assertEqual((results / file).read_text(encoding='utf8'),
                                 (Path(folder) / file).read_text(encoding='utf8'))
