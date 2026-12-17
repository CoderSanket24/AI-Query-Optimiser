"""Collect and evaluate a 12-feature PPO policy on the canonical JOB workload.

All query measurements use PostgreSQL EXPLAIN ANALYZE's Execution Time. The
benchmark executes only the bundled read-only SELECT statements and applies the
same planner-cost veto used by the middleware before running a hinted query.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import random
import re
import statistics
import subprocess
import sys
import queue
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg2

ENGINE_DIR = Path(__file__).resolve().parents[2]
BENCH_DIR = Path(__file__).resolve().parent
QUERIES_DIR = BENCH_DIR / "queries"
RESULTS_DIR = BENCH_DIR / "results"
BOOTSTRAP = ENGINE_DIR / "checkpoints" / "ppo_checkpoint_B2_12f_bootstrap.pt"
sys.path.insert(0, str(ENGINE_DIR))

import torch

from agent.ppo_agent import (
    ExplainableJoinOptimizer,
    PPOTrainer,
    _connected_candidates,
    _parse_join_graph,
)
from vectorizer.schema_vectorizer import (
    FEATURE_NAMES,
    _MAX_ROWS,
    _NEUTRAL_STATS,
    _build_feature_vector,
    _log_norm,
)

GUARD_RATIO = 1.24
STATEMENT_TIMEOUT_MS = int(os.environ.get("JOB_STATEMENT_TIMEOUT_MS", "50000"))
SQL_ALIAS = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]*)\s*\.\s*[A-Za-z_][A-Za-z_0-9]*")
JOIN_EQUALITY = re.compile(
    r"\b([A-Za-z_][A-Za-z_0-9]*)\s*\.\s*[A-Za-z_][A-Za-z_0-9]*\s*="
    r"\s*([A-Za-z_][A-Za-z_0-9]*)\s*\.\s*[A-Za-z_][A-Za-z_0-9]*\b",
    re.IGNORECASE,
)
FROM_ITEM = re.compile(
    r'^\s*(?P<table>(?:[A-Za-z_][A-Za-z_0-9]*\.)?[A-Za-z_][A-Za-z_0-9]*)'
    r'(?:\s+(?:AS\s+)?(?P<alias>[A-Za-z_][A-Za-z_0-9]*))?\s*$',
    re.IGNORECASE,
)
CSV_FIELDS = [
    "query_id", "structure_id", "arm", "repeat", "order", "hint_used",
    "guard_vetoed", "cost_ratio", "execution_ms", "wall_ms", "timeout",
    "error", "baseline_execution_ms", "sample_log_prob", "state_json",
    "aliases_json", "real_names_json", "edges_json", "query_sha256",
]


def _top_level_positions(text: str, keyword: str) -> list[int]:
    """Find keyword positions outside quotes and parenthesized expressions."""
    positions: list[int] = []
    depth = 0
    quote: str | None = None
    i = 0
    upper = text.upper()
    key = keyword.upper()
    while i < len(text):
        char = text[i]
        if quote:
            if char == quote:
                if i + 1 < len(text) and text[i + 1] == quote:
                    i += 2
                    continue
                quote = None
            elif char == "\\" and quote == "'":
                i += 2
                continue
            i += 1
            continue
        if char in ("'", '"'):
            quote = char
            i += 1
            continue
        if char == "(":
            depth += 1
            i += 1
            continue
        if char == ")":
            depth = max(0, depth - 1)
            i += 1
            continue
        end = i + len(key)
        if depth == 0 and upper[i:end] == key and key == ",":
            positions.append(i)
            i = end
            continue
        if depth == 0 and upper[i:end] == key:
            before_ok = i == 0 or not (upper[i - 1].isalnum() or upper[i - 1] == "_")
            after_ok = end == len(text) or not (upper[end].isalnum() or upper[end] == "_")
            if before_ok and after_ok:
                positions.append(i)
                i = end
                continue
        i += 1
    return positions


def _split_top_level(text: str, keyword: str) -> list[str]:
    """Split on a top-level keyword, preserving BETWEEN's required AND."""
    positions = _top_level_positions(text, keyword)
    if not positions:
        return [text.strip()]
    if keyword.upper() != "AND":
        result, start = [], 0
        for position in positions:
            result.append(text[start:position].strip())
            start = position + len(keyword)
        result.append(text[start:].strip())
        return [part for part in result if part]

    result, start = [], 0
    for position in positions:
        prefix = text[start:position]
        between = re.search(r"\bBETWEEN\b(.*)$", prefix, re.IGNORECASE | re.DOTALL)
        if between and not re.search(r"\bAND\b", between.group(1), re.IGNORECASE):
            continue
        result.append(prefix.strip())
        start = position + len(keyword)
    result.append(text[start:].strip())
    return [part for part in result if part]


def _extract_select_clauses(sql: str) -> tuple[str, str]:
    from_positions = _top_level_positions(sql, "FROM")
    if not from_positions:
        raise ValueError("No top-level FROM clause")
    from_start = from_positions[0] + len("FROM")
    where_positions = [p for p in _top_level_positions(sql, "WHERE") if p >= from_start]
    if not where_positions:
        raise ValueError("No top-level WHERE clause")
    where_start = where_positions[0] + len("WHERE")
    from_sql = sql[from_start:where_positions[0]].strip()
    tail = sql[where_start:]
    endings = []
    for keyword in ("GROUP BY", "ORDER BY", "LIMIT", "OFFSET", "FETCH"):
        endings.extend(_top_level_positions(tail, keyword))
    if endings:
        tail = tail[:min(endings)]
    where_sql = tail.strip().rstrip(";").strip()
    return from_sql, where_sql


