"""Variation metrics + a static HTML report (dataset, validation evidence, model results, failure gallery)."""
from __future__ import annotations

import html
import json
import math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from vtf.generators import REGISTRY  # noqa: E402
from vtf.util import dhash, hamming, read_jsonl  # noqa: E402

BASELINES = ("oracle", "random")


def _entropy(counter: Counter) -> float:
    n = sum(counter.values())
    if n == 0 or len(counter) < 2:
        return 0.0
    h = -sum(c / n * math.log(c / n) for c in counter.values())
    return round(h / math.log(len(counter)), 3)


def variation_metrics(data: Path, tasks: list[dict]) -> dict:
    by_gen = defaultdict(list)
    for t in tasks:
        by_gen[t["generator"]].append(t)
    near_dup_pairs, total_pairs = 0, 0
    hashes = {t["id"]: dhash(data / t["image"]) for t in tasks}
    for g, ts in by_gen.items():
        for a, b in combinations(ts, 2):
            total_pairs += 1
            if hamming(hashes[a["id"]], hashes[b["id"]]) <= 3:
                near_dup_pairs += 1
    bools = [t["answer"] for t in tasks if t["answer_type"] == "bool"]
    return {
        "tasks": len(tasks),
        "unique_images": len({t["image_sha256"] for t in tasks}),
        "unique_question_answer_pairs": len({(t["question"], json.dumps(t["answer"])) for t in tasks}),
        "unique_question_templates": len({(t["generator"], t["qtype"]) for t in tasks}),
        "near_duplicate_image_pairs": near_dup_pairs,
        "near_duplicate_rate": round(near_dup_pairs / max(1, total_pairs), 5),
        "qtype_balance_entropy": {g: _entropy(Counter(t["qtype"] for t in ts)) for g, ts in sorted(by_gen.items())},
        "difficulty_balance_entropy": _entropy(Counter(t["difficulty"] for t in tasks)),
        "bool_true_fraction": round(sum(bools) / len(bools), 3) if bools else None,
        "skills_covered": sorted({s for t in tasks for s in t["skills"]}),
    }


def _acc(rows):
    return sum(r["correct"] for r in rows) / len(rows) if rows else float("nan")


def _plot_difficulty(results: dict[str, list[dict]], path: Path) -> None:
    gens = sorted({r["generator"] for rs in results.values() for r in rs})
    fig, axes = plt.subplots(1, len(gens) + 1, figsize=(3.2 * (len(gens) + 1), 3.2), sharey=True)
    for ax, g in zip(axes, ["all"] + gens):
        for key, rs in sorted(results.items()):
            rows = rs if g == "all" else [r for r in rs if r["generator"] == g]
            xs = sorted({r["difficulty"] for r in rows})
            ax.plot(xs, [_acc([r for r in rows if r["difficulty"] == x]) for x in xs], marker="o", label=key,
                    linestyle="--" if key.split("-")[0] in BASELINES else "-")
        ax.set_title(g)
        ax.set_xlabel("difficulty")
        ax.set_ylim(-0.03, 1.03)
        ax.set_xticks(range(1, 8))
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("accuracy")
    axes[-1].legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def _plot_coverage(tasks: list[dict], path: Path) -> None:
    gens = sorted({t["generator"] for t in tasks})
    c = Counter((t["generator"], t["difficulty"]) for t in tasks)
    levels = max(t["difficulty"] for t in tasks)
    grid = [[c[(g, d)] for d in range(1, levels + 1)] for g in gens]
    fig, ax = plt.subplots(figsize=(5, 0.5 * len(gens) + 1.2))
    im = ax.imshow(grid, cmap="Blues", aspect="auto")
    ax.set_xticks(range(levels), [str(d) for d in range(1, levels + 1)])
    ax.set_yticks(range(len(gens)), gens)
    ax.set_xlabel("difficulty")
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, v, ha="center", va="center", color="black" if v < max(map(max, grid)) * 0.6 else "white")
    fig.colorbar(im, ax=ax)
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


