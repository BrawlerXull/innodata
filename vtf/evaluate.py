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
             per_cell: int | None = None, max_calls: int | None = None) -> dict:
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
    cache.mkdir(parents=True, exist_ok=True)

    def cache_file(task):
        prompt = build_prompt(task, model.prompt_style)
        return cache / f"{task['id']}_{_cache_key(task, prompt)}.json"

    if max_calls is not None:  # spending cap: cached answers are free, new model calls are limited
        fresh = [t for t in tasks if not cache_file(t).exists()]
        skip = {t["id"] for t in fresh[max_calls:]}
        if skip:
            print(f"  --max-calls {max_calls}: {len(fresh)} tasks need a model call, skipping {len(skip)}")
        tasks = [t for t in tasks if t["id"] not in skip]

    def one(task):
        prompt = build_prompt(task, model.prompt_style)
        cf = cache_file(task)
        if cf.exists():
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
    return summarize(results, model.key)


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
