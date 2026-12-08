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
    (exit code 2). Not strict (`vtf reproduce`): a task whose scene or prompt differs is left out, so a reply is
    never graded against a different question or answer; a task whose scene and prompt match but some pixels differ
    (anti-aliased edges can land differently on another CPU) is graded, and every difference is returned with its
    reason. Pixels rather than file bytes: PNG compressors may pack the same pixels differently on another CPU.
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
    tasks = [t for t in tasks if drift.get(t["id"], "pixels") == "pixels"]
    if not tasks:
        _fail(f"none of the {len(recorded)} recorded tasks are in this dataset")
    note = f"; {len(missing)} recorded tasks are not in this dataset (filtered or smaller run)" if missing else ""
    left_out = sum(w != "pixels" for w in drift.values())
    note += f"; {left_out} tasks left out (scene or prompt differs)" if left_out else ""
    note += f"; {len(drift) - left_out} graded with edge pixels that differ" if len(drift) > left_out else ""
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


def reproduce(data_dir: str, replay: str, expected: str, manifest: str, max_drift: float = 0.10) -> dict:
    """Regenerate the reference run (if needed), replay every recorded model on it, compare each verdict with the
    published one, and write <data>/reproduce.json.

    A reply is graded only on a task whose scene parameters and prompt match the recorded ones (the answer depends
    on nothing else). Tasks whose pixels differ are reported: on another CPU a few anti-aliased edge pixels can
    land differently; where the published sample has the reference image, the differing pixels are counted.
    Exit 1 if a graded verdict differs, if any scene or prompt differs, or if more than `max_drift` of the tasks
    have differing pixels.
    """
    import contextlib
    import io
    import time

    import numpy as np
    from PIL import Image

    from vtf.models import Recorded

    t0 = time.time()
    data = Path(data_dir)
    if not (data / "tasks.jsonl").exists():
        from vtf.factory import generate

        cfg = json.loads(Path(manifest).read_text())["config"]
        print(f"  regenerating the reference run: n={cfg['n']} seed={cfg['seed']} levels={cfg['levels']} -> {data}")
        generate(str(data), cfg["n"], cfg["seed"], cfg.get("generators"), quiet=True, levels=cfg["levels"])
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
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

    ref_images = Path(expected).parent / "images"  # the published sample's own copies, where it has them
    pixels = {}
    for i, why in drift.items():
        ref = ref_images / f"{i}.png"
        if why == "pixels" and ref.exists():
            a = np.asarray(Image.open(data / tasks[i]["image"]).convert("RGB")).astype(int)
            b = np.asarray(Image.open(ref).convert("RGB")).astype(int)
            if a.shape == b.shape:
                pixels[i] = (int((np.abs(a - b).max(axis=2) > 0).sum()), a.shape[0] * a.shape[1])
    content = {i: w for i, w in drift.items() if w != "pixels"}
    edge = sorted(i for i, w in drift.items() if w == "pixels")
    ok = same_all and not content and len(edge) <= max_drift * len(tasks)

    w = max(len(r["model"]) for r in rows)
    lines = [f"{'model':<{w}}  {'graded':>6}  {'accuracy [95% CI]':<18}  verdicts equal to published"] + \
            [f"{r['model']:<{w}}  {r['replayed']:>6}  {r['accuracy']:<18}  {r['equal']}/{r['compared']}" for r in rows]
    lines.append("")
    lines.append(f"scene and prompt: identical for {len(tasks) - len(content)}/{len(tasks)} tasks"
                 + (f"; DIFFERENT, not graded: {', '.join(sorted(content))}" if content else ""))
    if edge:
        measured = [f"{i} {pixels[i][0]} px" for i in edge if i in pixels]
        lines.append(f"pixels: identical for {len(tasks) - len(drift)}/{len(tasks)}; {len(edge)} differ only at "
                     f"anti-aliased edges (limit {max_drift:.0%})")
        if measured:
            worst = max(pixels[i][0] / pixels[i][1] for i in pixels)
            lines.append(f"  measured against the sample's images: {', '.join(measured[:3])}"
                         + (", ..." if len(measured) > 3 else "") + f" (at most {worst:.3%} of an image)")
    else:
        lines.append(f"pixels: identical for all {len(tasks)} tasks")
    lines.append(f"no API key, no model call; {time.time() - t0:.0f} s; RESULT " + ("PASS" if ok else "FAIL"))
    width = max(map(len, lines)) + 4
    print("\n+" + "-" * width + "+\n" + "\n".join(f"|  {x:<{width - 2}}|" for x in lines) + "\n+" + "-" * width + "+")
    report = {"tasks": len(tasks), "models": rows, "scene_or_prompt_differs": content, "pixels_differ": edge,
              "pixels_measured": {i: {"differing": d, "of": n} for i, (d, n) in pixels.items()},
              "max_drift": max_drift, "pass": ok}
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