def parse_job_query(sql: str) -> dict:
    """Parse table aliases, comma-join edges, and alias-local filters in JOB SQL."""
    if not re.match(r"^\s*SELECT\b", sql, re.IGNORECASE):
        raise ValueError("Only SELECT statements are accepted")
    from_sql, where_sql = _extract_select_clauses(sql)
    items = _split_top_level(from_sql, ",")
    refs = []
    for item in items:
        match = FROM_ITEM.fullmatch(item)
        if not match:
            raise ValueError(f"Unsupported JOB FROM item: {item!r}")
        real_name = match.group("table").split(".")[-1]
        alias = match.group("alias") or real_name
        refs.append({"alias": alias, "real_name": real_name})
    aliases = [ref["alias"] for ref in refs]
    if len(set(alias.lower() for alias in aliases)) != len(aliases):
        raise ValueError("Duplicate alias in query")

    known_aliases = {alias.lower() for alias in aliases}
    edges: set[tuple[str, str]] = set()
    for match in JOIN_EQUALITY.finditer(where_sql):
        left, right = match.group(1).lower(), match.group(2).lower()
        if left in known_aliases and right in known_aliases and left != right:
            canonical = {alias.lower(): alias for alias in aliases}
            edges.add((canonical[left], canonical[right]))

    filters: dict[str, list[str]] = {alias: [] for alias in aliases}
    canonical = {alias.lower(): alias for alias in aliases}
    for conjunct in _split_top_level(where_sql, "AND"):
        referenced = {m.group(1).lower() for m in SQL_ALIAS.finditer(conjunct)}
        if len(referenced) == 1:
            only = next(iter(referenced))
            if only in known_aliases:
                filters[canonical[only]].append(conjunct.strip())

    edge_strings = sorted({tuple(sorted(edge, key=str.lower)) for edge in edges})
    if len(aliases) > 1:
        adjacency = _parse_join_graph(aliases, [f"{a},{b}" for a, b in edge_strings])
        seen = set()
        todo = [aliases[0]]
        while todo:
            node = todo.pop()
            if node in seen:
                continue
            seen.add(node)
            todo.extend(adjacency.get(node, set()) - seen)
        if len(seen) != len(aliases):
            raise ValueError(f"Join graph is disconnected ({len(seen)}/{len(aliases)} tables)")

    return {"refs": refs, "aliases": aliases, "edges": edge_strings, "filters": filters}


def load_workload() -> list[dict]:
    workload = []
    for path in sorted(
        QUERIES_DIR.glob("*.sql"),
        key=lambda p: (int(re.match(r"^\d+", p.stem).group(0)), p.stem),
    ):
        sql = path.read_text(encoding="utf-8").strip()
        if sql.count(";") != 1 or not sql.rstrip().endswith(";"):
            raise ValueError(f"Expected one terminating semicolon in {path.name}")
        parsed = parse_job_query(sql)
        workload.append({
            "query_id": path.stem,
            "structure_id": re.match(r"^\d+", path.stem).group(0),
            "sql": sql,
            "sha256": hashlib.sha256(sql.encode("utf-8")).hexdigest(),
            **parsed,
        })
    if len(workload) != 113:
        raise RuntimeError(f"Expected 113 canonical JOB variants; found {len(workload)}")
    return workload


def _db_config() -> dict:
    return {
        "host": os.environ.get("DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT", "5432")),
        "dbname": os.environ.get("DB_NAME", "ai_optimizer"),
        "user": os.environ.get("DB_USERNAME", "postgres"),
        "password": os.environ.get("DB_PASSWORD", "password"),
        "connect_timeout": 5,
    }


class _DockerPsqlCursor:
    def __init__(self, connection):
        self.connection = connection
        self.rows: list[tuple[str, ...]] = []
        self.position = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, sql: str, params=None) -> None:
        if params:
            values = iter(params)

            def sql_literal(value):
                if isinstance(value, (list, tuple)):
                    literals = ", ".join("'" + str(item).replace("'", "''") + "'" for item in value)
                    return f"ARRAY[{literals}]::text[]"
                if value is None:
                    return "NULL"
                if isinstance(value, (int, float)):
                    return str(value)
                return "'" + str(value).replace("'", "''") + "'"

            sql, count = re.subn(r"%s", lambda _match: sql_literal(next(values)), sql)
            if count != len(params):
                raise ValueError("SQL placeholder count did not match psql parameters")

        statement = sql.strip()
        if not statement.endswith(";"):
            statement += ";"
        marker, output_lines = self.connection.request(statement)
        del marker
        self.connection.notices = [line for line in output_lines if line.startswith("NOTICE:")]
        visible = [line for line in output_lines if not line.startswith(("NOTICE:", "WARNING:"))]
        errors = [line for line in visible if line.startswith(("ERROR:", "FATAL:"))]
        if errors:
            raise psycopg2.OperationalError("\n".join(errors))
        if statement.lstrip().upper().startswith("EXPLAIN"):
            raw = "\n".join(visible).strip()
            self.rows = [(raw,)] if raw else []
        else:
            self.rows = [tuple(line.split("|")) for line in visible if line.strip()]
        self.position = 0

    def fetchone(self):
        if self.position >= len(self.rows):
            return None
        row = self.rows[self.position]
        self.position += 1
        return row

    def fetchall(self):
        rows = self.rows[self.position:]
        self.position = len(self.rows)
        return rows


