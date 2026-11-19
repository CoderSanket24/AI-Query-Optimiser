# EXPLAIN ANALYZE plan diagnostics

Session settings match `run_eval.py`: JIT off, synchronized scans off, and `max_parallel_workers_per_gather=0`. Each plan was executed once using `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)`.

## T03-1

Parameters: `(1980, 1)`; policy order: `mc t`; fastest measured order: `mc t` (raw median 374.971 ms).

### unhinted

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on movie_companies mc`, `Seq Scan on title t`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 7730 | 9189.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1260383 | 1274246.00 | 1 | — |
| `Hash` | 15714 | 14779.00 | 1 | 1 |
| `Seq Scan on title t` | 15714 | 14779.00 | 1 | — |

SQL:

```sql
SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1980 AND mc.company_type_id=1
```

EXPLAIN output:

```text
Aggregate  (cost=122997.18..122997.19 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=14480 read=40352
  ->  Hash Join  (cost=68231.24..122977.86 rows=7730 width=17) (actual rows=9189.00 loops=1)
        Hash Cond: (mc.movie_id = t.id)
        Buffers: shared hit=14480 read=40352
        ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1260383 width=4) (actual rows=1274246.00 loops=1)
              Filter: (company_type_id = 1)
              Rows Removed by Filter: 1334883
              Buffers: shared hit=9512 read=9312
        ->  Hash  (cost=68034.81..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
              Buckets: 16384  Batches: 1  Memory Usage: 927kB
              Buffers: shared hit=4968 read=31040
              ->  Seq Scan on title t  (cost=0.00..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
                    Filter: (production_year = 1980)
                    Rows Removed by Filter: 2513533
                    Buffers: shared hit=4968 read=31040
Planning:
  Buffers: shared hit=75
Planning Time: 0.534 ms
Execution Time: 421.470 ms
```

### policy — `mc t`

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on movie_companies mc`, `Seq Scan on title t`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 7730 | 9189.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1260383 | 1274246.00 | 1 | — |
| `Hash` | 15714 | 14779.00 | 1 | 1 |
| `Seq Scan on title t` | 15714 | 14779.00 | 1 | — |

SQL:

```sql
/*+ Leading((mc t)) */ SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1980 AND mc.company_type_id=1
```

EXPLAIN output:

```text
Aggregate  (cost=122997.18..122997.19 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=14668 read=40164
  ->  Hash Join  (cost=68231.24..122977.86 rows=7730 width=17) (actual rows=9189.00 loops=1)
        Hash Cond: (mc.movie_id = t.id)
        Buffers: shared hit=14668 read=40164
        ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1260383 width=4) (actual rows=1274246.00 loops=1)
              Filter: (company_type_id = 1)
              Rows Removed by Filter: 1334883
              Buffers: shared hit=9606 read=9218
        ->  Hash  (cost=68034.81..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
              Buckets: 16384  Batches: 1  Memory Usage: 927kB
              Buffers: shared hit=5062 read=30946
              ->  Seq Scan on title t  (cost=0.00..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
                    Filter: (production_year = 1980)
                    Rows Removed by Filter: 2513533
                    Buffers: shared hit=5062 read=30946
Planning:
  Buffers: shared hit=8
Planning Time: 0.516 ms
Execution Time: 324.987 ms
```

### fastest_measured — `mc t`

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on movie_companies mc`, `Seq Scan on title t`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 7730 | 9189.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1260383 | 1274246.00 | 1 | — |
| `Hash` | 15714 | 14779.00 | 1 | 1 |
| `Seq Scan on title t` | 15714 | 14779.00 | 1 | — |

SQL:

```sql
/*+ Leading((mc t)) */ SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1980 AND mc.company_type_id=1
```

EXPLAIN output:

```text
Aggregate  (cost=122997.18..122997.19 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=14856 read=39976
  ->  Hash Join  (cost=68231.24..122977.86 rows=7730 width=17) (actual rows=9189.00 loops=1)
        Hash Cond: (mc.movie_id = t.id)
        Buffers: shared hit=14856 read=39976
        ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1260383 width=4) (actual rows=1274246.00 loops=1)
              Filter: (company_type_id = 1)
              Rows Removed by Filter: 1334883
              Buffers: shared hit=9700 read=9124
        ->  Hash  (cost=68034.81..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
              Buckets: 16384  Batches: 1  Memory Usage: 927kB
              Buffers: shared hit=5156 read=30852
              ->  Seq Scan on title t  (cost=0.00..68034.81 rows=15714 width=21) (actual rows=14779.00 loops=1)
                    Filter: (production_year = 1980)
                    Rows Removed by Filter: 2513533
                    Buffers: shared hit=5156 read=30852
Planning:
  Buffers: shared hit=8
Planning Time: 0.243 ms
Execution Time: 305.731 ms
```

## T03-2

Parameters: `(1985, 2)`; policy order: `mc t`; fastest measured order: `t mc` (raw median 463.834 ms).

### unhinted

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on movie_companies mc`, `Seq Scan on title t`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 9441 | 10641.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1348746 | 1334883.00 | 1 | — |
| `Hash` | 17935 | 18391.00 | 1 | 1 |
| `Seq Scan on title t` | 17935 | 18391.00 | 1 | — |

SQL:

```sql
SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1985 AND mc.company_type_id=2
```

EXPLAIN output:

```text
Aggregate  (cost=123261.18..123261.19 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=15044 read=39788
  ->  Hash Join  (cost=68259.00..123237.58 rows=9441 width=17) (actual rows=10641.00 loops=1)
        Hash Cond: (mc.movie_id = t.id)
        Buffers: shared hit=15044 read=39788
        ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1348746 width=4) (actual rows=1334883.00 loops=1)
              Filter: (company_type_id = 2)
              Rows Removed by Filter: 1274246
              Buffers: shared hit=9794 read=9030
        ->  Hash  (cost=68034.81..68034.81 rows=17935 width=21) (actual rows=18391.00 loops=1)
              Buckets: 32768  Batches: 1  Memory Usage: 1242kB
              Buffers: shared hit=5250 read=30758
              ->  Seq Scan on title t  (cost=0.00..68034.81 rows=17935 width=21) (actual rows=18391.00 loops=1)
                    Filter: (production_year = 1985)
                    Rows Removed by Filter: 2509921
                    Buffers: shared hit=5250 read=30758
Planning:
  Buffers: shared hit=8
Planning Time: 0.160 ms
Execution Time: 1509.256 ms
```

### policy — `mc t`

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on movie_companies mc`, `Seq Scan on title t`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 9441 | 10641.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1348746 | 1334883.00 | 1 | — |
| `Hash` | 17935 | 18391.00 | 1 | 1 |
| `Seq Scan on title t` | 17935 | 18391.00 | 1 | — |

SQL:

```sql
/*+ Leading((mc t)) */ SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1985 AND mc.company_type_id=2
```

EXPLAIN output:

```text
Aggregate  (cost=123261.18..123261.19 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=15232 read=39600
  ->  Hash Join  (cost=68259.00..123237.58 rows=9441 width=17) (actual rows=10641.00 loops=1)
        Hash Cond: (mc.movie_id = t.id)
        Buffers: shared hit=15232 read=39600
        ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1348746 width=4) (actual rows=1334883.00 loops=1)
              Filter: (company_type_id = 2)
              Rows Removed by Filter: 1274246
              Buffers: shared hit=9888 read=8936
        ->  Hash  (cost=68034.81..68034.81 rows=17935 width=21) (actual rows=18391.00 loops=1)
              Buckets: 32768  Batches: 1  Memory Usage: 1242kB
              Buffers: shared hit=5344 read=30664
              ->  Seq Scan on title t  (cost=0.00..68034.81 rows=17935 width=21) (actual rows=18391.00 loops=1)
                    Filter: (production_year = 1985)
                    Rows Removed by Filter: 2509921
                    Buffers: shared hit=5344 read=30664
Planning:
  Buffers: shared hit=8
Planning Time: 0.306 ms
Execution Time: 1457.213 ms
```

### fastest_measured — `t mc`

Plan nodes parsed: 5; join nodes: `Hash Join`; scan nodes: `Seq Scan on title t`, `Seq Scan on movie_companies mc`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 9441 | 10641.00 | 1 | — |
| `Seq Scan on title t` | 17935 | 18391.00 | 1 | — |
| `Hash` | 1348746 | 1334883.00 | 1 | 16 |
| `Seq Scan on movie_companies mc` | 1348746 | 1334883.00 | 1 | — |

SQL:

```sql
/*+ Leading((t mc)) */ SELECT MIN(t.title) FROM title t JOIN movie_companies mc ON t.id=mc.movie_id WHERE t.production_year=1985 AND mc.company_type_id=2
```

EXPLAIN output:

```text
Aggregate  (cost=147357.19..147357.20 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=15420 read=39412, temp read=3771 written=3771
  ->  Hash Join  (cost=73566.44..147333.59 rows=9441 width=17) (actual rows=10641.00 loops=1)
        Hash Cond: (t.id = mc.movie_id)
        Buffers: shared hit=15420 read=39412, temp read=3771 written=3771
        ->  Seq Scan on title t  (cost=0.00..68034.81 rows=17935 width=21) (actual rows=18391.00 loops=1)
              Filter: (production_year = 1985)
              Rows Removed by Filter: 2509921
              Buffers: shared hit=5438 read=30570
        ->  Hash  (cost=51438.11..51438.11 rows=1348746 width=4) (actual rows=1334883.00 loops=1)
              Buckets: 262144  Batches: 16  Memory Usage: 4967kB
              Buffers: shared hit=9982 read=8842, temp written=3660
              ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1348746 width=4) (actual rows=1334883.00 loops=1)
                    Filter: (company_type_id = 2)
                    Rows Removed by Filter: 1274246
                    Buffers: shared hit=9982 read=8842
Planning:
  Buffers: shared hit=8
Planning Time: 0.331 ms
Execution Time: 483.512 ms
```

## T09-4

Parameters: `(2015, 4)`; policy order: `ci t mk k`; fastest measured order: `mk t k ci` (raw median 408.235 ms).

### unhinted

Plan nodes parsed: 10; join nodes: `Hash Join`, `Nested Loop`, `Hash Join`; scan nodes: `Seq Scan on cast_info ci`, `Seq Scan on movie_keyword mk`, `Seq Scan on title t`, `Index Only Scan using keyword_pkey on keyword k`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 2195 | 0.00 | 1 | — |
| `Seq Scan on cast_info ci` | 36203904 | 1.00 | 1 | — |
| `Hash` | 155 | 0.00 | 1 | 1 |
| `Nested Loop` | 155 | 0.00 | 1 | — |
| `Hash Join` | 155 | 0.00 | 1 | — |
| `Seq Scan on movie_keyword mk` | 4523930 | 4523930.00 | 1 | — |
| `Hash` | 88 | 1.00 | 1 | 1 |
| `Seq Scan on title t` | 88 | 1.00 | 1 | — |
| `Index Only Scan using keyword_pkey on keyword k` | 1 | never executed | 0 | — |

SQL:

```sql
SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=2015 AND t.kind_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=951911.69..951911.70 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=5628 read=54862
  ->  Hash Join  (cost=156105.74..951906.20 rows=2195 width=17) (actual rows=0.00 loops=1)
        Hash Cond: (ci.movie_id = t.id)
        Buffers: shared hit=5628 read=54862
        ->  Seq Scan on cast_info ci  (cost=0.00..614759.04 rows=36203904 width=4) (actual rows=1.00 loops=1)
              Buffers: shared hit=2
        ->  Hash  (cost=156103.80..156103.80 rows=155 width=25) (actual rows=0.00 loops=1)
              Buckets: 1024  Batches: 1  Memory Usage: 8kB
              Buffers: shared hit=5626 read=54862
              ->  Nested Loop  (cost=74441.69..156103.80 rows=155 width=25) (actual rows=0.00 loops=1)
                    Buffers: shared hit=5626 read=54862
                    ->  Hash Join  (cost=74441.27..156035.91 rows=155 width=29) (actual rows=0.00 loops=1)
                          Hash Cond: (mk.movie_id = t.id)
                          Buffers: shared hit=5626 read=54862
                          ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=8) (actual rows=4523930.00 loops=1)
                                Buffers: shared hit=94 read=24386
                          ->  Hash  (cost=74440.17..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                Buffers: shared hit=5532 read=30476
                                ->  Seq Scan on title t  (cost=0.00..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                                      Filter: ((production_year = 2015) AND (kind_id = 4))
                                      Rows Removed by Filter: 2528311
                                      Buffers: shared hit=5532 read=30476
                    ->  Index Only Scan using keyword_pkey on keyword k  (cost=0.42..0.44 rows=1 width=4) (never executed)
                          Index Cond: (id = mk.keyword_id)
                          Heap Fetches: 0
                          Index Searches: 0
Planning:
  Buffers: shared hit=96
Planning Time: 0.934 ms
Execution Time: 388.544 ms
```

### policy — `ci t mk k`

Plan nodes parsed: 10; join nodes: `Nested Loop`, `Hash Join`, `Hash Join`; scan nodes: `Seq Scan on cast_info ci`, `Seq Scan on title t`, `Seq Scan on movie_keyword mk`, `Index Only Scan using keyword_pkey on keyword k`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Nested Loop` | 2195 | 0.00 | 1 | — |
| `Hash Join` | 2195 | 0.00 | 1 | — |
| `Hash Join` | 1243 | 3.00 | 1 | — |
| `Seq Scan on cast_info ci` | 36203904 | 36244344.00 | 1 | — |
| `Hash` | 88 | 1.00 | 1 | 1 |
| `Seq Scan on title t` | 88 | 1.00 | 1 | — |
| `Hash` | 4523930 | 4523930.00 | 1 | 32 |
| `Seq Scan on movie_keyword mk` | 4523930 | 4523930.00 | 1 | — |
| `Index Only Scan using keyword_pkey on keyword k` | 1 | never executed | 0 | — |

SQL:

```sql
/*+ Leading((((ci t) mk) k)) */ SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=2015 AND t.kind_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=948731.92..948731.93 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=5816 read=307392, temp read=470 written=14993
  ->  Nested Loop  (cost=218382.12..948726.43 rows=2195 width=17) (actual rows=0.00 loops=1)
        Buffers: shared hit=5816 read=307392, temp read=470 written=14993
        ->  Hash Join  (cost=218381.70..947765.02 rows=2195 width=21) (actual rows=0.00 loops=1)
              Hash Cond: (t.id = mk.movie_id)
              Buffers: shared hit=5816 read=307392, temp read=470 written=14993
              ->  Hash Join  (cost=74441.27..784235.72 rows=1243 width=25) (actual rows=3.00 loops=1)
                    Hash Cond: (ci.movie_id = t.id)
                    Buffers: shared hit=5628 read=283100
                    ->  Seq Scan on cast_info ci  (cost=0.00..614759.04 rows=36203904 width=4) (actual rows=36244344.00 loops=1)
                          Buffers: shared hit=2 read=252718
                    ->  Hash  (cost=74440.17..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                          Buffers: shared hit=5626 read=30382
                          ->  Seq Scan on title t  (cost=0.00..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                                Filter: ((production_year = 2015) AND (kind_id = 4))
                                Rows Removed by Filter: 2528311
                                Buffers: shared hit=5626 read=30382
              ->  Hash  (cost=69719.30..69719.30 rows=4523930 width=8) (actual rows=4523930.00 loops=1)
                    Buckets: 262144  Batches: 32  Memory Usage: 7586kB
                    Buffers: shared hit=188 read=24292, temp written=14961
                    ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=8) (actual rows=4523930.00 loops=1)
                          Buffers: shared hit=188 read=24292
        ->  Index Only Scan using keyword_pkey on keyword k  (cost=0.42..0.44 rows=1 width=4) (never executed)
              Index Cond: (id = mk.keyword_id)
              Heap Fetches: 0
              Index Searches: 0
Planning:
  Buffers: shared hit=24
Planning Time: 0.351 ms
Execution Time: 3812.654 ms
```

### fastest_measured — `mk t k ci`

Plan nodes parsed: 10; join nodes: `Hash Join`, `Nested Loop`, `Hash Join`; scan nodes: `Seq Scan on movie_keyword mk`, `Seq Scan on title t`, `Index Only Scan using keyword_pkey on keyword k`, `Seq Scan on cast_info ci`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Hash Join` | 2195 | 0.00 | 1 | — |
| `Nested Loop` | 155 | 0.00 | 1 | — |
| `Hash Join` | 155 | 0.00 | 1 | — |
| `Seq Scan on movie_keyword mk` | 4523930 | 4523930.00 | 1 | — |
| `Hash` | 88 | 1.00 | 1 | 1 |
| `Seq Scan on title t` | 88 | 1.00 | 1 | — |
| `Index Only Scan using keyword_pkey on keyword k` | 1 | never executed | 0 | — |
| `Hash` | 36203904 | never executed | 0 | — |
| `Seq Scan on cast_info ci` | 36203904 | never executed | 0 | — |

SQL:

```sql
/*+ Leading((((mk t) k) ci)) */ SELECT MIN(t.title) FROM title t JOIN cast_info ci ON t.id=ci.movie_id JOIN movie_keyword mk ON t.id=mk.movie_id JOIN keyword k ON mk.keyword_id=k.id WHERE t.production_year=2015 AND t.kind_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=1506294.97..1506294.98 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=6002 read=54486
  ->  Hash Join  (cost=1283171.54..1506289.49 rows=2195 width=17) (actual rows=0.00 loops=1)
        Hash Cond: (t.id = ci.movie_id)
        Buffers: shared hit=6002 read=54486
        ->  Nested Loop  (cost=74441.69..156103.80 rows=155 width=25) (actual rows=0.00 loops=1)
              Buffers: shared hit=6002 read=54486
              ->  Hash Join  (cost=74441.27..156035.91 rows=155 width=29) (actual rows=0.00 loops=1)
                    Hash Cond: (mk.movie_id = t.id)
                    Buffers: shared hit=6002 read=54486
                    ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=8) (actual rows=4523930.00 loops=1)
                          Buffers: shared hit=282 read=24198
                    ->  Hash  (cost=74440.17..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                          Buffers: shared hit=5720 read=30288
                          ->  Seq Scan on title t  (cost=0.00..74440.17 rows=88 width=21) (actual rows=1.00 loops=1)
                                Filter: ((production_year = 2015) AND (kind_id = 4))
                                Rows Removed by Filter: 2528311
                                Buffers: shared hit=5720 read=30288
              ->  Index Only Scan using keyword_pkey on keyword k  (cost=0.42..0.44 rows=1 width=4) (never executed)
                    Index Cond: (id = mk.keyword_id)
                    Heap Fetches: 0
                    Index Searches: 0
        ->  Hash  (cost=614759.04..614759.04 rows=36203904 width=4) (never executed)
              ->  Seq Scan on cast_info ci  (cost=0.00..614759.04 rows=36203904 width=4) (never executed)
Planning:
  Buffers: shared hit=24
Planning Time: 0.478 ms
Execution Time: 384.667 ms
```

## T14-4

Parameters: `(2015, 4)`; policy order: `mk t mc cn`; fastest measured order: `mc t mk cn` (raw median 114.161 ms).

### unhinted

Plan nodes parsed: 9; join nodes: `Nested Loop`, `Nested Loop`, `Hash Join`; scan nodes: `Seq Scan on movie_keyword mk`, `Seq Scan on movie_companies mc`, `Index Scan using title_pkey on title t`, `Index Scan using company_name_pkey on company_name cn`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Hash Join` | 9 | 0.00 | 1 | — |
| `Seq Scan on movie_keyword mk` | 4523930 | 1.00 | 1 | — |
| `Hash` | 1 | 0.00 | 1 | 1 |
| `Seq Scan on movie_companies mc` | 1 | 0.00 | 1 | — |
| `Index Scan using title_pkey on title t` | 1 | never executed | 0 | — |
| `Index Scan using company_name_pkey on company_name cn` | 1 | never executed | 0 | — |

SQL:

```sql
SELECT MIN(cn.name) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2015 AND mc.company_type_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=138135.10..138135.11 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=9709 read=9118
  ->  Nested Loop  (cost=51438.97..138135.10 rows=1 width=19) (actual rows=0.00 loops=1)
        Buffers: shared hit=9709 read=9118
        ->  Nested Loop  (cost=51438.56..138126.66 rows=1 width=4) (actual rows=0.00 loops=1)
              Buffers: shared hit=9709 read=9118
              ->  Hash Join  (cost=51438.12..138122.25 rows=9 width=12) (actual rows=0.00 loops=1)
                    Hash Cond: (mk.movie_id = mc.movie_id)
                    Buffers: shared hit=9709 read=9118
                    ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=4) (actual rows=1.00 loops=1)
                          Buffers: shared read=3
                    ->  Hash  (cost=51438.11..51438.11 rows=1 width=8) (actual rows=0.00 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 8kB
                          Buffers: shared hit=9709 read=9115
                          ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1 width=8) (actual rows=0.00 loops=1)
                                Filter: (company_type_id = 4)
                                Rows Removed by Filter: 2609129
                                Buffers: shared hit=9709 read=9115
              ->  Index Scan using title_pkey on title t  (cost=0.43..0.49 rows=1 width=4) (never executed)
                    Index Cond: (id = mk.movie_id)
                    Filter: (production_year = 2015)
                    Index Searches: 0
        ->  Index Scan using company_name_pkey on company_name cn  (cost=0.42..8.44 rows=1 width=23) (never executed)
              Index Cond: (id = mc.company_id)
              Index Searches: 0
Planning:
  Buffers: shared hit=52 read=2
Planning Time: 2.018 ms
Execution Time: 113.921 ms
```

### policy — `mk t mc cn`

Plan nodes parsed: 10; join nodes: `Nested Loop`, `Nested Loop`, `Hash Join`; scan nodes: `Seq Scan on movie_keyword mk`, `Seq Scan on title t`, `Seq Scan on movie_companies mc`, `Index Scan using company_name_pkey on company_name cn`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Hash Join` | 3293 | 925.00 | 1 | — |
| `Seq Scan on movie_keyword mk` | 4523930 | 4523930.00 | 1 | — |
| `Hash` | 1865 | 401.00 | 1 | 1 |
| `Seq Scan on title t` | 1865 | 401.00 | 1 | — |
| `Materialize` | 1 | 0.00 | 925 | — |
| `Seq Scan on movie_companies mc` | 1 | 0.00 | 1 | — |
| `Index Scan using company_name_pkey on company_name cn` | 1 | never executed | 0 | — |

SQL:

```sql
/*+ Leading((((mk t) mc) cn)) */ SELECT MIN(cn.name) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2015 AND mc.company_type_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=201148.71..201148.72 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=15800 read=63512
  ->  Nested Loop  (cost=68058.54..201148.71 rows=1 width=19) (actual rows=0.00 loops=1)
        Buffers: shared hit=15800 read=63512
        ->  Nested Loop  (cost=68058.12..201140.27 rows=1 width=4) (actual rows=0.00 loops=1)
              Join Filter: (t.id = mc.movie_id)
              Buffers: shared hit=15800 read=63512
              ->  Hash Join  (cost=68058.12..149652.76 rows=3293 width=8) (actual rows=925.00 loops=1)
                    Hash Cond: (mk.movie_id = t.id)
                    Buffers: shared hit=6175 read=54313
                    ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=4) (actual rows=4523930.00 loops=1)
                          Buffers: shared hit=379 read=24101
                    ->  Hash  (cost=68034.81..68034.81 rows=1865 width=4) (actual rows=401.00 loops=1)
                          Buckets: 2048  Batches: 1  Memory Usage: 31kB
                          Buffers: shared hit=5796 read=30212
                          ->  Seq Scan on title t  (cost=0.00..68034.81 rows=1865 width=4) (actual rows=401.00 loops=1)
                                Filter: (production_year = 2015)
                                Rows Removed by Filter: 2527911
                                Buffers: shared hit=5796 read=30212
              ->  Materialize  (cost=0.00..51438.12 rows=1 width=8) (actual rows=0.00 loops=925)
                    Storage: Memory  Maximum Storage: 17kB
                    Buffers: shared hit=9625 read=9199
                    ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1 width=8) (actual rows=0.00 loops=1)
                          Filter: (company_type_id = 4)
                          Rows Removed by Filter: 2609129
                          Buffers: shared hit=9625 read=9199
        ->  Index Scan using company_name_pkey on company_name cn  (cost=0.42..8.44 rows=1 width=23) (never executed)
              Index Cond: (id = mc.company_id)
              Index Searches: 0
Planning:
  Buffers: shared hit=24
Planning Time: 0.374 ms
Execution Time: 1208.895 ms
```

### fastest_measured — `mc t mk cn`

Plan nodes parsed: 8; join nodes: `Nested Loop`, `Nested Loop`, `Nested Loop`; scan nodes: `Seq Scan on movie_companies mc`, `Index Scan using title_pkey on title t`, `Seq Scan on movie_keyword mk`, `Index Scan using company_name_pkey on company_name cn`.

| Node | Estimated rows | Actual rows | Loops | Hash batches |
|---|---:|---:|---:|---:|
| `Aggregate` | 1 | 1.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Nested Loop` | 1 | 0.00 | 1 | — |
| `Seq Scan on movie_companies mc` | 1 | 0.00 | 1 | — |
| `Index Scan using title_pkey on title t` | 1 | never executed | 0 | — |
| `Seq Scan on movie_keyword mk` | 4523930 | never executed | 0 | — |
| `Index Scan using company_name_pkey on company_name cn` | 1 | never executed | 0 | — |

SQL:

```sql
/*+ Leading((((mc t) mk) cn)) */ SELECT MIN(cn.name) FROM title t JOIN movie_keyword mk ON t.id=mk.movie_id JOIN movie_companies mc ON t.id=mc.movie_id JOIN company_name cn ON mc.company_id=cn.id WHERE t.production_year=2015 AND mc.company_type_id=4
```

EXPLAIN output:

```text
Aggregate  (cost=177723.44..177723.45 rows=1 width=32) (actual rows=1.00 loops=1)
  Buffers: shared hit=9719 read=9105
  ->  Nested Loop  (cost=0.85..177723.43 rows=1 width=19) (actual rows=0.00 loops=1)
        Buffers: shared hit=9719 read=9105
        ->  Nested Loop  (cost=0.43..177715.00 rows=1 width=4) (actual rows=0.00 loops=1)
              Join Filter: (t.id = mk.movie_id)
              Buffers: shared hit=9719 read=9105
              ->  Nested Loop  (cost=0.43..51446.57 rows=1 width=12) (actual rows=0.00 loops=1)
                    Buffers: shared hit=9719 read=9105
                    ->  Seq Scan on movie_companies mc  (cost=0.00..51438.11 rows=1 width=8) (actual rows=0.00 loops=1)
                          Filter: (company_type_id = 4)
                          Rows Removed by Filter: 2609129
                          Buffers: shared hit=9719 read=9105
                    ->  Index Scan using title_pkey on title t  (cost=0.43..8.45 rows=1 width=4) (never executed)
                          Index Cond: (id = mc.movie_id)
                          Filter: (production_year = 2015)
                          Index Searches: 0
              ->  Seq Scan on movie_keyword mk  (cost=0.00..69719.30 rows=4523930 width=4) (never executed)
        ->  Index Scan using company_name_pkey on company_name cn  (cost=0.42..8.44 rows=1 width=23) (never executed)
              Index Cond: (id = mc.company_id)
              Index Searches: 0
Planning:
  Buffers: shared hit=24
Planning Time: 0.642 ms
Execution Time: 130.723 ms
```
