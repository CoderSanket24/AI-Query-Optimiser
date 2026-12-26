"""Package confirmed JOB plans for a specific serving policy and install them offline."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
CHECKPOINT = HERE.parent / "checkpoints/ppo_checkpoint_JOB_12f_feedback_candidate.pt"
BUNDLE = HERE / "results/job_live_profiles.json"
REPEATS = HERE / "results/job_repeat.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(beam_dir, feedback_dir, live_file):
    """Rebind only the lookup seed. The actual measured hint and timing key must be identical."""
    import job_cardinality as feedback
    import job_search as search

    live = feedback.read(live_file)
    with (HERE / "results/job_cardinality_comparison.csv").open(newline="") as f:
        decisions = {row["id"]: row["decision"] for row in csv.DictReader(f)}
    entries = []
    for q, old in feedback.beam.workload():
        if decisions[q] == "postgres":
            continue
        current = live[q]
        aliases, order = current["aliases"], current["chosen_order"]
        if current["query"] != old["query"] or sorted(aliases) != sorted(old["chosen_order"]):
            raise ValueError("Live input differs from the measured SQL for " + q)
        entry = dict(id=q, seed=search.key(old, order))
        if decisions[q] == "retained":
            folder, selected = feedback.prior(beam_dir, q, old)
            selected = selected.split()
            key = search.key(old, selected)
            entry["beam"] = [aliases.index(a) for a in selected]
        else:
            folder = feedback_dir / q / "profiles"
            summary = feedback.read(feedback_dir / (q + ".json"))["summary"]
            if summary["id"] != q or summary["identical"] is not True or summary["decision"] != "feedback":
                raise ValueError("Missing output check for " + q)
            choice = (folder / (search.key(old, old["chosen_order"]) + ".choice")).read_text().strip()
            if not re.fullmatch("rows:[a-f0-9]{64}", choice):
                raise ValueError("Missing feedback choice for " + q)
            key = choice[5:]
            spec = feedback.read(folder / (key + ".rows"))
            if digest((old["query"] + "\0" + feedback.sql_for(old, spec)).encode()) != key:
                raise ValueError("Changed measured SQL for " + q)
            entry["rows"] = dict(spec, basis=[order.index(a) for a in old["chosen_order"]])
        profile = feedback.read(folder / (key + ".json"))
        if profile["key"] != key:
            raise ValueError("Profile key mismatch for " + q)
        search.summarize(profile["pairs"])
        entries.append(dict(entry, profile=profile))
    return dict(checkpoint=digest(CHECKPOINT.read_bytes()), entries=entries)


def confirmed_pairs():
    """Cross-check the deployment against the two independent calibration logs."""
    results = HERE / "results"
    expected = {}
    for kind, name in (("beam", "job_beam_pairs.csv"), ("rows", "job_cardinality_pairs.csv")):
        with (results / name).open(newline="") as f:
            for row in csv.DictReader(f):
                if row.get("mode", "beam") != "beam":
                    continue
                timed_out = row.get("postgres_timeout") == "True"
                expected.setdefault((row["id"], kind), []).append({
                    "candidateFirst": row["candidate_first"] == "True",
                    "postgres": {"executionMs": None if timed_out else float(row["postgres_ms"]),
                                 "timedOut": timed_out},
                    "candidate": {"executionMs": float(row["candidate_ms"]), "timedOut": False},
                })
    return expected


def repeated_loss(pairs):
    """Require four losses to a completed default, counting an applied timeout as a loss."""
    def lost(pair):
        pg, opt = pair["postgres"], pair["optimized"]
        if pg["status"] != "ok" or not opt.get("applied"):
            return False
        return opt["status"] == "timeout" or (
            pair["result"] == "matched" and opt["client_ms"] > 1.05 * pg["client_ms"])

    return len(pairs) == 4 and all(lost(p) for p in pairs)


def fallback_choices(bundle):
    """Bind the four-round review to the exact calibration release and query schedule."""
    import job_repeat_report as repeat

    if bundle != json.loads(BUNDLE.read_text(encoding="utf8")):
        raise ValueError("Repeat measurements belong to another JOB release")
    rounds = json.loads(REPEATS.read_text(encoding="utf8"))
    data = repeat.analyze(rounds)
    if data["different"]:
        raise ValueError("Inconsistent outputs in JOB revalidation")
    losses = {group[0]["id"] for group in zip(*(r["pairs"] for r in rounds)) if repeated_loss(group)}
    return {e["seed"] + ".choice": e["profile"] for e in bundle["entries"] if e["id"] in losses}


def retire_original_choices(directory, files, fallback):
    """A later local calibration can choose the same hint under a new measurement."""
    pending = []
    for name, profile in fallback.items():
        choice = directory / name
        saved = directory / (profile["key"] + ".json")
        if not choice.is_file() or choice.read_text(encoding="utf8").strip() != files[name]:
            continue
        if saved.is_file() and json.loads(saved.read_text(encoding="utf8"))["measuredAt"] == profile["measuredAt"]:
            pending.append(name)
    if pending:
        with TemporaryDirectory(dir=directory) as tmp:
            for name in pending:
                marker = Path(tmp) / name
                marker.write_text("postgres", encoding="utf8")
                marker.replace(directory / name)


def install(bundle, directory, checkpoint, *, original=False):
    """Install offline. An existing release can lose choices but never regain suspended plans."""
    if digest(checkpoint.read_bytes()) != bundle["checkpoint"]:
        raise ValueError("Wrong optimizer for these JOB profiles")
    files = {}
    evidence = confirmed_pairs()
    for entry in bundle["entries"]:
        seed, profile = entry["seed"], entry["profile"]
        key = profile["key"]
        if (not all(re.fullmatch("[a-f0-9]{64}", k) for k in (key, seed))
                or ("rows" in entry) == ("beam" in entry)
                or len(profile["pairs"]) != 4 or profile["suspendedAfterMs"] is not None):
            raise ValueError("Invalid measured profile for " + entry["id"])
        kind = "rows" if "rows" in entry else "beam"
        if profile["pairs"] != evidence.pop((entry["id"], kind), None):
            raise ValueError("Calibration mismatch for " + entry["id"])
        files[seed + ".choice"] = ("rows:" if kind == "rows" else "") + key
        files[key + "." + kind] = json.dumps(entry[kind])
        files[key + ".json"] = json.dumps(profile)
    if evidence or len(bundle["entries"]) != 38 or len(files) != 3 * 38:
        raise ValueError("Expected 38 unique measured JOB profiles")
    stamp = digest(json.dumps(bundle, sort_keys=True).encode())
    fallback = {} if original else fallback_choices(bundle)
    if directory.exists():
        if original:
            raise ValueError("Historical reproduction requires a new, isolated profile directory")
        if (directory / "bundle.sha256").read_text() != stamp:
            raise ValueError("Select a fresh directory for a different profile release")
        retire_original_choices(directory, files, fallback)
        return
    for name in fallback:
        files[name] = "postgres"
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        staged = Path(tmp) / "profiles"
        staged.mkdir()
        for name, text in files.items():
            (staged / name).write_text(text, encoding="utf-8")
        (staged / "bundle.sha256").write_text(stamp)
        staged.rename(directory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--pack", type=Path, nargs=3, metavar=("BEAM_DIR", "FEEDBACK_DIR", "LIVE_INPUTS"))
    mode.add_argument("--install", type=Path)
    parser.add_argument("--original-calibration", action="store_true",
                        help="Reproduce the original experiments in a fresh directory only")
    args = parser.parse_args()
    if args.pack:
        data = pack(*args.pack)
        print(json.dumps(data, separators=(",", ":")))
    else:
        install(json.loads(BUNDLE.read_text(encoding="utf-8")), args.install, CHECKPOINT,
                original=args.original_calibration)
        print("JOB profile directory ready. The middleware rechecks eligibility on each request.")
