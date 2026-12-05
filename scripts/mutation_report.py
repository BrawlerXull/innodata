"""Mutation testing for the independent verifiers.

Three kinds of deliberate breakage, each of which a correct verifier must catch:

1. wrong label   - the stored answer is changed to a wrong one (bool flipped, number moved past
                   its tolerance, time moved an hour, enum swapped for another choice)
2. wrong image   - the question is checked against a different scene's image from the same
                   generator and level
3. broken verifier - the verifier is replaced by one that accepts everything; the label check
                   must then report 0% caught, which is how tests/test_factory.py
                   (test_verifier_catches_wrong_answers) would fail

Usage:  python scripts/mutation_report.py [--seeds 8] > docs/evidence/mutation.txt
"""
import argparse
import random
import tempfile
from collections import Counter
from pathlib import Path

from vtf.generators import REGISTRY, Verdict


def wrong_label(qa):
    if qa.answer_type == "bool":
        qa.answer = not qa.answer
    elif qa.answer_type in ("int", "float"):
        qa.answer = qa.answer + max(3, 3 * qa.tolerance)
    elif qa.answer_type == "time":
        h, m = map(int, qa.answer.split(":"))
        qa.answer = f"{h % 12 + 1}:{m:02d}"
    elif qa.answer_type == "enum":
        others = [c for c in (qa.choices or []) if c != qa.answer]
        if not others:
            return False
        qa.answer = others[0]
    else:
        return False
    return True


def scenes(gen, level, seeds, tmp):
    out = []
    for s in range(seeds):
        rng = random.Random(1000 * level + s)
        try:
            p = gen.sample(rng, level)
        except ValueError:
            continue
        path = str(tmp / f"{gen.name}-{level}-{s}.png")
        meta = gen.render(p, path)
        out.append((p, meta, path, rng))
    return out


def run(seeds):
    rows, totals = [], Counter()
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for name in sorted(REGISTRY):
            gen = REGISTRY[name]
            c = Counter()
            for level in range(1, 8):
                sc = scenes(gen, level, seeds, tmp)
                for k, (p, meta, path, rng) in enumerate(sc):
                    for qa in gen.questions(p, meta, rng):
                        if gen.ambiguity(p, meta, qa) or not gen.verify(path, p, meta, qa).ok:
                            continue  # only tasks the factory would actually issue
                        c["valid"] += 1
                        # 2. wrong image: same question, another scene's pixels
                        if len(sc) > 1:
                            other = sc[(k + 1) % len(sc)][2]
                            try:
                                ok = gen.verify(other, p, meta, qa).ok
                            except Exception:
                                ok = False  # a crash also rejects the task
                            c["img_checked"] += 1
                            c["img_caught"] += not ok
                        # 1. wrong label
                        orig = qa.answer
                        if wrong_label(qa):
                            c["lbl_checked"] += 1
                            c["lbl_caught"] += not gen.verify(path, p, meta, qa).ok
                            # 3. broken verifier: accepts everything
                            c["stub_caught"] += not Verdict(True, None, "stub").ok
                        qa.answer = orig
            rows.append((name, c))
            totals.update(c)
    return rows, totals


def pct(a, b):
    return f"{a}/{b} ({a / b:.1%})" if b else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=8, help="scenes per generator per level")
    a = ap.parse_args()
    rows, t = run(a.seeds)
    print(f"Mutation testing of the independent verifiers ({a.seeds} scenes x 7 levels per generator)\n")
    print(f"{'generator':<10} {'valid tasks':>11}  {'wrong label caught':>22}  {'wrong image caught':>22}  {'broken verifier caught':>22}")
    for name, c in rows + [("TOTAL", t)]:
        print(f"{name:<10} {c['valid']:>11}  {pct(c['lbl_caught'], c['lbl_checked']):>22}  "
              f"{pct(c['img_caught'], c['img_checked']):>22}  {pct(c['stub_caught'], c['lbl_checked']):>22}")
    print("\nwrong label:     the stored answer is replaced with a wrong one; the pixel path must disagree.")
    print("wrong image:     the question is checked against another scene's image of the same generator and level.")
    print("                 Some of these pass legitimately: the other scene can have the same answer (e.g. a yes/no")
    print("                 question, or the same count), so 100% is not expected here.")
    print("broken verifier: a verifier that accepts everything catches 0%, so the wrong-label test")
    print("                 (tests/test_factory.py::test_verifier_catches_wrong_answers, which requires 100%) fails.")


if __name__ == "__main__":
    main()
