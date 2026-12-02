"""Command-line entry point:  python -m vtf <command> ..."""
from __future__ import annotations

import argparse

from vtf.generators import REGISTRY


def main(argv=None):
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

    e = sub.add_parser("eval", help="evaluate a model on a dataset")
    e.add_argument("--data", required=True)
    e.add_argument("--model", required=True, help="oracle | random | claude-code | claude | openai | gemini | ollama")
    e.add_argument("--model-id")
    e.add_argument("--effort", help="Claude effort level: low | medium | high | xhigh | max")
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

    d = sub.add_parser("demo", help="offline end-to-end run: generate, validate, baseline evals, report")
    d.add_argument("--out", default="data/demo")
    d.add_argument("--n", type=int, default=980)
    d.add_argument("--seed", type=int, default=7)

    a = ap.parse_args(argv)
    gens = a.generators.split(",") if getattr(a, "generators", None) else None

    if a.cmd == "generate":
        from vtf.factory import generate
        generate(a.out, a.n, a.seed, gens, levels=a.levels)
    elif a.cmd == "validate":
        from vtf.validate import validate
        validate(a.data, a.regen)
    elif a.cmd == "eval":
        from vtf.evaluate import run_eval
        from vtf.models import make_model
        diffs = [int(x) for x in a.difficulties.split(",")] if a.difficulties else None
        qts = a.qtypes.split(",") if a.qtypes else None
        run_eval(a.data, make_model(a.model, a.model_id, a.effort), a.limit, a.workers, gens, diffs, qts, a.per_qtype, a.per_cell)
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
    elif a.cmd == "demo":
        from vtf.evaluate import run_eval
        from vtf.factory import generate
        from vtf.models import make_model
        from vtf.report import build_report
        from vtf.validate import validate
        generate(a.out, a.n, a.seed)
        validate(a.out, 50)
        for m in ("oracle", "random"):
            run_eval(a.out, make_model(m))
        build_report(a.out)


if __name__ == "__main__":
    main()
