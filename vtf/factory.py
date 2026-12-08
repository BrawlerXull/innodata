"""The task factory: sample -> render -> question -> ambiguity filter -> independent verify -> keep."""
from __future__ import annotations

import json
import os
import platform
import random
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
import numpy
import PIL

from vtf.generators import REGISTRY
from vtf.util import derive_seed, sha256_file, write_jsonl

MAX_ATTEMPTS = 40


def _env() -> dict:
    return {"python": platform.python_version(), "numpy": numpy.__version__,
            "matplotlib": matplotlib.__version__, "pillow": PIL.__version__}


def make_task(gen, slot: int, difficulty: int, seed: int, img_dir: Path, usage: Counter,
              bool_balance: Counter, rejected: list, seen_images: set | None = None,
              only_qtypes: set | None = None) -> dict | None:
    tid = f"{gen.name}-{slot:05d}"
    img_path = img_dir / f"{tid}.png"
    for attempt in range(MAX_ATTEMPTS):
        s = derive_seed(seed, gen.name, slot, attempt)
        rng = random.Random(s)
        base = {"slot": slot, "generator": gen.name, "difficulty": difficulty, "attempt": attempt}
        try:
            params = gen.sample(rng, difficulty)
        except ValueError as e:
            rejected.append({**base, "stage": "sample", "reason": str(e)})
            continue
        meta = gen.render(params, str(img_path))
        if seen_images is not None and sha256_file(img_path) in seen_images:
            rejected.append({**base, "stage": "duplicate", "reason": "identical image already in dataset"})
            continue
        sa = gen.scene_ambiguity(str(img_path), params, meta)
        if sa:
            rejected.append({**base, "stage": "scene_ambiguity", "reason": sa})
            continue
        qas = gen.questions(params, meta, rng)
        rng.shuffle(qas)
        if only_qtypes:
            qas = [q for q in qas if q.qtype in only_qtypes]
        elif difficulty >= 6:
            qas = [q for q in qas if q.qtype in gen.hard_qtypes] or qas

        def priority(qa):
            pen = 0.0
            if qa.answer_type == "bool":
                pen = 0.6 if bool_balance[(gen.name, qa.answer)] > bool_balance[(gen.name, not qa.answer)] else 0.0
            return usage[(gen.name, qa.qtype)] + pen

        for qa in sorted(qas, key=priority):
            amb = gen.ambiguity(params, meta, qa)
            if amb:
                rejected.append({**base, "stage": "ambiguity", "qtype": qa.qtype, "reason": amb})
                continue
            v = gen.verify(str(img_path), params, meta, qa)
            if not v.ok:
                rejected.append({**base, "stage": "verify", "qtype": qa.qtype,
                                 "reason": v.detail or "derived != stored", "derived": repr(v.derived),
                                 "stored": repr(qa.answer)})
                continue
            usage[(gen.name, qa.qtype)] += 1
            if qa.answer_type == "bool":
                bool_balance[(gen.name, qa.answer)] += 1
            return {
                "id": tid, "generator": gen.name, "difficulty": difficulty, "seed": seed, "attempt": attempt,
                "image": f"images/{tid}.png", "image_sha256": sha256_file(img_path),
                "qtype": qa.qtype, "question": qa.question, "answer": qa.answer,
                "answer_type": qa.answer_type, "tolerance": qa.tolerance, "choices": qa.choices,
                "skills": sorted(set(qa.skills)), "qa_meta": qa.meta,
                "params": params, "render_meta": meta,
                "verification": {"method": gen.verification, "passed": True, "derived": v.derived,
                                 "detail": v.detail},
            }
        rejected.append({**base, "stage": "no_valid_question", "reason": "all questions ambiguous or unverified"})
    return None


def generate(out: str, n: int, seed: int, generators: list[str] | None = None, quiet: bool = False,
             levels: int = 7) -> dict:
    out_p = Path(out)
    img_dir = out_p / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    gens = [REGISTRY[g] for g in (generators or list(REGISTRY))]
    tasks, rejected = [], []
    usage, bool_balance, seen = Counter(), Counter(), set()
    for i in range(n):
        gen = gens[i % len(gens)]
        d = 1 + (i // len(gens)) % levels
        t = make_task(gen, i, d, seed, img_dir, usage, bool_balance, rejected, seen)
        if t:
            tasks.append(t)
            seen.add(t["image_sha256"])
        if not quiet and (i + 1) % 50 == 0:
            print(f"  generated {i + 1}/{n}", flush=True)
    keep = {Path(t["image"]).name for t in tasks}
    for f in img_dir.iterdir():
        if f.name not in keep:
            f.unlink()
    write_jsonl(out_p / "tasks.jsonl", tasks)
    write_jsonl(out_p / "public_tasks.jsonl", [public_view(t) for t in tasks])
    write_jsonl(out_p / "rejected.jsonl", rejected)

    by_stage = Counter(r["stage"] for r in rejected)
    by_reason = defaultdict(Counter)
    for r in rejected:
        by_reason[r["generator"]][r["reason"].split(" (")[0][:60]] += 1
    manifest = {
        "config": {"n": n, "seed": seed, "levels": levels, "generators": [g.name for g in gens]},
        "environment": _env(),
        "counts": {"tasks": len(tasks), "slots": n, "rejections": len(rejected),
                   "rejections_by_stage": dict(by_stage)},
        "tasks_sha256": sha256_file(out_p / "tasks.jsonl"),
        "images": {t["id"]: t["image_sha256"] for t in tasks},
    }
    with open(out_p / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
    if not quiet:
        print(f"wrote {len(tasks)} tasks to {out_p} ({len(rejected)} rejected candidates: {dict(by_stage)})")
    return manifest


PUBLIC_FIELDS = ("id", "generator", "difficulty", "qtype", "question", "answer_type", "choices", "tolerance",
                 "skills", "image", "image_sha256")


def public_view(task: dict) -> dict:
    """What a model under test may see: the question and image, never the answer or the scene parameters."""
    return {k: task[k] for k in PUBLIC_FIELDS if k in task}


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)
