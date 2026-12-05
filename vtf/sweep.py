"""Controlled experiments: vary one generator knob, hold everything else fixed, evaluate models at each value."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from vtf.evaluate import run_eval  # noqa: E402
from vtf.factory import make_task  # noqa: E402
from vtf.generators import REGISTRY  # noqa: E402
from vtf.models import make_model  # noqa: E402
from vtf.stats import display_name, fmt_acc, wilson  # noqa: E402
from vtf.util import derive_seed, read_jsonl, read_results, write_jsonl  # noqa: E402


def parse_value(v: str):
    if v.lower() in ("true", "false"):
        return v.lower() == "true"
    try:
        return int(v)
    except ValueError:
        try:
            return float(v)
        except ValueError:
            return v


def eval_point(out_p: Path, base, param: str, v, n_per: int, seed: int, level: int, qtypes, fixed,
               models, workers: int) -> dict:
    """Generate (or reuse) n_per tasks with `param` pinned to v, evaluate each model, return the point summary."""
    d = out_p / f"{param}={v}"
    (d / "images").mkdir(parents=True, exist_ok=True)
    gen = base.with_overrides(**{param: v}, **(fixed or {}))
    if not (d / "tasks.jsonl").exists():
        tasks, rejected, usage, bb, seen = [], [], Counter(), Counter(), set()
        for slot in range(n_per):
            t = make_task(gen, slot, level, derive_seed(seed, param, v), d / "images", usage, bb,
                          rejected, seen, set(qtypes) if qtypes else None)
            if t:
                t["sweep"] = {param: v, **(fixed or {})}
                tasks.append(t)
                seen.add(t["image_sha256"])
        write_jsonl(d / "tasks.jsonl", tasks)
        write_jsonl(d / "rejected.jsonl", rejected)
    tasks = read_jsonl(d / "tasks.jsonl")
    point = {"value": v, "tasks": len(tasks), "models": {}}
    for spec in models:
        m = make_model(*spec)
        run_eval(str(d), m, workers=workers)
        rs = read_results(d / "results" / f"{m.key}.jsonl")
        k = sum(r["correct"] for r in rs)
        num = [r for r in rs if isinstance(r["gold"], (int, float)) and not isinstance(r["gold"], bool)
               and isinstance(r["pred"], (int, float))]
        errs = [abs(float(r["pred"]) - float(r["gold"])) for r in num]
        rel = [abs(float(r["pred"]) - float(r["gold"])) / max(1.0, abs(float(r["gold"]))) for r in num]
        lo, hi = wilson(k, len(rs))
        point["models"][m.key] = {"name": display_name(m.key, rs), "n": len(rs), "correct": k,
                                  "accuracy": k / len(rs) if rs else None, "ci95": [lo, hi],
                                  "label": fmt_acc(k, len(rs)),
                                  "mean_abs_error": sum(errs) / len(errs) if errs else None,
                                  "mean_rel_error": sum(rel) / len(rel) if rel else None,
                                  # direction of numeric errors: systematic over- or under-counting
                                  "over": sum(1 for r in num if not r["correct"] and r["pred"] > r["gold"]),
                                  "under": sum(1 for r in num if not r["correct"] and r["pred"] < r["gold"])}
    return point


def run_sweep(out: str, generator: str, param: str, values: list, n_per: int = 12, seed: int = 11,
              level: int = 7, qtypes: list[str] | None = None, fixed: dict | None = None,
              models: list[tuple[str, str | None]] = (), workers: int = 8) -> dict:
    out_p = Path(out)
    out_p.mkdir(parents=True, exist_ok=True)
    base = REGISTRY[generator]
    summary = {"generator": generator, "param": param, "level": level, "qtypes": qtypes, "fixed": fixed or {},
               "n_per": n_per, "seed": seed, "points": []}
    for v in values:
        summary["points"].append(eval_point(out_p, base, param, v, n_per, seed, level, qtypes, fixed, models, workers))
    (out_p / "summary.json").write_text(json.dumps(summary, indent=2))
    summary["boundaries"] = [json.loads(f.read_text()) for f in sorted(out_p.glob("boundary_*.json"))]
    (out_p / "summary.json").write_text(json.dumps(summary, indent=2))
    plot_sweep(summary, out_p / "sweep.png")
    print(json.dumps({p["value"]: {k: v["label"] for k, v in p["models"].items()} for p in summary["points"]}, indent=2))
    return summary


def find_boundary(out: str, generator: str, param: str, lo: int, hi: int, model: tuple[str, str | None],
                  target: float = 0.5, tol: int = 10, max_value: int | None = None, n_per: int = 12,
                  seed: int = 11, level: int = 7, qtypes=None, fixed=None, workers: int = 8) -> dict:
    """Adaptive search for the knob value where a model's accuracy crosses `target` (bisection on an integer knob).

    Points are cached on disk (shared with `run_sweep` when `out` is the same folder), so repeated or
    overlapping searches only pay for new values.
    """
    out_p = Path(out)
    out_p.mkdir(parents=True, exist_ok=True)
    base = REGISTRY[generator]
    trace = []

    def acc(v):
        pt = eval_point(out_p, base, param, int(v), n_per, seed, level, qtypes, fixed, [model], workers)
        m = next(iter(pt["models"].values()))
        trace.append({"value": int(v), "accuracy": m["accuracy"], "ci95": m["ci95"], "n": m["n"], "name": m["name"]})
        print(f"  {m['name']}: {param}={v} -> {m['label']}", flush=True)
        return m["accuracy"]

    a_lo, a_hi = acc(lo), acc(hi)
    status = "bracketed"
    if a_lo < target:
        status = "below target already at lo"
        hi = lo
    else:
        while a_hi >= target and max_value and hi < max_value:  # widen until the model drops below target
            lo, a_lo = hi, a_hi
            hi = min(max_value, int(hi * 1.5))
            a_hi = acc(hi)
        if a_hi >= target:
            status = "never below target in range"
        else:
            while hi - lo > tol:
                mid = (lo + hi) // 2
                if acc(mid) >= target:
                    lo = mid
                else:
                    hi = mid
    res = {"generator": generator, "param": param, "target": target, "model": trace[0]["name"] if trace else None,
           "status": status, "last_at_or_above": lo, "first_below": hi if status == "bracketed" else None,
           "n_per": n_per, "trace": trace}
    key = make_model(*model).key
    (out_p / f"boundary_{key}.json").write_text(json.dumps(res, indent=2))
    print(json.dumps({k: v for k, v in res.items() if k != "trace"}, indent=2))
    return res


def plot_sweep(summary: dict, path: Path) -> None:
    from vtf.theme import INK3, NAVY, apply_mpl, model_color, model_dash

    apply_mpl()
    keys = sorted({k for p in summary["points"] for k in p["models"]})
    numeric = all(isinstance(p["value"], (int, float)) and not isinstance(p["value"], bool) for p in summary["points"])
    has_err = any(m.get("mean_rel_error") is not None for p in summary["points"] for m in p["models"].values())
    fig, axes = plt.subplots(1, 2 if has_err else 1, figsize=(10 if has_err else 5.5, 4.0), squeeze=False)
    ax = axes[0][0]
    xs = list(range(len(summary["points"]))) if not numeric else [p["value"] for p in summary["points"]]

    def label(k, name):
        short = str(name).split(" ")[0].replace("claude-", "").replace("-5-5", " 5.5")
        return short + (" + reason" if k.endswith("-reason") else "")

    names = {k: next((m.get("name") for p in summary["points"] if (m := p["models"].get(k)) and m.get("name")), k) for k in keys}
    for k in keys:
        pts = [p["models"].get(k) for p in summary["points"]]
        ys = [m["accuracy"] if m else None for m in pts]
        c, ls = model_color(names[k]), ("--" if k.endswith("-reason") else model_dash(names[k]))
        ax.plot(xs, ys, marker="o", label=label(k, names[k]), color=c, linestyle=ls)
        ax.fill_between(xs, [m["ci95"][0] for m in pts], [m["ci95"][1] for m in pts], color=c, alpha=0.1, linewidth=0)
    if not numeric:
        ax.set_xticks(xs, [str(p["value"]) for p in summary["points"]])
    ax.set_xlabel(summary["param"])
    ax.set_ylabel("accuracy (95% CI)")
    ax.set_ylim(-0.03, 1.03)
    bds = [bd for bd in summary.get("boundaries", []) if bd.get("status") == "bracketed" and numeric]
    for i, bd in enumerate(bds):  # adaptive-search results: where accuracy crosses the target
        x = (bd["last_at_or_above"] + bd["first_below"]) / 2
        ax.axvline(x, linestyle=(0, (4, 3)), linewidth=1, color=model_color(str(bd["model"])), alpha=0.7)
        ax.text(x, 0.04 + 0.13 * i, f" {label('', bd['model'])}\n {int(bd['target'] * 100)}% at ~{x:.0f}", fontsize=7, color=INK3)
    if keys:
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3)
    ax.set_title(f"{summary['generator'].replace('_', ' ')}: accuracy vs {summary['param']}", color=NAVY)
    if has_err:
        ax2 = axes[0][1]
        for k in keys:
            ax2.plot(xs, [(p["models"].get(k) or {}).get("mean_rel_error") for p in summary["points"]], marker="o",
                     label=label(k, names[k]), color=model_color(names[k]), linestyle="--" if k.endswith("-reason") else "-")
        if not numeric:
            ax2.set_xticks(xs, [str(p["value"]) for p in summary["points"]])
        ax2.set_xlabel(summary["param"])
        ax2.set_ylabel("mean |pred - gold| / gold")
        ax2.set_title("mean relative error (all answers)", color=NAVY)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