class _DockerPsqlConnection:
    """Run SQL through the container's local socket when host auth is unavailable."""

    def __init__(self, user: str, database: str):
        self.container = os.environ.get("JOB_DB_CONTAINER", "ai_optimizer_db")
        self.user = user
        self.database = database
        self.notices: list[str] = []
        self.autocommit = True
        self.closed = False
        self._sequence = 0
        self._lines: queue.Queue[str | None] = queue.Queue()
        self._process = subprocess.Popen(
            ["docker", "exec", "-i", self.container, "psql", "-X", "-A", "-t",
             "-F", "|", "-U", self.user, "-d", self.database],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace", bufsize=1,
        )
        self._reader = threading.Thread(target=self._read_lines, daemon=True)
        self._reader.start()
        self.request(
            "SET jit TO off; SET synchronize_seqscans TO off; "
            "SET max_parallel_workers_per_gather TO 0; "
            f"SET statement_timeout TO {STATEMENT_TIMEOUT_MS}; "
        )

    def _read_lines(self):
        assert self._process.stdout is not None
        for line in self._process.stdout:
            self._lines.put(line.rstrip("\r\n"))
        self._lines.put(None)

    def request(self, statement: str) -> tuple[str, list[str]]:
        if self.closed or self._process.poll() is not None:
            raise psycopg2.InterfaceError("Docker psql session is closed")
        self._sequence += 1
        marker = f"JOB_PIPELINE_END_{self._sequence}_{os.getpid()}"
        assert self._process.stdin is not None
        self._process.stdin.write(f"{statement}\nSELECT '{marker}';\n")
        self._process.stdin.flush()
        lines = []
        deadline = time.monotonic() + max(30, STATEMENT_TIMEOUT_MS / 1000 + 20)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self.close()
                raise psycopg2.OperationalError("Timed out waiting for the Docker psql session")
            try:
                line = self._lines.get(timeout=remaining)
            except queue.Empty:
                self.close()
                raise psycopg2.OperationalError("Timed out waiting for the Docker psql session")
            if line is None:
                raise psycopg2.OperationalError("Docker psql session exited unexpectedly")
            if line == marker:
                return marker, lines
            lines.append(line)

    def cursor(self):
        if self.closed:
            raise psycopg2.InterfaceError("connection already closed")
        return _DockerPsqlCursor(self)

    def rollback(self):
        # Each psql invocation owns a fresh connection; failed statements cannot
        # leave a later benchmark query in an aborted transaction.
        return None

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self._process.poll() is None:
            try:
                if self._process.stdin is not None:
                    self._process.stdin.write("\\q\n")
                    self._process.stdin.flush()
                self._process.wait(timeout=3)
            except Exception:
                self._process.terminate()


def connect():
    config = _db_config()
    try:
        conn = psycopg2.connect(**config)
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("SET jit TO off")
            cur.execute("SET synchronize_seqscans TO off")
            cur.execute("SET max_parallel_workers_per_gather TO 0")
            cur.execute(f"SET statement_timeout TO {STATEMENT_TIMEOUT_MS}")
        return conn
    except psycopg2.OperationalError:
        container_conn = _DockerPsqlConnection(config["user"], config["dbname"])
        try:
            with container_conn.cursor() as cur:
                cur.execute("SELECT 1")
        except Exception:
            raise
        print("[JOB] Using the container-local PostgreSQL socket; host password auth is unavailable.")
        return container_conn


def assert_schema(conn, workload: list[dict]) -> None:
    required = sorted({ref["real_name"] for item in workload for ref in item["refs"]})
    with conn.cursor() as cur:
        cur.execute("SELECT extname FROM pg_extension WHERE extname = 'pg_hint_plan'")
        if cur.fetchone() is None:
            raise RuntimeError("pg_hint_plan is not installed in this database")
        cur.execute(
            "SELECT relname::text FROM pg_class WHERE relkind IN ('r','p') AND relname::text = ANY(%s)",
            (required,),
        )
        found = {row[0] for row in cur.fetchall()}
    missing = sorted(set(required) - found)
    if missing:
        raise RuntimeError("Database does not contain required JOB tables: " + ", ".join(missing))


def fetch_catalog_stats(conn, table_names: list[str]) -> dict[str, dict]:
    names = sorted(set(table_names))
    stats = {name: dict(_NEUTRAL_STATS) for name in names}
    with conn.cursor() as cur:
        cur.execute(
            "SELECT relname::text, reltuples, relpages FROM pg_class "
            "WHERE relname::text = ANY(%s) AND relkind = 'r' ORDER BY oid",
            (names,),
        )
        for name, rows, pages in cur.fetchall():
            if name in stats and stats[name] == _NEUTRAL_STATS:
                stats[name]["row_count"] = float(rows) if float(rows) > 0 else 1.0
                stats[name]["page_count"] = float(pages) if float(pages) > 0 else 1.0
        cur.execute(
            "SELECT table_name, COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = ANY(%s) GROUP BY table_name",
            (names,),
        )
        for name, count in cur.fetchall():
            stats[name]["col_count"] = float(count) or 1.0
        cur.execute(
            "SELECT tablename, COUNT(*) FROM pg_indexes "
            "WHERE schemaname = 'public' AND tablename = ANY(%s) GROUP BY tablename",
            (names,),
        )
        for name, count in cur.fetchall():
            stats[name]["index_count"] = float(count)
        for constraint_type, field in (("PRIMARY KEY", "has_pk"), ("FOREIGN KEY", "has_fk")):
            cur.execute(
                "SELECT table_name, COUNT(*) FROM information_schema.table_constraints "
                "WHERE table_schema = 'public' AND table_name = ANY(%s) "
                "AND constraint_type = %s GROUP BY table_name",
                (names, constraint_type),
            )
            for name, count in cur.fetchall():
                stats[name][field] = 1.0 if float(count) > 0 else 0.0
        cur.execute(
            "SELECT n, pg_relation_size(to_regclass(n)) "
            "FROM unnest(%s::text[]) AS n",
            (names,),
        )
        for name, size in cur.fetchall():
            if size is None:
                stats[name] = dict(_NEUTRAL_STATS)
            else:
                stats[name]["size_bytes"] = float(size) or 1.0
    return stats


def _json_plan(cur, sql: str) -> dict:
    cur.execute("EXPLAIN (FORMAT JSON) " + sql)
    value = cur.fetchone()[0]
    if isinstance(value, str):
        value = json.loads(value)
    return value[0]["Plan"]


