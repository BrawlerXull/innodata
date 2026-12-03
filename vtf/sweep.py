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
from vtf.util import derive_seed, read_jsonl, write_jsonl  # noqa: E402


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


def run_sweep(out: str, generator: str, param: str, values: list, n_per: int = 12, seed: int = 11,
              level: int = 7, qtypes: list[str] | None = None, fixed: dict | None = None,
              models: list[tuple[str, str | None]] = (), workers: int = 8) -> dict:
    out_p = Path(out)
    out_p.mkdir(parents=True, exist_ok=True)
    base = REGISTRY[generator]
    summary = {"generator": generator, "param": param, "level": level, "qtypes": qtypes, "fixed": fixed or {},
               "n_per": n_per, "seed": seed, "points": []}
    for v in values:
        d = out_p / f"{param}={v}"
        (d / "images").mkdir(parents=True, exist_ok=True)
        gen = base.with_overrides(**{param: v}, **(fixed or {}))
        tasks, rejected, usage, bb, seen = [], [], Counter(), Counter(), set()
        if not (d / "tasks.jsonl").exists():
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
        for name, mid in models:
            m = make_model(name, mid)
            run_eval(str(d), m, workers=workers)
            rs = read_jsonl(d / "results" / f"{m.key}.jsonl")
            k = sum(r["correct"] for r in rs)
            errs = [abs(float(r["pred"]) - float(r["gold"])) for r in rs
                    if isinstance(r["gold"], (int, float)) and not isinstance(r["gold"], bool)
                    and isinstance(r["pred"], (int, float))]
            rel = [abs(float(r["pred"]) - float(r["gold"])) / max(1.0, abs(float(r["gold"]))) for r in rs
                   if isinstance(r["gold"], (int, float)) and not isinstance(r["gold"], bool)
                   and isinstance(r["pred"], (int, float))]
            lo, hi = wilson(k, len(rs))
            point["models"][m.key] = {"name": display_name(m.key, rs), "n": len(rs), "correct": k, "accuracy": k / len(rs) if rs else None,
                                      "ci95": [lo, hi], "label": fmt_acc(k, len(rs)),
                                      "mean_abs_error": sum(errs) / len(errs) if errs else None,
                                      "mean_rel_error": sum(rel) / len(rel) if rel else None}
        summary["points"].append(point)
    (out_p / "summary.json").write_text(json.dumps(summary, indent=2))
    plot_sweep(summary, out_p / "sweep.png")
    print(json.dumps({p["value"]: {k: v["label"] for k, v in p["models"].items()} for p in summary["points"]}, indent=2))
    return summary


def plot_sweep(summary: dict, path: Path) -> None:
    keys = sorted({k for p in summary["points"] for k in p["models"]})
    numeric = all(isinstance(p["value"], (int, float)) and not isinstance(p["value"], bool) for p in summary["points"])
    has_err = any(m.get("mean_rel_error") is not None for p in summary["points"] for m in p["models"].values())
    fig, axes = plt.subplots(1, 2 if has_err else 1, figsize=(10 if has_err else 5.5, 3.6), squeeze=False)
    ax = axes[0][0]
    xs = list(range(len(summary["points"]))) if not numeric else [p["value"] for p in summary["points"]]
    for k in keys:
        pts = [p["models"].get(k) for p in summary["points"]]
        ys = [m["accuracy"] if m else None for m in pts]
        name = next((m.get("name") for m in pts if m and m.get("name")), k)
        ax.plot(xs, ys, marker="o", label=name)
        ax.fill_between(xs, [m["ci95"][0] for m in pts], [m["ci95"][1] for m in pts], alpha=0.15)
    if not numeric:
        ax.set_xticks(xs, [str(p["value"]) for p in summary["points"]])
    ax.set_xlabel(summary["param"])
    ax.set_ylabel("accuracy (95% CI)")
    ax.set_ylim(-0.03, 1.03)
    ax.grid(alpha=0.3)
    if keys:
        ax.legend(fontsize=8)
    ax.set_title(f"{summary['generator']}: accuracy vs {summary['param']}")
    if has_err:
        ax2 = axes[0][1]
        for k in keys:
            ax2.plot(xs, [(p["models"].get(k) or {}).get("mean_rel_error") for p in summary["points"]], marker="o", label=k)
        if not numeric:
            ax2.set_xticks(xs, [str(p["value"]) for p in summary["points"]])
        ax2.set_xlabel(summary["param"])
        ax2.set_ylabel("mean |pred - gold| / gold")
        ax2.grid(alpha=0.3)
        ax2.set_title("mean relative error (all answers)")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
