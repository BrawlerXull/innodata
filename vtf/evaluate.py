"""Run a model over a dataset with an on-disk response cache, then grade deterministically."""
from __future__ import annotations

import hashlib
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from vtf.grading import build_prompt, grade
from vtf.models import Model
from vtf.util import read_jsonl, write_jsonl


def _cache_key(task: dict, prompt: str) -> str:
    return hashlib.sha256((prompt + task["image_sha256"]).encode()).hexdigest()[:12]


def run_eval(data_dir: str, model: Model, limit: int | None = None, workers: int = 4,
             generators: list[str] | None = None, difficulties: list[int] | None = None,
             qtypes: list[str] | None = None, per_qtype: int | None = None,
             per_cell: int | None = None, max_calls: int | None = None, replay: str | None = None,
             replay_strict: bool = True) -> dict:
    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")
    if generators:
        tasks = [t for t in tasks if t["generator"] in generators]
    if difficulties:
        tasks = [t for t in tasks if t["difficulty"] in difficulties]
    if qtypes:
        tasks = [t for t in tasks if t["qtype"] in qtypes]
    if per_qtype:  # stratified sample: the hardest N tasks of each question type
        by = {}
        for t in sorted(tasks, key=lambda t: (-t["difficulty"], t["id"])):
            by.setdefault((t["generator"], t["qtype"]), []).append(t)
        tasks = sorted((t for v in by.values() for t in v[:per_qtype]), key=lambda t: t["id"])
    if per_cell:  # stratified sample: the first N tasks of every generator x difficulty cell
        by = {}
        for t in sorted(tasks, key=lambda t: t["id"]):
            by.setdefault((t["generator"], t["difficulty"]), []).append(t)
        tasks = sorted((t for v in by.values() for t in v[:per_cell]), key=lambda t: t["id"])
    if limit:
        tasks = tasks[:limit]
    cache = data / "responses" / model.key

    def cache_file(task):
        prompt = build_prompt(task, model.prompt_style)
        return cache / f"{task['id']}_{_cache_key(task, prompt)}.json"

    recorded = None
    if replay is not None:  # keyless: answer only from recorded replies, never call the model
        recorded, tasks, drift = _check_replay(replay, model.key, tasks, model.prompt_style, data, replay_strict)
    else:
        cache.mkdir(parents=True, exist_ok=True)

    if max_calls is not None:  # spending cap: cached answers are free, new model calls are limited
        fresh = [t for t in tasks if not cache_file(t).exists()]
        skip = {t["id"] for t in fresh[max_calls:]}
        if skip:
            print(f"  --max-calls {max_calls}: {len(fresh)} tasks need a model call, skipping {len(skip)}")
        tasks = [t for t in tasks if t["id"] not in skip]

    def one(task):
        prompt = build_prompt(task, model.prompt_style)
        cf = cache_file(task)
        if recorded is not None:
            r = recorded[task["id"]]
            rec = {"raw": r["raw"], "error": None, "latency_s": r.get("latency_s"),
                   "meta": {"cost_usd": r.get("cost_usd"), "replayed": True}}
        elif cf.exists():
            rec = json.loads(cf.read_text())
        else:
            t0 = time.time()
            meta = {}
            try:
                raw, err = model.answer(str(data / task["image"]), prompt, task), None
                if isinstance(raw, tuple):
                    raw, meta = raw
            except Exception as e:  # noqa: BLE001 - record and keep going; errors are reported, not hidden
                raw, err = None, f"{type(e).__name__}: {e}"
            rec = {"raw": raw, "error": err, "latency_s": round(time.time() - t0, 3), "meta": meta}
            if err is None:
                cf.write_text(json.dumps(rec))
        correct, parsed = grade(task, rec["raw"])
        return {"id": task["id"], "generator": task["generator"], "difficulty": task["difficulty"],
                "qtype": task["qtype"], "skills": task["skills"], "gold": task["answer"],
                "pred": parsed, "raw": rec["raw"], "correct": correct, "error": rec["error"],
                "latency_s": rec["latency_s"], "meta": rec.get("meta", {})}

    results = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, t) for t in tasks]
        for i, f in enumerate(as_completed(futs), 1):
            results.append(f.result())
            if i % 50 == 0:
                print(f"  {model.key}: {i}/{len(tasks)}", flush=True)
    results.sort(key=lambda r: r["id"])
    out = data / "results"
    out.mkdir(exist_ok=True)
    # merge with earlier runs of the same model so several filtered runs accumulate into one results file
    merged = {r["id"]: r for r in read_jsonl(out / f"{model.key}.jsonl")}
    merged.update({r["id"]: r for r in results})
    write_jsonl(out / f"{model.key}.jsonl", sorted(merged.values(), key=lambda r: r["id"]))
    s = summarize(results, model.key)
    if replay is not None:
        s["replay_drift"] = drift
    return s


class ReplayMismatch(SystemExit):
    """Raised (exit code 2) when a recorded reply does not belong to the task as it is now."""

    def __init__(self, msg: str):
        super().__init__(2)
        self.msg = msg


