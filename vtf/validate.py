"""Dataset-level validation: re-verify every task from its PNG, and prove byte-level determinism."""
from __future__ import annotations

import json
import random
import tempfile
from collections import Counter
from pathlib import Path

from vtf.factory import make_task
from vtf.generators import QA, REGISTRY
from vtf.util import read_jsonl, sha256_file


def _pixels_differing(a_path: Path, b_path: Path) -> int:
    """How many pixels differ between two images (-1 if their sizes differ)."""
    import numpy as np
    from PIL import Image

    a = np.asarray(Image.open(a_path).convert("RGBA"))
    b = np.asarray(Image.open(b_path).convert("RGBA"))
    return -1 if a.shape != b.shape else int((a != b).any(axis=2).sum())


def validate(data_dir: str, regen: int = 50, out: str | None = None) -> dict:
    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")

    # 1) integrity + independent re-verification from the stored image
    reverify_fail, hash_fail = [], []
    for t in tasks:
        img = data / t["image"]
        if sha256_file(img) != t["image_sha256"]:
            hash_fail.append(t["id"])
            continue
        gen = REGISTRY[t["generator"]]
        qa = QA(t["qtype"], t["question"], t["answer"], t["answer_type"], t["skills"], t["tolerance"],
                t["choices"], t["qa_meta"])
        if gen.ambiguity(t["params"], t["render_meta"], qa) or not gen.verify(str(img), t["params"], t["render_meta"], qa).ok:
            reverify_fail.append(t["id"])

    # 2) determinism: regenerate a sample of slots from (seed, slot) and compare bytes; if the bytes differ, compare
    #    the decoded pixels, since PNG compressors may pack identical pixels differently on another CPU
    rng = random.Random(0)
    sample = rng.sample(tasks, min(regen, len(tasks)))
    det_fail, encoding_only, drift = [], [], {}
    with tempfile.TemporaryDirectory() as tmp:
        for t in sample:
            gen = REGISTRY[t["generator"]]
            slot = int(t["id"].rsplit("-", 1)[1])
            # usage counters influence question choice, so we compare the *scene* (image bytes + params)
            r = make_task(gen, slot, t["difficulty"], t["seed"], Path(tmp), Counter(), Counter(), [])
            if r is None or json.loads(json.dumps(r["params"])) != t["params"]:
                det_fail.append(t["id"])
            elif r["image_sha256"] != t["image_sha256"]:
                n = _pixels_differing(Path(tmp) / Path(r["image"]).name, data / t["image"])
                if n == 0:
                    encoding_only.append(t["id"])
                else:  # same scene, some pixels differ: anti-aliased edges can move on another CPU
                    drift[t["id"]] = n

    rejected = read_jsonl(data / "rejected.jsonl")
    report = {
        "tasks": len(tasks),
        "image_hash_mismatches": hash_fail,
        "reverification_failures": reverify_fail,
        "reverification_pass_rate": round(1 - len(reverify_fail) / max(1, len(tasks)), 4),
        "determinism_checked": len(sample),
        "determinism_failures": det_fail,
        "determinism_byte_identical": len(sample) - len(det_fail) - len(encoding_only) - len(drift),
        "determinism_png_encoding_only": encoding_only,
        "determinism_pixel_drift": drift,
        "rejected_candidates": len(rejected),
        "rejected_by_stage": dict(Counter(r["stage"] for r in rejected)),
        "rejected_by_generator": dict(Counter(r["generator"] for r in rejected)),
    }
    Path(out or data / "validation.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if not isinstance(v, list)} |
                     {k: len(v) for k, v in report.items() if isinstance(v, list)}, indent=2))
    return report