def _estimate_filter_rows(conn, ref: dict, predicates: list[str]) -> float | None:
    if not predicates:
        return None
    sql = f"SELECT * FROM {ref['real_name']} {ref['alias']} WHERE " + " AND ".join(
        f"({predicate})" for predicate in predicates
    )
    try:
        with conn.cursor() as cur:
            return float(_json_plan(cur, sql).get("Plan Rows", 0.0))
    except psycopg2.Error:
        conn.rollback()
        return None


def build_query_state(conn, item: dict, catalog_stats: dict[str, dict]) -> tuple[torch.Tensor, dict[str, float]]:
    filtered = {
        ref["alias"]: estimate
        for ref in item["refs"]
        if (estimate := _estimate_filter_rows(
            conn, ref, item["filters"].get(ref["alias"], [])
        )) is not None and estimate > 0
    }
    vectors = []
    for ref in item["refs"]:
        table_stats = catalog_stats.get(ref["real_name"], dict(_NEUTRAL_STATS))
        vector = _build_feature_vector(table_stats)
        total_rows = float(table_stats["row_count"])
        filtered_count = filtered.get(ref["alias"])
        if filtered_count is None or not math.isfinite(filtered_count) or filtered_count <= 0:
            vector.extend([_log_norm(total_rows, _MAX_ROWS), 1.0, 0.0])
        else:
            vector.extend([
                _log_norm(filtered_count, _MAX_ROWS),
                min(filtered_count / max(total_rows, 1.0), 1.0),
                1.0,
            ])
        vectors.append(vector)
    state = torch.tensor(vectors, dtype=torch.float32)
    if tuple(state.shape) != (len(item["refs"]), len(FEATURE_NAMES)):
        raise RuntimeError(f"Expected [tables, 12] state, got {tuple(state.shape)}")
    return state, filtered


def table_order_scores(item: dict, filtered: dict[str, float], catalog_stats: dict[str, dict]) -> dict[str, float]:
    return {
        ref["alias"]: filtered.get(ref["alias"], catalog_stats.get(ref["real_name"], {}).get("row_count", 1e30))
        for ref in item["refs"]
    }


def _leading_tree(order: list[str]) -> str:
    if len(order) < 2:
        return order[0] if order else ""
    tree = f"({order[0]} {order[1]})"
    for alias in order[2:]:
        tree = f"({tree} {alias})"
    return tree


def hinted_sql(sql: str, order: list[str]) -> str:
    if len(order) < 2:
        return sql
    return f"/*+ Leading({_leading_tree(order)}) */ {sql}"


def _connected_order(aliases: list[str], edge_strings: list[tuple[str, str]], scores: dict[str, float],
                     smallest_first: bool) -> list[str]:
    adjacency = _parse_join_graph(aliases, [f"{a},{b}" for a, b in edge_strings])
    remaining, placed, order = list(aliases), set(), []
    for _ in aliases:
        choices = _connected_candidates(remaining, placed, adjacency)
        chosen = (min if smallest_first else max)(choices, key=lambda a: scores.get(a, 1e30))
        order.append(chosen)
        remaining.remove(chosen)
        placed.add(chosen)
    return order


def load_model(path: Path) -> tuple[ExplainableJoinOptimizer, PPOTrainer]:
    payload = torch.load(path, map_location="cpu", weights_only=True)
    model = ExplainableJoinOptimizer(input_dim=len(FEATURE_NAMES), hidden_dim=32)
    state_dict = payload.get("model_state_dict", payload)
    model.load_state_dict(state_dict)
    model.eval()
    return model, PPOTrainer(model, lr=1e-3)


def execution(conn, sql: str) -> dict:
    conn.notices.clear()
    start = time.perf_counter()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) " + sql
            )
            value = cur.fetchone()[0]
            if isinstance(value, str):
                value = json.loads(value)
        payload = value[0]
        elapsed = (time.perf_counter() - start) * 1000.0
        notices = "\n".join(conn.notices).lower()
        return {
            "execution_ms": float(payload.get("Execution Time", elapsed)),
            "wall_ms": elapsed,
            "planning_ms": float(payload.get("Planning Time", 0.0)),
            "hint_used": "used hint" in notices and "leading" in notices,
            "timeout": False,
            "error": "",
        }
    except psycopg2.Error as exc:
        conn.rollback()
        elapsed = (time.perf_counter() - start) * 1000.0
        timed_out = (getattr(exc, "pgcode", None) == "57014"
                     or "statement timeout" in str(exc).lower())
        return {
            "execution_ms": None,
            "wall_ms": elapsed,
            "planning_ms": None,
            "hint_used": False,
            "timeout": timed_out,
            "error": str(exc).strip().replace("\n", " ")[:1000],
        }


def _plan_and_guard(conn, original: str, candidate: str) -> tuple[float, float, bool, bool, bool]:
    conn.notices.clear()
    with conn.cursor() as cur:
        original_plan = _json_plan(cur, original)
        original_cost = float(original_plan.get("Total Cost", 0.0))
        hinted_plan = _json_plan(cur, candidate)
        hinted_cost = float(hinted_plan.get("Total Cost", 0.0))
    ratio = hinted_cost / original_cost if original_cost > 0 else math.inf
    same_plan = original_plan == hinted_plan
    # pg_hint_plan NOTICE output is not consistently exposed through every
    # PostgreSQL client. Treat a structurally changed EXPLAIN plan as evidence
    # the hint took effect; an identical plan is conservatively a no-op.
    used = not same_plan
    veto = not used or not math.isfinite(ratio) or ratio > GUARD_RATIO
    return original_cost, ratio, used, veto, same_plan