CSS = """
:root{--bg:#fbfbfa;--fg:#1d1d1f;--muted:#6b6b70;--card:#fff;--line:#e4e4e7;--ok:#1a7f37;--bad:#c4302b;--accent:#2f5fd0}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#141416;--fg:#ececf0;--muted:#9a9aa3;--card:#1d1d21;--line:#2e2e34;--ok:#4ac26b;--bad:#ff6b61;--accent:#7aa2ff}}
:root[data-theme="dark"]{--bg:#141416;--fg:#ececf0;--muted:#9a9aa3;--card:#1d1d21;--line:#2e2e34;--ok:#4ac26b;--bad:#ff6b61;--accent:#7aa2ff}
body{background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,system-ui,Segoe UI,sans-serif;margin:0}
main{max-width:1150px;margin:0 auto;padding:24px 16px}
h1{font-size:26px;margin:0 0 4px}h2{margin-top:36px;border-bottom:1px solid var(--line);padding-bottom:6px}
.muted{color:var(--muted)} table{border-collapse:collapse;width:100%;margin:8px 0;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left} th{color:var(--muted);font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:16px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
.kpi b{display:block;font-size:24px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px;font-size:13px}
.card img{width:100%;border-radius:6px;background:#fff}.ok{color:var(--ok)}.bad{color:var(--bad)}
img.chart{max-width:100%;background:#fff;border-radius:8px}code{font-size:12px}
.scroll{overflow-x:auto}
"""


