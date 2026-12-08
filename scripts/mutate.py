"""Mutation testing of the source code: seed one realistic defect at a time, the test suite must catch it.

Each mutant is a single-line change to a verifier, an ambiguity filter, the grader, the statistics or the
pipeline. For every mutant the script copies the package and tests into a fresh temporary folder, applies the
change there (the working tree is never touched), runs the tests that cover that code, and records whether
they failed ("killed") or still passed ("survived"). A surviving mutant is a hole in the test suite.

Complements scripts/mutation_report.py, which mutates the *data* (wrong labels, wrong images).

Usage:
    python scripts/mutate.py                       # all mutants, 4 in parallel
    python scripts/mutate.py --jobs 8 --only G3,S1
    python scripts/mutate.py --min-kill-rate 1.0   # exit 1 if any mutant survives (used by CI)
    python scripts/mutate.py --md docs/evidence/mutants.md --json docs/evidence/mutants.json
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

V = "test_verifier_catches_wrong_answers"
R = "test_every_task_reverifies_from_pixels"


@dataclass
class Mutant:
    id: str
    file: str
    old: str
    new: str
    what: str
    tests: str  # pytest -k expression selecting the covering tests


MUTANTS = [
    # --- independent verifiers: a broken second code path must be noticed ---
    Mutant("V1", "vtf/generators/base.py", "return abs(float(a) - float(b)) <= tolerance + 1e-9",
           "return abs(float(a) - float(b)) <= tolerance + 5", "numeric answer check accepts answers 5 off",
           "answers_match"),
    Mutant("V2", "vtf/generators/base.py", "return min(da, 720 - da) <= tolerance",
           "return min(da, 720 - da) <= tolerance + 60", "time answer check accepts an hour off", "answers_match"),
    Mutant("V3", "vtf/generators/bar_chart.py", "if px_err > 3:", "if px_err > 300:",
           "bar verifier tolerates bars drawn at the wrong length", "bar_length_mismatch"),
    Mutant("V4", "vtf/generators/crowd.py", "kind = \"dot\" if ratio > 0.8 else", "kind = \"dot\" if ratio > 0.4 else",
           "crowd re-detector calls squares circles", "crowd_detector"),
    Mutant("V5", "vtf/generators/shapes.py", "shape = \"circle\" if ratio > 0.82 else",
           "shape = \"circle\" if ratio > 0.52 else", "shape re-detector calls squares circles", "shapes_detector"),
    Mutant("V6", "vtf/generators/graph.py", "adj = [pair for pair, f in frac.items() if f >= 0.9]",
           "adj = [pair for pair, f in frac.items() if f >= 0.0]", "graph verifier sees an edge between every pair",
           "graph_reads_its_edges"),
    Mutant("V7", "vtf/generators/wires.py", "return Verdict(derived == qa.answer, derived",
           "return Verdict(True, derived", "wire verifier accepts any answer", "wire_verifier"),
    Mutant("V8", "vtf/generators/table.py", "if meta[\"overflow_cells\"]:", "if False:",
           "table verifier ignores text that overflows its cell", "table_overflow"),
    Mutant("V9", "vtf/generators/crowd.py", "if len(det) != len(p[\"objects\"]):", "if False:",
           "crowd verifier skips the recount of all objects", "crowd_recount"),
    # --- ambiguity filters: each guards a failure mode found in an audit ---
    Mutant("A1", "vtf/generators/clock.py", "if min(diff, 360 - diff) < (12 if p[\"difficulty\"] <= 5 else 25):",
           "if min(diff, 360 - diff) < (0 if p[\"difficulty\"] <= 5 else 0):", "clock filter allows overlapping hands",
           "overlapping_hands"),
    Mutant("A2", "vtf/generators/clock.py", "if min(err, 360 - err) < 6:", "if min(err, 360 - err) < 0:",
           "clock filter allows hand-swappable times", "hand_swappable"),
    Mutant("A3", "vtf/generators/clock.py", "if qa.qtype == \"hour\" and p[\"minute\"] >= 55:",
           "if qa.qtype == \"hour\" and p[\"minute\"] >= 60:", "hour question allowed at :55 and later",
           "hour_question_near"),
    Mutant("A4", "vtf/generators/bar_chart.py", "if qa.qtype == \"argmax\" and (s[0] - s[1]) * u < MIN_PX:",
           "if qa.qtype == \"argmax\" and (s[0] - s[1]) * u < 0:", "bar filter allows a near-tie for the top bar",
           "indistinguishable_bars"),
    Mutant("A5", "vtf/generators/crowd.py", "if qa.answer == 0:", "if qa.answer == -1:",
           "crowd filter allows zero-count questions", "zero_count"),
    Mutant("A6", "vtf/generators/shapes.py", "if len(a) > 1 and a[0] < 1.25 * a[1]:",
           "if len(a) > 1 and a[0] < 1.0 * a[1]:", "shapes filter allows a near-tie for the largest shape",
           "largest_shape"),
    Mutant("A7", "vtf/generators/shapes.py", "if abs(a[\"x\"] - b[\"x\"]) < 25:", "if abs(a[\"x\"] - b[\"x\"]) < 0:",
           "shapes filter allows left/right questions on vertically aligned shapes", "horizontal_separation"),
    Mutant("A8", "vtf/generators/table.py", "if s[0] == s[1]:", "if s[0] == s[1] + 1e9:",
           "table filter allows ties in a combined score", "table_ties"),
    Mutant("A9", "vtf/generators/graph.py", "if pair not in edges and f >= 0.5:",
           "if pair not in edges and f >= 2.0:", "graph filter allows non-edges that look drawn", "phantom_edge"),
    Mutant("A10", "vtf/generators/wires.py", "if np.hypot(*(x - y)) < 18:", "if np.hypot(*(x - y)) < 0:",
           "wire filter allows bunched crossings", "crossings_must_not_bunch"),
    # --- grader: no LLM judge, so these rules decide every score ---
    Mutant("G1", "vtf/grading.py", "return (len(hits) == 1 and _norm(hits[0]) == g), pred",
           "return (len(hits) >= 1 and _norm(hits[0]) == g), pred", "enum grader accepts hedged answers (\"A or B\")",
           "test_grade"),
    Mutant("G2", "vtf/grading.py", "return min(d, 720 - d) <= tol, pred", "return d <= tol, pred",
           "time grader forgets that 11:58 and 12:02 are 4 minutes apart", "test_grade"),
    Mutant("G3", "vtf/grading.py", "return (v is not None and abs(v - float(gold)) <= tol + 1e-9), v",
           "return (v is not None and abs(v - float(gold)) <= tol + 1), v", "numeric grader accepts off-by-one",
           "test_grade"),
    Mutant("G4", "vtf/grading.py", "if s.startswith(\"no\") or s.startswith(\"false\"):\n        return False",
           "if s.startswith(\"no\") or s.startswith(\"false\"):\n        return True", "\"no ...\" graded as true",
           "test_grade"),
    Mutant("G5", "vtf/grading.py", "for cand in [t] + re.findall(r\"\\{[^{}]*\\\"answer\\\"[^{}]*\\}\", t)[::-1]:",
           "for cand in [t] + re.findall(r\"\\{[^{}]*\\\"answer\\\"[^{}]*\\}\", t):",
           "parser takes the first JSON answer in a reasoned reply instead of the final one", "reasoned_reply"),
    # --- statistics behind every reported interval and p-value ---
    Mutant("S1", "vtf/stats.py", "def wilson(k: int, n: int, z: float = 1.96)", "def wilson(k: int, n: int, z: float = 1.64)",
           "Wilson interval at 90% instead of 95%", "wilson"),
    Mutant("S2", "vtf/stats.py", "return min(1.0, sum(p(a) for a in range(lo, hi + 1) if p(a) <= obs * (1 + 1e-9)))",
           "return min(1.0, sum(p(a) for a in range(lo, hi + 1) if p(a) < obs))", "Fisher test drops the observed table",
           "fisher"),
    # --- pipeline ---
    Mutant("P1", "vtf/evaluate.py", "answered = [r for r in results if r[\"error\"] is None]",
           "answered = list(results)", "failed API calls counted as wrong answers", "errored_calls"),
    Mutant("P2", "vtf/models.py", "a = rng.choice(task[\"choices\"])", "a = task[\"answer\"]",
           "random baseline peeks at the gold answer", "random_baseline"),
    Mutant("P3", "vtf/factory.py", "if seen_images is not None and sha256_file(img_path) in seen_images:",
           "if False:", "duplicate images allowed into a dataset", "duplicate"),
    Mutant("P4", "vtf/validate.py", "if sha256_file(img) != t[\"image_sha256\"]:", "if False:",
           "validator ignores an image that changed on disk", "validate_detects"),
    Mutant("P5", "vtf/models.py", "return self.inner.answer(None, prompt + BLIND_NOTE, task)",
           "return self.inner.answer(image_path, prompt + BLIND_NOTE, task)", "blind control leaks the image to the model",
           "blind_control"),
    Mutant("R1", "vtf/evaluate.py", 'if pixel_sha256(data / t["image"])[:16] != rec["pixels"]:', "if False:",
           "replay ignores a changed image", "replay"),
    Mutant("R2", "vtf/evaluate.py", "if replay is not None:  # keyless", "if False:  # keyless",
           "replay mode calls the model instead of the recorded replies", "replay"),
    Mutant("R3", "vtf/validate.py", "(encoding_only if same else det_fail).append(t[\"id\"])",
           "encoding_only.append(t[\"id\"])", "determinism check calls changed pixels a compression difference",
           "determinism_tells"),
    Mutant("R4", "vtf/util.py", "return ImageFont.truetype(str(path), size, layout_engine=ImageFont.Layout.BASIC)",
           "return ImageFont.truetype(str(path), size)", "text layout depends on whether libraqm is installed",
           "text_layout"),
]


def run_one(m: Mutant, timeout: int) -> dict:
    t0 = time.time()
    with tempfile.TemporaryDirectory(prefix=f"vtf-mut-{m.id}-") as d:
        for sub in ("vtf", "tests"):
            shutil.copytree(ROOT / sub, Path(d) / sub, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "pyproject.toml", d)
        if m.id != "BASE":
            f = Path(d) / m.file
            src = f.read_text()
            if src.count(m.old) != 1:
                return {**asdict(m), "status": "error", "detail": f"pattern found {src.count(m.old)} times", "seconds": 0}
            f.write_text(src.replace(m.old, m.new))
        env = {**os.environ, "PYTHONPATH": d, "MPLBACKEND": "Agg", "PYTHONDONTWRITEBYTECODE": "1"}
        # the playground and parity tests need samples/ and a browser or Node; they guard the site, not the factory
        cmd = [sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "-k", m.tests,
               "--ignore", "tests/test_playground.py", "--ignore", "tests/test_grade_parity.py", "tests"]
        try:
            p = subprocess.run(cmd, cwd=d, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {**asdict(m), "status": "killed", "detail": "timeout", "seconds": round(time.time() - t0, 1)}
    tail = (p.stdout.strip().splitlines() or [""])[-1]
    if p.returncode == 5:  # no tests selected: the mutant is not covered at all
        status = "uncovered"
    elif m.id == "BASE":
        status = "pass" if p.returncode == 0 else "fail"
    else:
        status = "survived" if p.returncode == 0 else "killed"
    return {**asdict(m), "status": status, "detail": tail, "seconds": round(time.time() - t0, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--only", help="comma list of mutant ids")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--min-kill-rate", type=float, default=0.0)
    ap.add_argument("--json")
    ap.add_argument("--md")
    a = ap.parse_args()
    ms = [m for m in MUTANTS if not a.only or m.id in a.only.split(",")]
    # sanity: the unmutated copy must pass every selected test, otherwise "killed" means nothing
    base = run_one(Mutant("BASE", "", "", "", "no mutation", " or ".join(sorted({m.tests for m in ms}))), a.timeout)
    if base["status"] != "pass":
        print("baseline copy does not pass its tests:", base["detail"])
        return 2
    t0 = time.time()
    with ThreadPoolExecutor(a.jobs) as ex:
        res = list(ex.map(lambda m: run_one(m, a.timeout), ms))
    killed = sum(r["status"] == "killed" for r in res)
    rate = killed / len(res)
    for r in res:
        print(f"{r['id']:>4}  {r['status']:<9} {r['seconds']:>6}s  {r['what']}")
    print(f"\n{killed}/{len(res)} mutants killed ({rate:.0%}) in {time.time() - t0:.0f}s")
    for f in (a.json, a.md):
        if f:
            Path(f).parent.mkdir(parents=True, exist_ok=True)
    if a.json:
        Path(a.json).write_text(json.dumps({"killed": killed, "total": len(res), "mutants": res}, indent=1))
    if a.md:
        lines = ["# Source mutation testing", "",
                 f"`python scripts/mutate.py` seeds {len(res)} single-line defects, one at a time, into a temporary "
                 "copy of the code and runs the tests that cover it. A mutant is **killed** when a test fails.", "",
                 f"**Result: {killed}/{len(res)} killed.**", "",
                 "| id | file | defect | result |", "|---|---|---|---|"]
        lines += [f"| {r['id']} | `{r['file']}` | {r['what']} | {r['status']} |" for r in res]
        Path(a.md).write_text("\n".join(lines) + "\n")
    return 0 if rate >= a.min_kill_rate else 1


if __name__ == "__main__":
    sys.exit(main())
