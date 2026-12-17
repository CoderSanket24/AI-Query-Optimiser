# Join Order Benchmark (JOB) query corpus

Canonical 113 SQL variants from the `viktorleis/job` repository, licensed under the included MIT license. The variants span 33 query structures and differ in their selections.

Source: https://github.com/viktorleis/job
Benchmark paper: Leis et al., “How Good Are Query Optimizers, Really?”, PVLDB 9(3), 2015.

These SQL files are benchmark inputs only. The evaluator must split training and held-out queries by query structure (number prefix) to prevent filter variants of one structure leaking across splits.
