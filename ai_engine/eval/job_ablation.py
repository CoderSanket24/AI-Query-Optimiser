"""Measure five guarded plan-selection configurations through the deployed JOB endpoint."""
import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import job_final as job
import job_profiles as profiles

ARMS = {"pg": (), "ppo": ("ppo",), "search": ("search",),
        "orders": ("ppo", "search"), "full": ("ppo", "search", "cardinality")}
METHOD = {"ppo": ("ppo", "leading"), "search": ("search", "leading"),
          "cardinality": ("search", "cardinality"), "default": ("postgres", "postgres")}


@dataclass(frozen=True)
class Case:
    id: str
    sql: str
    arm: str
    kind: str
    entry: dict | None

    @property
    def enabled(self):
        return self.kind in ARMS[self.arm]

    @property
    def choice(self):
        if not self.enabled:
            return "postgres"
        return ("rows:" if self.kind == "cardinality" else "") + self.entry["profile"]["key"]

    @property
    def plan_key(self):
        return self.entry["profile"]["key"] if self.enabled else job.digest(self.sql + "\0" + self.sql)


def design():
    bundle = json.loads(job.PROFILES.read_text(encoding="utf8"))
    retired = profiles.fallback_choices(bundle)
    entries = {e["id"]: e for e in bundle["entries"]}
    kinds = {}
    for name, sql, _ in job.workload():
        entry = entries.get(name)
        if not entry or entry["seed"] + ".choice" in retired:
            kind = "default"
        elif "rows" in entry:
            kind = "cardinality"
        elif entry["seed"] == entry["profile"]["key"]:
            kind = "ppo"
        else:
            kind = "search"
        kinds[name] = kind

    # Balance the position of each arm within each plan family. Every ten
    # statements use a complete five-treatment Williams design and its reverse.
    rank = {q: i for i, q in enumerate(sorted(kinds, key=kinds.get))}
    passes = [[] for _ in ARMS]
    arms = list(ARMS)
    for name, sql, _ in job.workload():
        i = rank[name]
        sequence = [0, 1, 4, 2, 3]
        if i % 10 >= 5:
            sequence.reverse()
        for cases, shift in zip(passes, sequence):
            cases.append(Case(name, sql, arms[(i + shift) % 5], kinds[name], entries.get(name)))
    return passes


def directory(root, number):
    return root / f"session-{number}" / "JoinSenseGuideDemo" / "job-profiles-v1"


def prepare(root, number, cases):
    folder = directory(root, number)
    folder.parents[1].mkdir(exist_ok=False)
    profiles.install(json.loads(job.PROFILES.read_text(encoding="utf8")), folder, profiles.CHECKPOINT)
    for case in cases:
        if case.entry and not case.enabled:
            (folder / (case.entry["seed"] + ".choice")).write_text("postgres", encoding="utf8")
    check_profiles(folder, cases)
    return folder


def check_profiles(folder, cases):
    expected = {c.entry["seed"] + ".choice": c.choice for c in cases if c.entry}
    actual = {p.name: p.read_text(encoding="utf8").strip() for p in folder.glob("*.choice")}
    if actual != expected:
        raise ValueError("Unexpected selection in the isolated profile directory")
    for c in cases:
        if c.entry:
            profile = c.entry["profile"]
            if json.loads((folder / (profile["key"] + ".json")).read_text(encoding="utf8")) != profile:
                raise ValueError(f"Unexpected calibration or suspension for {c.id}")


def check_plan(case, record):
    if record["status"] not in ("ok", "timeout") or record.get("plan_key") != case.plan_key:
        raise ValueError(f"Unexpected response or plan key for {case.id} ({case.arm})")
    if case.arm == "pg":
        if "source" in record or record.get("applied"):
            raise ValueError("Expected the baseline endpoint mode")
        return
    decision = METHOD[case.kind if case.enabled else "default"]
    reason = "measured_faster" if case.enabled else ("unproven" if case.entry else "unprofiled")
    if (record["applied"] != case.enabled or (record["source"], record["method"]) != decision
            or record["reason"] != reason):
        raise ValueError(f"Unexpected guard decision for {case.id} ({case.arm})")


def release():
    bundle = json.loads(job.PROFILES.read_text(encoding="utf8"))
    return dict(checkpoint=bundle["checkpoint"], bundle=job.digest(json.dumps(bundle, sort_keys=True)),
                review=job.digest(profiles.REPEATS.read_text(encoding="utf8")))


def capture(root, number, cases):
    folder = directory(root, number)
    path = root / f"pass-{number}.json"
    if path.exists():
        raise FileExistsError(path)
    check_profiles(folder, cases)
    url = "http://127.0.0.1:5173/api/query/execute"
    warmup = [job.request(url, job.WARMUP, mode) for mode in ("postgres", "optimized")]
    if job.comparison(*warmup) != "matched":
        raise RuntimeError("Warm-up failed")
    raw = dict(number=number, seed=job.SEED, release=release(), warmup=warmup[0]["output"],
               started_utc=datetime.now(timezone.utc).isoformat(), records=[])
    for i, case in enumerate(cases, 1):
        mode = "postgres" if case.arm == "pg" else "optimized"
        result = job.request(url, case.sql, mode, trace_plan=True)
        raw["records"].append(dict(id=case.id, arm=case.arm, sql_sha256=job.digest(case.sql), **result))
        if i == len(cases):
            raw["finished_utc"] = datetime.now(timezone.utc).isoformat()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(raw, indent=2, allow_nan=False) + "\n", encoding="utf8")
        tmp.replace(path)
        print(number, i, case.id, case.arm, result.get("method", "pg"), result["status"],
              result.get("client_ms"), flush=True)
        check_plan(case, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "capture"))
    parser.add_argument("root", type=Path)
    parser.add_argument("number", choices=range(1, 6), type=int)
    args = parser.parse_args()
    task = prepare if args.action == "prepare" else capture
    task(args.root, args.number, design()[args.number - 1])