def _scene_sha(task: dict) -> str:
    return hashlib.sha256(json.dumps(task["params"], sort_keys=True).encode()).hexdigest()[:16]


def _prompt_sha(task: dict, style: str) -> str:
    return hashlib.sha256(build_prompt(task, style).encode()).hexdigest()[:16]


def _drift(t: dict, rec: dict, style: str, data: Path) -> str | None:
    """Why a task no longer matches the one a reply was recorded on: None if it matches."""
    from vtf.util import pixel_sha256

    why = []
    if "scene" in rec and _scene_sha(t) != rec["scene"]:
        why.append("scene")
    if _prompt_sha(t, style) != rec["prompt"]:
        why.append("prompt")
    if pixel_sha256(data / t["image"])[:16] != rec["pixels"]:
        why.append("pixels")
    return "+".join(why) or None


def _check_replay(replay: str, key: str, tasks: list[dict], style: str, data: Path,
                  strict: bool = True) -> tuple[dict, list[dict], dict]:
    """Load <replay>/<key>.jsonl and check it fits these tasks exactly.

    Each recorded reply carries hashes of the scene parameters, of the prompt it answered and of the decoded pixels
    of the image it saw. Strict (the default): if one pixel or one prompt character differs, nothing is replayed
    (exit code 2). Not strict (`vtf reproduce`): differing tasks are left out and returned with the reason, so a
    reply is still never graded against an image it did not see. Pixels rather than file bytes, so the check holds
    on any OS: PNG compressors may pack the same pixels differently on another CPU.
    """

    path = Path(replay) / f"{key}.jsonl"
    if not path.exists():
        have = sorted(p.stem for p in Path(replay).glob("*.jsonl"))
        _fail(f"no recorded replies for {key!r} in {replay}; recorded models: {', '.join(have) or 'none'}")
    recorded = {r["id"]: r for r in read_jsonl(path)}
    ids = {t["id"] for t in tasks}
    missing = sorted(set(recorded) - ids)
    tasks = [t for t in tasks if t["id"] in recorded]
    drift = {t["id"]: why for t in tasks if (why := _drift(t, recorded[t["id"]], style, data))}
    if drift and strict:
        _fail(f"{len(drift)} of {len(tasks)} tasks differ from the ones the replies were recorded on, e.g. "
              + ", ".join(f"{i} ({w})" for i, w in list(drift.items())[:5]) + ". Nothing was replayed.")
    tasks = [t for t in tasks if t["id"] not in drift]
    if not tasks:
        _fail(f"none of the {len(recorded)} recorded tasks are in this dataset")
    note = f"; {len(missing)} recorded tasks are not in this dataset (filtered or smaller run)" if missing else ""
    note += f"; {len(drift)} tasks differ and were left out" if drift else ""
    print(f"  replay {key}: {len(tasks)} recorded replies match their tasks (same prompt, same pixels){note}")
    return recorded, tasks, drift


def _fail(msg: str):
    print(f"  replay failed: {msg}")
    raise ReplayMismatch(msg)


def build_replay(data_dir: str, out_dir: str, style: str = "direct") -> dict[str, int]:
    """Write <out>/<model>.jsonl for every real model and blind control: id, prompt and pixel hashes, raw reply,
    latency, cost. `key` is the on-disk cache key the reply was stored under, kept for cross-checking.

    Small enough to ship (no tool traces), and enough for `vtf eval --replay` to reproduce every score
    without a key or a model call.
    """
    data, out = Path(data_dir), Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    from vtf.util import pixel_sha256

    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    pixels = {}
    counts = {}
    for f in sorted((data / "results").glob("*.jsonl")):
        if f.stem in ("oracle", "random"):
            continue
        rows = []
        for r in read_jsonl(f):
            if r.get("error") is not None or r["id"] not in tasks:
                continue
            t = tasks[r["id"]]
            if t["id"] not in pixels:
                pixels[t["id"]] = pixel_sha256(data / t["image"])[:16]
            rows.append({"id": r["id"], "key": _cache_key(t, build_prompt(t, style)), "scene": _scene_sha(t),
                         "prompt": _prompt_sha(t, style),
                         "pixels": pixels[t["id"]],
                         "raw": r["raw"], "latency_s": r.get("latency_s"),
                         "cost_usd": (r.get("meta") or {}).get("cost_usd")})
        write_jsonl(out / f"{f.stem}.jsonl", rows)
        counts[f.stem] = len(rows)
    return counts