def _state_fields(item: dict, state: torch.Tensor) -> dict:
    return {
        "state_json": json.dumps(state.tolist(), separators=(",", ":")),
        "aliases_json": json.dumps(item["aliases"], separators=(",", ":")),
        "real_names_json": json.dumps([ref["real_name"] for ref in item["refs"]], separators=(",", ":")),
        "edges_json": json.dumps(item["edges"], separators=(",", ":")),
        "query_sha256": item["sha256"],
    }


def _write_rows(path: Path, rows: list[dict], append: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    mode = "a" if append and exists else "w"
    with path.open(mode, newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        if mode == "w":
            writer.writeheader()
        writer.writerows(rows)


def collect(args) -> None:
    workload = load_workload()
    output_path = Path(args.output)
    if output_path.exists() and not args.resume:
        raise FileExistsError(f"Refusing to overwrite benchmark output: {output_path}")
    completed = set()
    if output_path.exists():
        with output_path.open(newline="", encoding="utf-8") as stream:
            saved_rows = list(csv.DictReader(stream))
        for item in workload:
            query_rows = [row for row in saved_rows if row["query_id"] == item["query_id"]]
            complete = True
            for repeat in range(1, args.repeats + 1):
                repeat_rows = [row for row in query_rows if row["repeat"] == str(repeat)]
                has_default = any(row["arm"] == "postgres_default" for row in repeat_rows)
                has_sample = any("policy_sample" in row["arm"].split("+") for row in repeat_rows)
                complete = complete and has_default and has_sample
            if complete:
                completed.add(item["query_id"])
    conn = connect()
    try:
        assert_schema(conn, workload)
        all_tables = sorted({ref["real_name"] for item in workload for ref in item["refs"]})
        catalog_stats = fetch_catalog_stats(conn, all_tables)
        model, trainer = load_model(Path(args.checkpoint))
        del model
        rng = random.Random(args.seed)
        rows: list[dict] = []
        for index, item in enumerate(workload, start=1):
            if item["query_id"] in completed:
                print(f"[{index:03d}/113] {item['query_id']} already recorded; skipping")
                continue
            state, filtered = build_query_state(conn, item, catalog_stats)
            edges = [tuple(edge) for edge in item["edges"]]
            torch.manual_seed(args.seed + index)
            sampled_order, sample_log_prob = trainer.sample_action(
                state, item["aliases"], [f"{a},{b}" for a, b in edges]
            )
            greedy_order, _ = trainer.greedy_action(
                state, item["aliases"], [f"{a},{b}" for a, b in edges]
            )
            fallback_scores = table_order_scores(item, filtered, catalog_stats)
            small_order = _connected_order(item["aliases"], edges, fallback_scores, True)
            large_order = _connected_order(item["aliases"], edges, fallback_scores, False)
            candidates: dict[tuple[str, ...], dict] = {}
            for arm, order, log_prob in (
                ("policy_sample", sampled_order, sample_log_prob),
                ("policy_greedy", greedy_order, ""),
                ("filtered_small", small_order, ""),
                ("filtered_large", large_order, ""),
            ):
                entry = candidates.setdefault(tuple(order), {"arms": [], "sample_log_prob": ""})
                entry["arms"].append(arm)
                if arm == "policy_sample":
                    entry["sample_log_prob"] = log_prob

            state_fields = _state_fields(item, state)
            baseline_values = []
            for repeat in range(1, args.repeats + 1):
                sample_orders = [(order, info) for order, info in candidates.items()
                                 if "policy_sample" in info["arms"]]
                other_orders = [(order, info) for order, info in candidates.items()
                                if "policy_sample" not in info["arms"]]
                rng.shuffle(sample_orders)
                rng.shuffle(other_orders)
                measured = {}
                # Randomize only the baseline/sample pair. The sampled policy action
                # is always measured before optional heuristics so every query can
                # contribute an experience even if a later candidate times out.
                first_pair = [("postgres_default", None, None)] + [
                    ("+".join(info["arms"]), order, info) for order, info in sample_orders
                ]
                rng.shuffle(first_pair)
                arms = first_pair + [
                    ("+".join(info["arms"]), order, info) for order, info in other_orders
                ]
                candidate_timeout_seen = False
                for arm, order, info in arms:
                    if order is None:
                        if "postgres_default" in measured:
                            continue
                        result = execution(conn, item["sql"])
                        measured["postgres_default"] = result
                        row = {
                            "query_id": item["query_id"], "structure_id": item["structure_id"],
                            "arm": "postgres_default", "repeat": repeat, "order": "",
                            "hint_used": False, "guard_vetoed": False, "cost_ratio": 1.0,
                            "execution_ms": result["execution_ms"], "wall_ms": result["wall_ms"],
                            "timeout": result["timeout"], "error": result["error"],
                            "baseline_execution_ms": result["execution_ms"],
                            "sample_log_prob": "", **state_fields,
                        }
                        rows.append(row)
                        if result["execution_ms"] is not None:
                            baseline_values.append(result["execution_ms"])
                        if result["timeout"]:
                            candidate_timeout_seen = True
                        continue

                    if candidate_timeout_seen:
                        baseline = measured.get("postgres_default")
                        if baseline is None:
                            baseline = execution(conn, item["sql"])
                            measured["postgres_default"] = baseline
                            rows.append({
                                "query_id": item["query_id"], "structure_id": item["structure_id"],
                                "arm": "postgres_default", "repeat": repeat, "order": "",
                                "hint_used": False, "guard_vetoed": False, "cost_ratio": 1.0,
                                "execution_ms": baseline["execution_ms"], "wall_ms": baseline["wall_ms"],
                                "timeout": baseline["timeout"], "error": baseline["error"],
                                "baseline_execution_ms": baseline["execution_ms"],
                                "sample_log_prob": "", **state_fields,
                            })
                        rows.append({
                            "query_id": item["query_id"], "structure_id": item["structure_id"],
                            "arm": "+".join(info["arms"]), "repeat": repeat,
                            "order": " ".join(order), "hint_used": False,
                            "guard_vetoed": False, "cost_ratio": "",
                            "execution_ms": baseline["execution_ms"], "wall_ms": 0.0,
                            "timeout": False, "error": "skipped_after_candidate_timeout",
                            "baseline_execution_ms": baseline["execution_ms"],
                            "sample_log_prob": info["sample_log_prob"], **state_fields,
                        })
                        continue

                    original_cost, cost_ratio, hint_used, vetoed, same_plan = _plan_and_guard(
                        conn, item["sql"], hinted_sql(item["sql"], list(order))
                    )
                    baseline = measured.get("postgres_default")
                    # If the shuffled arm order put candidates before baseline, run
                    # the baseline now so every query still has a paired reference.
                    if baseline is None:
                        baseline = execution(conn, item["sql"])
                        measured["postgres_default"] = baseline
                        rows.append({
                            "query_id": item["query_id"], "structure_id": item["structure_id"],
                            "arm": "postgres_default", "repeat": repeat, "order": "",
                            "hint_used": False, "guard_vetoed": False, "cost_ratio": 1.0,
                            "execution_ms": baseline["execution_ms"], "wall_ms": baseline["wall_ms"],
                            "timeout": baseline["timeout"], "error": baseline["error"],
                            "baseline_execution_ms": baseline["execution_ms"],
                            "sample_log_prob": "", **state_fields,
                        })
                        if baseline["execution_ms"] is not None:
                            baseline_values.append(baseline["execution_ms"])

                    if vetoed or same_plan or baseline["timeout"]:
                        result = {
                            "execution_ms": baseline["execution_ms"], "wall_ms": 0.0,
                            "hint_used": hint_used, "timeout": baseline["timeout"],
                            "error": "guard_vetoed" if vetoed else "same_plan" if same_plan else "baseline_timeout",
                        }
                    else:
                        result = execution(conn, hinted_sql(item["sql"], list(order)))
                        result["hint_used"] = hint_used
                    if result["timeout"]:
                        candidate_timeout_seen = True
                    row = {
                        "query_id": item["query_id"], "structure_id": item["structure_id"],
                        "arm": "+".join(info["arms"]), "repeat": repeat,
                        "order": " ".join(order), "hint_used": result["hint_used"],
                        "guard_vetoed": vetoed, "cost_ratio": cost_ratio,
                        "execution_ms": result["execution_ms"], "wall_ms": result["wall_ms"],
                        "timeout": result["timeout"], "error": result["error"],
                        "baseline_execution_ms": baseline["execution_ms"],
                        "sample_log_prob": info["sample_log_prob"], **state_fields,
                    }
                    rows.append(row)
                _write_rows(output_path, rows, append=True)
                rows.clear()
            print(f"[{index:03d}/113] {item['query_id']} {len(item['aliases'])} tables "
                  f"filters={len(filtered)} baseline_ms="
                  f"{statistics.median(baseline_values) if baseline_values else 'timeout'}")
    finally:
        conn.close()
    print(f"Measurements written to {args.output}")


def train(args) -> None:
    source = Path(args.measurements)
    with source.open(newline="", encoding="utf-8") as stream:
        records = list(csv.DictReader(stream))
    baseline_by_key = {}
    sample_rows = []
    for row in records:
        key = (row["query_id"], row["repeat"])
        if row["arm"] == "postgres_default":
            baseline_by_key[key] = row
        elif "policy_sample" in row["arm"].split("+"):
            sample_rows.append(row)
    sample_by_query: dict[str, list[dict]] = {}
    for row in sample_rows:
        sample_by_query.setdefault(row["query_id"], []).append(row)
    experiences = []
    for query_id, query_rows in sample_by_query.items():
        paired = []
        for row in query_rows:
            baseline = baseline_by_key.get((query_id, row["repeat"]))
            if not baseline or not baseline.get("execution_ms"):
                continue
            default_ms = float(baseline["execution_ms"])
            if row["timeout"].lower() == "true" and default_ms > 0:
                # A timed-out sampled policy order is a measured bad outcome.
                paired.append((row, default_ms, default_ms * math.exp(3.0)))
            elif row.get("execution_ms"):
                candidate_ms = float(row["execution_ms"])
                if default_ms > 0 and candidate_ms > 0:
                    paired.append((row, default_ms, candidate_ms))
        if not paired:
            continue
        # One PPO experience per SQL variant. Repeated runs reduce timing noise
        # without giving that variant extra weight during training.
        representative = paired[0][0]
        default_ms = statistics.median(pair[1] for pair in paired)
        candidate_ms = statistics.median(pair[2] for pair in paired)
        reward = math.log(default_ms / candidate_ms)
        if (any(pair[0]["guard_vetoed"].lower() == "true" for pair in paired)
                or any(pair[0]["hint_used"].lower() != "true" for pair in paired)):
            reward = 0.0
        reward = max(-3.0, min(3.0, reward))
        experiences.append({
            "state_tensor": torch.tensor(json.loads(representative["state_json"]), dtype=torch.float32),
            "aliases": json.loads(representative["aliases_json"]),
            "chosen_order": representative["order"].split(),
            "join_conditions": [f"{edge[0]},{edge[1]}" for edge in json.loads(representative["edges_json"])],
            "log_prob_old": float(representative["sample_log_prob"]),
            "reward": reward,
        })
    if len({row["query_id"] for row in sample_rows}) < 113:
        raise RuntimeError("Need a measured policy-sample record for each of the 113 JOB queries")
    model, trainer = load_model(Path(args.bootstrap))
    trainer.train_batch(experiences)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save({
        "model_state_dict": model.state_dict(),
        "config": {"algorithm": "PPO clipped update", "input_dim": len(FEATURE_NAMES),
                   "hidden_dim": 32, "ppo_epochs": trainer.PPO_EPOCHS,
                   "seed": args.seed, "guard_ratio": GUARD_RATIO},
        "feature_schema": FEATURE_NAMES,
        "training_workload": "Join Order Benchmark (JOB), 113 query variants",
        "training_query_count": len({row["query_id"] for row in sample_rows}),
        "training_experience_count": len(experiences),
        "source_measurements_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }, output)
    print(f"Trained on {len(experiences)} measured PPO experiences from "
          f"{len({row['query_id'] for row in sample_rows})} JOB queries; saved {output}")


def summarize(rows: list[dict]) -> dict:
    paired = []
    by_query: dict[str, list[float]] = {}
    by_query_timeout_bound: dict[str, list[float]] = {}
    timeout_queries = set()
    for row in rows:
        if not row.get("baseline_execution_ms"):
            continue
        baseline = float(row["baseline_execution_ms"])
        if baseline <= 0:
            continue
        query_id = row["query_id"]
        if row.get("timeout", "").lower() == "true" and row.get("guard_vetoed", "").lower() != "true":
            timeout_queries.add(query_id)
            # Execution was canceled at the statement limit. Treating it as
            # exactly that limit gives an optimistic upper bound on speedup.
            by_query_timeout_bound.setdefault(query_id, []).append(
                baseline / STATEMENT_TIMEOUT_MS
            )
            continue
        if not row.get("execution_ms"):
            continue
        candidate = float(row["execution_ms"])
        if candidate <= 0:
            continue
        ratio = baseline / candidate
        paired.append(ratio)
        by_query.setdefault(query_id, []).append(ratio)
        by_query_timeout_bound.setdefault(query_id, []).append(ratio)
    query_ratios = [statistics.median(values) for values in by_query.values()]
    query_ratios_timeout_bound = [statistics.median(values) for values in by_query_timeout_bound.values()]
    ratios = paired
    wins = sum(ratio > 1.01 for ratio in ratios)
    losses = sum(ratio < 0.99 for ratio in ratios)
    query_wins = sum(ratio > 1.01 for ratio in query_ratios)
    query_losses = sum(ratio < 0.99 for ratio in query_ratios)
    ratio_gm = lambda values: math.exp(statistics.mean(math.log(x) for x in values)) if values else None
    p90 = lambda values: sorted(values)[int(0.9 * (len(values) - 1))] if values else None
    return {
        "query_variants_measured": len(by_query),
        "paired_measurements": len(ratios),
        "geometric_mean_speedup": ratio_gm(ratios),
        "median_speedup": statistics.median(ratios) if ratios else None,
        "p90_speedup": p90(ratios),
        "wins_over_1pct": wins,
        "losses_over_1pct": losses,
        "ties_within_1pct": len(ratios) - wins - losses,
        "query_level_geometric_mean_speedup": ratio_gm(query_ratios),
        "query_level_median_speedup": statistics.median(query_ratios) if query_ratios else None,
        "query_level_p90_speedup": p90(query_ratios),
        "query_level_wins_over_1pct": query_wins,
        "query_level_losses_over_1pct": query_losses,
        "query_level_ties_within_1pct": len(query_ratios) - query_wins - query_losses,
        "query_level_geometric_mean_speedup_with_timeout_upper_bound": ratio_gm(query_ratios_timeout_bound),
        "query_variants_with_candidate_timeouts": len(timeout_queries),
        "guard_fallback_runs": sum(row.get("guard_vetoed", "").lower() == "true" for row in rows),
        "candidate_attempt_runs": sum(
            row.get("guard_vetoed", "").lower() != "true"
            and row.get("hint_used", "").lower() == "true" for row in rows
        ),
        "candidate_timeout_runs": sum(row.get("timeout", "").lower() == "true" for row in rows),
    }


def evaluate(args) -> None:
    workload = load_workload()
    workload_size = len(workload)
    if args.successful_baselines_from:
        baseline_path = Path(args.successful_baselines_from)
        with baseline_path.open(newline="", encoding="utf-8") as stream:
            baseline_rows = list(csv.DictReader(stream))
        measurable_ids = {
            row["query_id"] for row in baseline_rows
            if row.get("arm") == "postgres_default"
            and row.get("execution_ms")
            and row.get("timeout", "").lower() != "true"
        }
        workload = [item for item in workload if item["query_id"] in measurable_ids]
        if not workload:
            raise RuntimeError("Baseline filter did not match any measurable JOB queries")
    output_path = Path(args.output)
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite benchmark output: {output_path}")
    conn = connect()
    output = output_path
    rows = []
    rng = random.Random(args.seed)
    try:
        assert_schema(conn, workload)
        all_tables = sorted({ref["real_name"] for item in workload for ref in item["refs"]})
        catalog_stats = fetch_catalog_stats(conn, all_tables)
        model, trainer = load_model(Path(args.checkpoint))
        for index, item in enumerate(workload, start=1):
            state, _ = build_query_state(conn, item, catalog_stats)
            edges = [f"{a},{b}" for a, b in item["edges"]]
            order, _ = trainer.greedy_action(state, item["aliases"], edges)
            candidate = hinted_sql(item["sql"], order)
            query_state = _state_fields(item, state)
            for repeat in range(1, args.repeats + 1):
                arms = ["postgres_default", "policy_greedy"]
                rng.shuffle(arms)
                measured = {}
                for arm in arms:
                    if arm == "postgres_default":
                        if arm in measured:
                            continue
                        measured[arm] = execution(conn, item["sql"])
                        continue
                    _, ratio, hint_used, vetoed, same_plan = _plan_and_guard(
                        conn, item["sql"], candidate
                    )
                    baseline = measured.get("postgres_default")
                    if baseline is None:
                        baseline = execution(conn, item["sql"])
                        measured["postgres_default"] = baseline
                        # Reversed order means execute the candidate after baseline now.
                        if not vetoed and not same_plan and hint_used and not baseline["timeout"]:
                            measured[arm] = execution(conn, candidate)
                            measured[arm]["hint_used"] = hint_used
                        else:
                            measured[arm] = {**baseline, "error": "guard_vetoed" if vetoed else "same_plan"}
                    elif vetoed or same_plan or not hint_used or baseline["timeout"]:
                        measured[arm] = {**baseline, "error": "guard_vetoed" if vetoed else "same_plan"}
                    else:
                        measured[arm] = execution(conn, candidate)
                        measured[arm]["hint_used"] = hint_used
                    baseline_value = measured["postgres_default"]["execution_ms"]
                    result = measured[arm]
                    row = {
                        "query_id": item["query_id"], "structure_id": item["structure_id"],
                        "arm": arm, "repeat": repeat, "order": " ".join(order),
                        "hint_used": result["hint_used"], "guard_vetoed": vetoed,
                        "cost_ratio": ratio, "execution_ms": result["execution_ms"],
                        "wall_ms": result["wall_ms"], "timeout": result["timeout"],
                        "error": result["error"], "baseline_execution_ms": baseline_value,
                        "sample_log_prob": "", **query_state,
                    }
                    rows.append(row)
                default = measured.get("postgres_default")
                policy = measured.get("policy_greedy")
                if policy is None:
                    _, ratio, hint_used, vetoed, same_plan = _plan_and_guard(conn, item["sql"], candidate)
                    policy = ({**default, "error": "guard_vetoed" if vetoed else "same_plan"}
                              if vetoed or same_plan or not hint_used else execution(conn, candidate))
                    if not vetoed and not same_plan and hint_used:
                        policy["hint_used"] = hint_used
                    rows.append({
                        "query_id": item["query_id"], "structure_id": item["structure_id"],
                        "arm": "policy_greedy", "repeat": repeat, "order": " ".join(order),
                        "hint_used": policy["hint_used"], "guard_vetoed": vetoed,
                        "cost_ratio": ratio, "execution_ms": policy["execution_ms"],
                        "wall_ms": policy["wall_ms"], "timeout": policy["timeout"],
                        "error": policy["error"],
                        "baseline_execution_ms": default["execution_ms"],
                        "sample_log_prob": "", **query_state,
                    })
                rows.append({
                    "query_id": item["query_id"], "structure_id": item["structure_id"],
                    "arm": "postgres_default", "repeat": repeat, "order": "",
                    "hint_used": False, "guard_vetoed": False, "cost_ratio": 1.0,
                    "execution_ms": default["execution_ms"], "wall_ms": default["wall_ms"],
                    "timeout": default["timeout"], "error": default["error"],
                    "baseline_execution_ms": default["execution_ms"],
                    "sample_log_prob": "", **query_state,
                })
            _write_rows(output, rows, append=index > 1)
            rows.clear()
            print(f"[{index:03d}/{len(workload):03d}] {item['query_id']} order={' -> '.join(order)}")
    finally:
        conn.close()
    with output.open(newline="", encoding="utf-8") as stream:
        report_rows = list(csv.DictReader(stream))
    policy_rows = [row for row in report_rows if row["arm"] == "policy_greedy"]
    summary = summarize(policy_rows)
    if len(workload) == workload_size:
        summary["evaluation_scope"] = "same 113 queries used for training; in-sample diagnostic"
    else:
        summary["evaluation_scope"] = (
            f"in-sample diagnostic on {len(workload)} JOB queries with a completed baseline; "
            f"{workload_size - len(workload)} timeout-limited queries excluded using "
            f"{args.successful_baselines_from}"
        )
    summary["checkpoint"] = str(args.checkpoint)
    summary["guard_ratio"] = GUARD_RATIO
    summary["execution_time_source"] = "PostgreSQL EXPLAIN ANALYZE Execution Time"
    summary_path = output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(required=True, dest="command")

    validate_parser = subparsers.add_parser("validate", help="Validate all 113 SQL files and join graphs")
    validate_parser.set_defaults(function=lambda args: print(
        f"Validated {len(load_workload())} JOB queries across 33 structures"))

    collect_parser = subparsers.add_parser("collect", help="Measure PostgreSQL and candidate-policy execution times")
    collect_parser.add_argument("--checkpoint", default=str(BOOTSTRAP))
    collect_parser.add_argument("--output", required=True)
    collect_parser.add_argument("--repeats", type=int, default=1)
    collect_parser.add_argument("--seed", type=int, default=20261214)
    collect_parser.add_argument("--resume", action="store_true",
                                help="continue an existing CSV, skipping complete query variants")
    collect_parser.set_defaults(function=collect)

    train_parser = subparsers.add_parser("train", help="Run a clipped PPO update from measured policy samples")
    train_parser.add_argument("--measurements", required=True)
    train_parser.add_argument("--bootstrap", default=str(BOOTSTRAP))
    train_parser.add_argument("--output", default=str(ENGINE_DIR / "checkpoints" / "ppo_checkpoint_JOB_12f_candidate.pt"))
    train_parser.add_argument("--seed", type=int, default=20261214)
    train_parser.set_defaults(function=train)

    eval_parser = subparsers.add_parser("evaluate", help="Compare a 12-feature checkpoint with PostgreSQL default")
    eval_parser.add_argument("--checkpoint", required=True)
    eval_parser.add_argument("--output", required=True)
    eval_parser.add_argument("--repeats", type=int, default=3)
    eval_parser.add_argument("--successful-baselines-from",
                             help="restrict evaluation to queries with a completed PostgreSQL baseline in this measurement CSV")
    eval_parser.add_argument("--seed", type=int, default=20261214)
    eval_parser.set_defaults(function=evaluate)

    args = parser.parse_args()
    if hasattr(args, "repeats") and args.repeats < 1:
        parser.error("--repeats must be at least one")
    args.function(args)


if __name__ == "__main__":
    main()
