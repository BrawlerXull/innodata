"""Command-line entry point:  python -m vtf <command> ..."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from vtf.generators import REGISTRY


def load_dotenv(path: str = ".env") -> list[str]:
    """Read KEY=value lines from ./.env into the environment (see .env.example). Variables already set win."""
    p = Path(path)
    if not p.is_file():
        return []
    loaded = []
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.removeprefix("export ").split("=", 1)
        k, v = k.strip(), v.strip().strip("'\"")
        if k and v and k not in os.environ:
            os.environ[k] = v
            loaded.append(k)
    return loaded


def main(argv=None):
    load_dotenv()
    ap = argparse.ArgumentParser(prog="vtf", description="Visual Task Factory: verified visual QA tasks for VLM evaluation")
    sub = ap.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("generate", help="generate a verified dataset")
    g.add_argument("--out", required=True)
    g.add_argument("--n", type=int, default=500)
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--generators", help=f"comma list from {sorted(REGISTRY)}")
    g.add_argument("--levels", type=int, default=7, help="number of difficulty levels to cycle through (max 7)")

    v = sub.add_parser("validate", help="re-verify every task from pixels and check determinism")
    v.add_argument("--data", required=True)
    v.add_argument("--regen", type=int, default=50, help="how many slots to regenerate for the determinism check")
    v.add_argument("--out", help="where to write the report (default: <data>/validation.json)")

    e = sub.add_parser("eval", help="evaluate a model on a dataset")
    e.add_argument("--data", required=True)
    e.add_argument("--model", required=True, help="oracle | random | claude-code | claude | openai | gemini | ollama")
    e.add_argument("--model-id")
    e.add_argument("--effort", help="Claude effort level: low | medium | high | xhigh | max")
    e.add_argument("--prompt-style", default="direct", choices=["direct", "reason"],
                   help="direct = answer only (default); reason = step by step, then the answer")
    e.add_argument("--blind", action="store_true",
                   help="blind control: withhold the image, so the score shows what the question text alone gives away")
    e.add_argument("--max-calls", type=int, help="spending cap: at most this many new (uncached) model calls")
    e.add_argument("--replay", metavar="DIR",
                   help="no key, no model calls: grade the replies recorded in DIR (e.g. samples/replay); "
                        "exits 2 if any task's image or prompt differs from the one the reply was recorded on")
    e.add_argument("--limit", type=int)
    e.add_argument("--workers", type=int, default=4)
    e.add_argument("--generators")
    e.add_argument("--difficulties", help="comma list of levels to evaluate, e.g. 5,6,7")
    e.add_argument("--qtypes", help="comma list of question types to evaluate")
    e.add_argument("--per-qtype", type=int, help="evaluate only the N hardest tasks of each question type")
    e.add_argument("--per-cell", type=int, help="evaluate the first N tasks of every generator x difficulty cell")

    r = sub.add_parser("report", help="build the HTML report")
    r.add_argument("--data", required=True)

    x = sub.add_parser("export", help="export a small self-contained sample of a run (report, evidence, results, images)")
    x.add_argument("--data", required=True)
    x.add_argument("--out", default="samples")
    x.add_argument("--per-cell", type=int, default=2, help="tasks per generator x level to include")

    au = sub.add_parser("audit", help="write a page for checking a random sample of labels by eye")
    au.add_argument("--data", required=True)
    au.add_argument("--n", type=int, default=50)
    au.add_argument("--seed", type=int, default=0)

    asum = sub.add_parser("audit-summary", help="summarise an audit.json downloaded from the audit page")
    asum.add_argument("--file", required=True)

    sw = sub.add_parser("sweep", help="controlled experiment: vary one generator knob, evaluate models at each value")
    sw.add_argument("--out", required=True)
    sw.add_argument("--generator", required=True)
    sw.add_argument("--param", required=True, help="knob to vary, e.g. n (crowd) or truncated (bar_chart)")
    sw.add_argument("--values", required=True, help="comma list, e.g. 10,40,80,150 or false,true")
    sw.add_argument("--n-per", type=int, default=12, help="tasks per value")
    sw.add_argument("--level", type=int, default=7)
    sw.add_argument("--qtypes", help="only ask these question types")
    sw.add_argument("--fixed", help="extra fixed knobs, e.g. high_band=true")
    sw.add_argument("--models", default="",
                    help="comma list of model[:model-id][+prompt-style], e.g. claude-code:haiku,claude-code:haiku+reason")
    sw.add_argument("--seed", type=int, default=11)
    sw.add_argument("--workers", type=int, default=8)

    bd = sub.add_parser("boundary", help="adaptive search for the knob value where a model's accuracy crosses a target")
    bd.add_argument("--out", required=True, help="folder for points (reuse a sweep folder to share cached points)")
    bd.add_argument("--generator", required=True)
    bd.add_argument("--param", required=True)
    bd.add_argument("--lo", type=int, required=True)
    bd.add_argument("--hi", type=int, required=True)
    bd.add_argument("--max-value", type=int, help="widen the range up to this value if still above target at --hi")
    bd.add_argument("--target", type=float, default=0.5)
    bd.add_argument("--tol", type=int, default=10)
    bd.add_argument("--model", required=True, help="model[:model-id][+prompt-style], e.g. claude-code:haiku+reason")
    bd.add_argument("--n-per", type=int, default=12)
    bd.add_argument("--level", type=int, default=7)
    bd.add_argument("--seed", type=int, default=11)
    bd.add_argument("--workers", type=int, default=8)

    dg = sub.add_parser("docs", help="regenerate the results tables in README.md / docs/TECHNICAL.md from the data")
    dg.add_argument("--data", default="data/demo")

    rs = sub.add_parser("rescore", help="re-grade stored model replies with the current grader (no model calls)")
    rs.add_argument("--data", required=True)

    rp = sub.add_parser("reproduce", help="no key: regenerate the reference run and re-grade every recorded Claude reply")
    rp.add_argument("--data", default="data/reproduce", help="dataset folder; generated from the reference config if missing")
    rp.add_argument("--replay", default="samples/replay")
    rp.add_argument("--expected", default="samples/results", help="published results to compare verdicts with")
    rp.add_argument("--manifest", default="samples/manifest.json", help="reference config (n, seed, levels)")
    rp.add_argument("--max-drift", type=float, default=0.10,
                    help="largest share of tasks whose pixels may differ at anti-aliased edges on this platform")

    tu = sub.add_parser("tui", help="terminal dashboard: browse tasks, images, every model's reply and its failure mode")
    tu.add_argument("--data", default="samples")
    tu.add_argument("--once", action="store_true", help="print one snapshot and exit (CI, pipes, Windows consoles)")
    tu.add_argument("--task", help="start on this task id")
    tu.add_argument("--tab", default="image", choices=["image", "answers", "evidence", "run"])
    tu.add_argument("--wrong", action="store_true", help="start on the tasks some model got wrong")
    tu.add_argument("--width", type=int)
    tu.add_argument("--height", type=int)
    tu.add_argument("--svg", help="save the snapshot as an SVG screenshot")

    dx = sub.add_parser("diagnose", help="attribute every wrong answer to a failure mode, by code")
    dx.add_argument("--data", required=True)
    dx.add_argument("--json", help="also write the breakdown to this file")

    d = sub.add_parser("demo", help="offline end-to-end run: generate, validate, baseline evals, report")
    d.add_argument("--out", default="data/demo")
    d.add_argument("--quick", action="store_true", help="98 tasks (2 per generator x level) instead of 980: ~15 s")
    d.add_argument("--n", type=int, default=980)
    d.add_argument("--seed", type=int, default=7)

    a = ap.parse_args(argv)
    gens = a.generators.split(",") if getattr(a, "generators", None) else None

    if a.cmd == "generate":
        from vtf.factory import generate
        generate(a.out, a.n, a.seed, gens, levels=a.levels)
    elif a.cmd == "validate":
        from vtf.validate import validate
        validate(a.data, a.regen, a.out)
    elif a.cmd == "eval":
        from vtf.evaluate import run_eval
        from vtf.models import make_model
        diffs = [int(x) for x in a.difficulties.split(",")] if a.difficulties else None
        qts = a.qtypes.split(",") if a.qtypes else None
        model = make_model(a.model, a.model_id, a.effort, a.prompt_style, blind=a.blind, recorded=bool(a.replay))
        run_eval(a.data, model, a.limit, a.workers, gens, diffs, qts, a.per_qtype, a.per_cell, a.max_calls, a.replay)
    elif a.cmd == "report":
        from vtf.report import build_report
        build_report(a.data)
    elif a.cmd == "export":
        from vtf.export import export_samples
        export_samples(a.data, a.out, a.per_cell)
    elif a.cmd == "audit":
        from vtf.audit import build_audit
        build_audit(a.data, a.n, a.seed)
    elif a.cmd == "audit-summary":
        from vtf.audit import summarize_audit
        summarize_audit(a.file)
    elif a.cmd == "sweep":
        from vtf.sweep import parse_value, run_sweep
        fixed = dict((kv.split("=")[0], parse_value(kv.split("=")[1])) for kv in a.fixed.split(",")) if a.fixed else None
        from vtf.models import parse_model_spec
        models = [(lambda n, i, st: (n, i, None, st))(*parse_model_spec(m)) for m in a.models.split(",") if m]
        run_sweep(a.out, a.generator, a.param, [parse_value(v) for v in a.values.split(",")], a.n_per, a.seed,
                  a.level, a.qtypes.split(",") if a.qtypes else None, fixed, models, a.workers)
    elif a.cmd == "boundary":
        from vtf.models import parse_model_spec
        from vtf.sweep import find_boundary
        name, mid, st = parse_model_spec(a.model)
        find_boundary(a.out, a.generator, a.param, a.lo, a.hi, (name, mid, None, st), a.target, a.tol, a.max_value,
                      a.n_per, a.seed, a.level, workers=a.workers)
    elif a.cmd == "docs":
        from vtf.docsgen import update_docs
        update_docs(a.data)
    elif a.cmd == "rescore":
        from vtf.evaluate import rescore
        rescore(a.data)
    elif a.cmd == "reproduce":
        from vtf.evaluate import reproduce
        reproduce(a.data, a.replay, a.expected, a.manifest, a.max_drift)
    elif a.cmd == "tui":
        from vtf.tui import tui
        tui(a.data, a.once, a.task, a.tab, 1 if a.wrong else 0, a.width, a.height, a.svg)
    elif a.cmd == "diagnose":
        from vtf.diagnose import diagnose
        diagnose(a.data, a.json)
    elif a.cmd == "demo":
        run_demo(a.out, 98 if a.quick else a.n, a.seed)


def run_demo(out: str, n: int, seed: int) -> dict:
    """generate -> validate -> oracle and random baselines -> report, then a one-screen summary."""
    import time

    from vtf.evaluate import run_eval
    from vtf.factory import generate
    from vtf.models import make_model
    from vtf.report import build_report
    from vtf.validate import validate

    t0 = time.time()
    generate(out, n, seed)
    v = validate(out, min(50, n))
    acc = {m: run_eval(out, make_model(m))["accuracy"] for m in ("oracle", "random")}
    build_report(out)
    ok = (v["reverification_pass_rate"] == 1.0 and not v["determinism_failures"] and not v["image_hash_mismatches"]
          and not v.get("determinism_pixel_drift"))  # one machine: every regenerated pixel must match
    det_ok = v["determinism_checked"] - len(v["determinism_failures"]) - len(v.get("determinism_pixel_drift", {}))
    lines = [
        f"tasks generated          {v['tasks']}  ({v['rejected_candidates']} ambiguous or unverifiable candidates rejected)",
        f"re-verified from pixels  {v['tasks'] - len(v['reverification_failures'])}/{v['tasks']}",
        f"determinism              {det_ok}/{v['determinism_checked']}"
        f" regenerated with identical pixels ({v.get('determinism_byte_identical', '?')} also byte-identical)",
        f"oracle / random          {acc['oracle']}  /  {acc['random']}",
        f"report                   {out}/report/index.html",
        f"time                     {time.time() - t0:.0f} s",
        "RESULT                   " + ("PASS" if ok else "FAIL"),
    ]
    w = max(map(len, lines)) + 4
    print("\n+" + "-" * w + "+\n" + "\n".join(f"|  {s:<{w - 2}}|" for s in lines) + "\n+" + "-" * w + "+")
    if not ok:
        raise SystemExit(1)
    return v


if __name__ == "__main__":
    main()