def reproduce(data_dir: str, replay: str, expected: str, manifest: str, max_drift: float = 0.02) -> dict:
    """Regenerate the reference run (if needed), replay every recorded model on it, compare each verdict with the
    published one, and write <data>/reproduce.json.

    A reply is only graded on a task whose scene, prompt and pixels match the recorded ones. Tasks that differ (on
    another OS a last-bit floating-point difference can move a pixel) are left out and listed with the reason.
    Exit 1 if any graded verdict differs or more than `max_drift` of the tasks differ; exit 2 if nothing matches.
    """
    import contextlib
    import io
    import time

    from vtf.models import Recorded

    t0 = time.time()
    data = Path(data_dir)
    if not (data / "tasks.jsonl").exists():
        from vtf.factory import generate

        cfg = json.loads(Path(manifest).read_text())["config"]
        print(f"  regenerating the reference run: n={cfg['n']} seed={cfg['seed']} levels={cfg['levels']} -> {data}")
        generate(str(data), cfg["n"], cfg["seed"], cfg.get("generators"), quiet=True, levels=cfg["levels"])
    n_tasks = len(read_jsonl(data / "tasks.jsonl"))
    keys = sorted(p.stem for p in Path(replay).glob("*.jsonl"))
    if not keys:
        _fail(f"no recorded replies in {replay}")
    rows, drift, same_all = [], {}, True
    for key in keys:
        log = io.StringIO()
        try:
            with contextlib.redirect_stdout(log):
                s = run_eval(str(data), Recorded(key), workers=8, replay=replay, replay_strict=False)
        finally:
            print("\n".join(x for x in log.getvalue().splitlines() if "replay" in x))
        drift.update(s.get("replay_drift", {}))
        mine = {r["id"]: r["correct"] for r in read_jsonl(data / "results" / f"{key}.jsonl")}
        published = {r["id"]: r["correct"] for r in read_jsonl(Path(expected) / f"{key}.jsonl") if r.get("error") is None}
        common = set(mine) & set(published)
        diff = sorted(i for i in common if mine[i] != published[i])
        same_all &= not diff and bool(common)
        rows.append({"model": key, "replayed": s["n"], "accuracy": s["accuracy"].split(" (")[0],
                     "compared": len(common), "equal": len(common) - len(diff), "differ": diff})
    ok = same_all and len(drift) <= max_drift * n_tasks
    w = max(len(r["model"]) for r in rows)
    lines = [f"{'model':<{w}}  {'replayed':>8}  {'accuracy [95% CI]':<18}  verdicts equal to published"] + \
            [f"{r['model']:<{w}}  {r['replayed']:>8}  {r['accuracy']:<18}  {r['equal']}/{r['compared']}" for r in rows]
    lines.append("")
    if drift:
        lines.append(f"{len(drift)} of {n_tasks} tasks render differently here and were not graded (limit {max_drift:.0%}):")
        lines += [f"  {i}: {why} differ" for i, why in sorted(drift.items())]
    else:
        lines.append(f"all {n_tasks} tasks regenerated with the recorded scene, prompt and pixels")
    lines.append(f"no API key, no model call; {time.time() - t0:.0f} s; RESULT " + ("PASS" if ok else "FAIL"))
    width = max(map(len, lines)) + 4
    print("\n+" + "-" * width + "+\n" + "\n".join(f"|  {x:<{width - 2}}|" for x in lines) + "\n+" + "-" * width + "+")
    report = {"tasks": n_tasks, "models": rows, "drift": drift, "max_drift": max_drift, "pass": ok}
    (data / "reproduce.json").write_text(json.dumps(report, indent=1))
    if not ok:
        raise SystemExit(1)
    return report


def summarize(results: list[dict], key: str) -> dict:
    from vtf.stats import fmt_acc

    def acc(rows):
        return fmt_acc(sum(r["correct"] for r in rows), len(rows))

    errors = sum(r["error"] is not None for r in results)
    answered = [r for r in results if r["error"] is None]  # errored calls are not answers; never count them wrong
    by_gen, by_diff = defaultdict(list), defaultdict(list)
    for r in answered:
        by_gen[r["generator"]].append(r)
        by_diff[r["difficulty"]].append(r)
    s = {"model": key, "n": len(answered), "accuracy": acc(answered),
         "errors": errors,
         "cost_usd": round(sum((r.get("meta") or {}).get("cost_usd") or 0 for r in results), 2),
         "by_generator": {g: acc(v) for g, v in sorted(by_gen.items())},
         "by_difficulty": {d: acc(v) for d, v in sorted(by_diff.items())}}
    print(json.dumps(s, indent=2))
    return s


def rescore(data_dir: str) -> dict:
    """Re-grade every stored model reply with the current grader, without calling any model again.

    Use it after a grader fix: results files keep the raw reply, so verdicts can be recomputed for free.
    """
    data = Path(data_dir)
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    changes = {}
    for f in sorted((data / "results").glob("*.jsonl")):
        rows, changed = read_jsonl(f), 0
        for r in rows:
            t = tasks.get(r["id"])
            if t is None or r.get("error") is not None:
                continue
            correct, parsed = grade(t, r["raw"])
            if correct != r["correct"]:
                changed += 1
            r["correct"], r["pred"] = correct, parsed
        write_jsonl(f, rows)
        changes[f.stem] = changed
        print(f"  {f.stem}: {len(rows)} replies re-graded, {changed} verdicts changed")
    return changes