def build_report(data_dir: str) -> Path:
    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")
    tmap = {t["id"]: t for t in tasks}
    out = data / "report"
    out.mkdir(exist_ok=True)
    validation = json.loads((data / "validation.json").read_text()) if (data / "validation.json").exists() else None
    var = variation_metrics(data, tasks)
    (out / "variation.json").write_text(json.dumps(var, indent=2))
    results = {p.stem: read_jsonl(p) for p in sorted((data / "results").glob("*.jsonl"))} if (data / "results").exists() else {}
    _plot_coverage(tasks, out / "coverage.png")
    if results:
        _plot_difficulty(results, out / "difficulty.png")
    e = html.escape
    gens = sorted({t["generator"] for t in tasks})
    parts = [f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
             f"<title>Visual Task Factory Report</title><style>{CSS}</style></head><body><main>",
             "<h1>Visual Task Factory: report</h1>",
             f"<p class=muted>{len(tasks)} verified tasks · {len(gens)} generators · seed {tasks[0]['seed'] if tasks else '-'}</p>"]

    kp = [("Verified tasks", len(tasks)), ("Unique images", var["unique_images"]),
          ("Near-duplicate rate", f"{var['near_duplicate_rate']:.3%}"),
          ("Skills covered", len(var["skills_covered"]))]
    if validation:
        kp += [("Re-verification pass", f"{validation['reverification_pass_rate']:.1%}"),
               ("Determinism failures", f"{len(validation['determinism_failures'])}/{validation['determinism_checked']}"),
               ("Candidates rejected", validation["rejected_candidates"])]
    parts.append("<div class=kpis>" + "".join(f"<div class=kpi><span class=muted>{e(k)}</span><b>{e(str(v))}</b></div>" for k, v in kp) + "</div>")

    # models
    if results:
        parts.append("<h2>Model results</h2><div class=scroll><table><tr><th>model</th><th>n</th><th>accuracy</th>"
                     + "".join(f"<th>{e(g)}</th>" for g in gens) + "<th>errors</th></tr>")
        for key, rs in sorted(results.items(), key=lambda kv: -_acc(kv[1])):
            cells = "".join(f"<td>{_acc([r for r in rs if r['generator'] == g]):.1%}</td>" for g in gens)
            parts.append(f"<tr><td><b>{e(key)}</b></td><td>{len(rs)}</td><td>{_acc(rs):.1%}</td>{cells}"
                         f"<td>{sum(r['error'] is not None for r in rs)}</td></tr>")
        parts.append("</table></div><p class=muted>oracle = ground truth fed through the grader (must be 100%); "
                     "random = chance baseline from the answer type only.</p>")
        parts.append("<img class=chart src='difficulty.png' alt='accuracy versus difficulty per generator'>")

    # validation
    parts.append("<h2>Validation evidence</h2><table><tr><th>generator</th><th>independent verification path</th>"
                 "<th>tasks</th><th>rejected candidates</th></tr>")
    rej_g = (validation or {}).get("rejected_by_generator", {})
    for g in gens:
        parts.append(f"<tr><td>{e(g)}</td><td>{e(REGISTRY[g].verification)}</td>"
                     f"<td>{sum(t['generator'] == g for t in tasks)}</td><td>{rej_g.get(g, 0)}</td></tr>")
    parts.append("</table>")
    rejected = read_jsonl(data / "rejected.jsonl")
    reasons = Counter((r["generator"], r["stage"], r["reason"].split(" (")[0][:70]) for r in rejected).most_common(12)
    if reasons:
        parts.append("<p>Most common rejection reasons (each is a candidate a human could not answer unambiguously, "
                     "or one whose answer the pixel path could not confirm):</p><table><tr><th>generator</th><th>stage</th><th>reason</th><th>count</th></tr>"
                     + "".join(f"<tr><td>{e(g)}</td><td>{e(s)}</td><td>{e(r)}</td><td>{c}</td></tr>" for (g, s, r), c in reasons)
                     + "</table>")

    # variation
    parts.append("<h2>Variation</h2><img class=chart src='coverage.png' alt='task count by generator and difficulty'>")
    parts.append("<table>" + "".join(f"<tr><th>{e(k)}</th><td><code>{e(json.dumps(v))}</code></td></tr>"
                                     for k, v in var.items()) + "</table>")
    qt = Counter((t["generator"], t["qtype"]) for t in tasks)
    parts.append("<details><summary>Question types</summary><table><tr><th>generator</th><th>qtype</th><th>count</th></tr>"
                 + "".join(f"<tr><td>{e(g)}</td><td>{e(q)}</td><td>{c}</td></tr>" for (g, q), c in sorted(qt.items()))
                 + "</table></details>")

    # failure gallery
    model_keys = [k for k in results if k.split("-")[0] not in BASELINES] or []
    for key in model_keys:
        fails = [r for r in results[key] if not r["correct"]]
        parts.append(f"<h2>Where {e(key)} fails ({len(fails)} of {len(results[key])})</h2><div class=grid>")
        shown = Counter()
        for r in fails:
            if shown[r["generator"]] >= 4:
                continue
            shown[r["generator"]] += 1
            t = tmap[r["id"]]
            parts.append(f"<div class=card><img loading=lazy src='../{e(t['image'])}' alt=''>"
                         f"<p><b>{e(t['question'])}</b></p><p>gold: <span class=ok>{e(json.dumps(t['answer']))}</span> · "
                         f"model: <span class=bad>{e(json.dumps(r['pred']))}</span></p>"
                         f"<p class=muted>{e(t['generator'])} · difficulty {t['difficulty']} · {e(t['qtype'])}</p></div>")
        parts.append("</div>")

    # samples
    parts.append("<h2>Sample tasks</h2><div class=grid>")
    for g in gens:
        for t in [t for t in tasks if t["generator"] == g][::max(1, len(tasks) // (5 * len(gens) or 1))][:3]:
            parts.append(f"<div class=card><img loading=lazy src='../{e(t['image'])}' alt=''>"
                         f"<p><b>{e(t['question'])}</b></p><p>answer: <span class=ok>{e(json.dumps(t['answer']))}</span>"
                         f" ({e(t['answer_type'])}{', ±' + str(t['tolerance']) if t['tolerance'] else ''})</p>"
                         f"<p class=muted>{e(g)} · difficulty {t['difficulty']} · verified: {e(t['verification']['detail'])}</p></div>")
    parts.append("</div></main></body></html>")
    (out / "index.html").write_text("\n".join(parts))
    print(f"report written to {out / 'index.html'}")
    return out / "index.html"
