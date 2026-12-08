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
from vtf.util import dhash, hamming, read_jsonl, read_results  # noqa: E402

BASELINES = ("oracle", "random")


def is_control(key: str) -> bool:
    """Baselines and blind (image-withheld) runs are controls, not models: kept out of model comparisons."""
    return key.split("-")[0] in BASELINES or key.endswith("-blind")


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
    for ts in by_gen.values():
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
    from vtf.stats import primary_model, wilson
    from vtf.theme import NAVY, apply_mpl, model_color, model_dash

    apply_mpl()
    results = {k: v for k, v in results.items() if not k.startswith("oracle")}
    gens = sorted({r["generator"] for rs in results.values() for r in rs})
    ncol = 4
    nrow = math.ceil((len(gens) + 1) / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.4 * ncol, 2.9 * nrow), sharey=True, squeeze=False)
    axes = axes.flatten()
    for ax in axes[len(gens) + 1:]:
        ax.axis("off")
    for ax, g in zip(axes, ["all"] + gens):
        for key, rs in sorted(results.items()):
            name = primary_model(rs) or key
            rows = rs if g == "all" else [r for r in rs if r["generator"] == g]
            xs = sorted({r["difficulty"] for r in rows})
            ks = [sum(r["correct"] for r in rows if r["difficulty"] == x) for x in xs]
            ns = [sum(r["difficulty"] == x for r in rows) for x in xs]
            ys = [k / n for k, n in zip(ks, ns)]
            ci = [wilson(k, n) for k, n in zip(ks, ns)]
            c = model_color(name)
            label = name.replace("claude-", "").replace("-5-5", " 5.5") if not is_control(key) else key
            ax.plot(xs, ys, marker="o", label=label, color=c, linestyle=model_dash(name if not is_control(key) else key))
            if not is_control(key):
                ax.fill_between(xs, [v[0] for v in ci], [v[1] for v in ci], color=c, alpha=0.12, linewidth=0)
        ax.set_title(g.replace("_", " ") if g != "all" else "all generators", color=NAVY)
        ax.set_xlabel("difficulty level")
        ax.set_ylim(-0.03, 1.03)
        ax.set_xticks(range(1, 8))
    axes[0].set_ylabel("accuracy")
    axes[0].legend(loc="lower left")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _plot_coverage(tasks: list[dict], path: Path) -> None:
    from matplotlib.colors import LinearSegmentedColormap

    from vtf.theme import NAVY, SHEET, apply_mpl

    apply_mpl()
    gens = sorted({t["generator"] for t in tasks})
    c = Counter((t["generator"], t["difficulty"]) for t in tasks)
    levels = max(t["difficulty"] for t in tasks)
    grid = [[c[(g, d)] for d in range(1, levels + 1)] for g in gens]
    cmap = LinearSegmentedColormap.from_list("navy", ["#e7eaf3", NAVY])
    fig, ax = plt.subplots(figsize=(6, 0.5 * len(gens) + 1.2))
    ax.imshow(grid, cmap=cmap, aspect="auto")
    ax.grid(False)
    ax.set_xticks(range(levels), [str(d) for d in range(1, levels + 1)])
    ax.set_yticks(range(len(gens)), [g.replace("_", " ") for g in gens])
    ax.set_xlabel("difficulty level")
    for side in ax.spines.values():
        side.set_visible(False)
    top = max(map(max, grid))
    for i, row in enumerate(grid):
        for j, v in enumerate(row):
            ax.text(j, i, v, ha="center", va="center", fontsize=9, color=NAVY if v < top * 0.55 else SHEET)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def _short(name: str) -> str:
    import re

    m = re.search(r"(opus|sonnet|haiku)-(\d+)-(\d+)", name or "")
    return f"{m.group(1).title()} {m.group(2)}.{m.group(3)}" if m else name


def _model_cell(key: str, rows: list[dict]) -> str:
    from vtf.stats import primary_model
    from vtf.theme import model_color

    name = primary_model(rows) or key
    short = _short(name) if name != key else key
    sub = f'<span class="key mono">{html.escape(key)}</span>'
    return (f'<span class="model-name"><span class="swatch" style="background:{model_color(name)}"></span>{html.escape(short)}</span>{sub}')


def _acc_cell(k: int, n: int, low: float = 0.9) -> str:
    from vtf.stats import wilson

    if not n:
        return '<td class="num muted">–</td>'
    lo, hi = wilson(k, n)
    cls = " low" if k / n < low else ""
    return (f'<td class="num{cls}" title="{k}/{n} correct, 95% interval {lo:.1%}–{hi:.1%}"><b>{k / n:.0%}</b>'
            f'<span class="ci-txt">{lo * 100:.0f}–{hi * 100:.0f}% · {n}</span></td>')


def _task_card(t: dict, marks: str = "") -> str:
    e = html.escape
    tol = f' <span class="muted">±{t["tolerance"]}</span>' if t.get("tolerance") else ""
    return (f'<div class="card static"><span class="thumb"><img loading=lazy src="../{e(t["image"])}" alt="{e(t["generator"])} task image"></span>'
            f'<span class="meta"><span class="mono">{e(t["id"])}</span><span>level {t["difficulty"]} · {e(t["qtype"])}</span></span>'
            f'<span class="q">{e(t["question"])}</span><span class="ans">Reference: <b>{e(t["answer"] if isinstance(t["answer"], str) else json.dumps(t["answer"]))}</b>{tol}</span>'
            f'{marks}</div>')


def build_report(data_dir: str) -> Path:
    from vtf.site import ICON_BAD, ICON_OK
    from vtf.theme import head_html, install_assets, nav_html

    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")
    tmap = {t["id"]: t for t in tasks}
    out = data / "report"
    out.mkdir(exist_ok=True)
    install_assets(data)
    validation = json.loads((data / "validation.json").read_text()) if (data / "validation.json").exists() else None
    var = variation_metrics(data, tasks)
    (out / "variation.json").write_text(json.dumps(var, indent=2))
    results = {p.stem: read_results(p) for p in sorted((data / "results").glob("*.jsonl"))} if (data / "results").exists() else {}
    _plot_coverage(tasks, out / "coverage.png")
    if results:
        _plot_difficulty(results, out / "difficulty.png")
    e = html.escape
    gens = sorted({t["generator"] for t in tasks})
    seed = tasks[0]["seed"] if tasks else "-"
    toc: list[tuple[str, str]] = []
    body: list[str] = []

    def section(sid: str, title: str, lede: str = "") -> None:
        toc.append((sid, title))
        body.append(f'</section><section class="rsec" id="{sid}" aria-labelledby="{sid}-h"><h2 id="{sid}-h">{e(title)}</h2>'
                    + (f'<p class="lede">{lede}</p>' if lede else ""))

    # summary fields
    kp = [("Verified tasks", len(tasks), f"{len(gens)} generators"), ("Unique images", var["unique_images"], "by sha256"),
          ("Near-duplicate rate", f"{var['near_duplicate_rate']:.2%}", "perceptual hash"),
          ("Skills covered", len(var["skills_covered"]), "")]
    if validation:
        kp += [("Re-verified from pixels", f"{validation['reverification_pass_rate']:.0%}", f"{validation['tasks']} tasks"),
               ("Determinism failures", f"{len(validation['determinism_failures'])}/{validation['determinism_checked']}", "regenerated from seed"),
               ("Candidates rejected", validation["rejected_candidates"], "with logged reasons")]
    fields = "".join(f'<div class="field"><dt>{e(k)}</dt><dd>{e(str(v))}<small>{e(s)}</small></dd></div>' for k, v, s in kp)

    if results:
        from vtf.stats import FAMILIES, family, mcnemar_exact

        section("models", "Model results", "Accuracy with 95% Wilson intervals, by generator. Each model was evaluated on its own "
                "stratified sample; the paired comparisons below use only the tasks both models answered.")
        rows_html = []
        for key, rs in sorted(results.items(), key=lambda kv: -_acc(kv[1])):
            cells = "".join(_acc_cell(sum(r["correct"] for r in rs if r["generator"] == g), sum(r["generator"] == g for r in rs)) for g in gens)
            rows_html.append(f"<tr><td>{_model_cell(key, rs)}</td>{_acc_cell(sum(r['correct'] for r in rs), len(rs))}{cells}</tr>")
        body.append('<div class="tbl-wrap"><table class="tbl rtbl"><thead><tr><th>Model</th><th class=num>Overall</th>'
                    + "".join(f"<th class=num>{e(g.replace('_', ' '))}</th>" for g in gens) + f"</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div>"
                    '<p class="note">Oracle feeds the stored answer through the grader and must score 100%; random guesses from the answer type alone. '
                    "Values under 90% are marked in red.</p>")
        fams = ["standard"] + list(FAMILIES)
        body.append('<h3>By question family</h3><div class="tbl-wrap"><table class="tbl rtbl"><thead><tr><th>Model</th>'
                    + "".join(f"<th class=num>{e(f)}</th>" for f in fams) + "</tr></thead><tbody>")
        for key, rs in sorted(results.items(), key=lambda kv: -_acc(kv[1])):
            if key.startswith("oracle"):
                continue
            cells = "".join(_acc_cell(sum(r["correct"] for r in rs if family(tmap[r["id"]]) == f),
                                      sum(family(tmap[r["id"]]) == f for r in rs)) for f in fams)
            body.append(f"<tr><td>{_model_cell(key, rs)}</td>{cells}</tr>")
        body.append("</tbody></table></div>")
        real = sorted(k for k in results if not is_control(k))
        pairs = []
        for a_, b_ in combinations(real, 2):
            A = {r["id"]: r["correct"] for r in results[a_]}
            B = {r["id"]: r["correct"] for r in results[b_]}
            shared = sorted(set(A) & set(B))
            if not shared:
                continue
            ka, kb = sum(A[x] for x in shared), sum(B[x] for x in shared)
            b10 = sum(A[x] and not B[x] for x in shared)
            b01 = sum(B[x] and not A[x] for x in shared)
            pairs.append(f"<tr><td>{_model_cell(a_, results[a_])}</td><td>{_model_cell(b_, results[b_])}</td><td class=num>{len(shared)}</td>"
                         f"{_acc_cell(ka, len(shared), 0.0)}{_acc_cell(kb, len(shared), 0.0)}"
                         f"<td class=num>{b10} / {b01}</td><td class=num>{mcnemar_exact(b10, b01):.3g}</td></tr>")
        if pairs:
            body.append('<h3>Paired comparisons on shared tasks</h3><div class="tbl-wrap"><table class="tbl rtbl"><thead><tr><th>Model A</th><th>Model B</th>'
                        "<th class=num>Shared</th><th class=num>A accuracy</th><th class=num>B accuracy</th><th class=num>Only A / only B right</th>"
                        f"<th class=num>Exact McNemar p</th></tr></thead><tbody>{''.join(pairs)}</tbody></table></div>")
        section("difficulty", "Accuracy by difficulty", "Per generator and overall; shaded bands are 95% intervals, dashed lines are baselines.")
        body.append('<figure class="figure rfig"><img src="difficulty.png" alt="Accuracy versus difficulty level for each generator and model, with 95% interval bands"></figure>')

    sweeps = data.parent / "sweeps"
    sw_dirs = sorted(p for p in sweeps.iterdir() if (p / "summary.json").exists()) if sweeps.exists() else []
    if sw_dirs:
        import shutil

        section("experiments", "Controlled experiments", "One setting varied, everything else fixed, identical scenes for every model "
                "(<code>vtf sweep</code>). Dashed lines mark the adaptive 50% boundary (<code>vtf boundary</code>).")
        for sd in sw_dirs:
            sm = json.loads((sd / "summary.json").read_text())
            if (sd / "sweep.png").exists():
                shutil.copy2(sd / "sweep.png", out / f"sweep_{sd.name}.png")
            keys = sorted({k for p in sm["points"] for k in p["models"]})
            names = {k: next((p["models"][k]["name"] for p in sm["points"] if k in p["models"]), k) for k in keys}
            body.append(f'<div class="figure rfig"><h3>{e(sm["generator"].replace("_", " "))}: {e(sm["param"])}</h3>'
                        f'<p class="sub">{e(sd.name)} · {sm["n_per"]} scenes per value</p>')
            if (out / f"sweep_{sd.name}.png").exists():
                body.append(f"<img src='sweep_{e(sd.name)}.png' alt='Accuracy as {e(sm['param'])} varies, per model'>")
            for bd in sm.get("boundaries", []):
                if bd.get("status") == "bracketed":
                    body.append(f'<p class="note">{e(_short(str(bd["model"]).split(" ")[0]))} stays at or above {bd["target"]:.0%} up to '
                                f'{e(sm["param"])} = {bd["last_at_or_above"]} and falls below at {bd["first_below"]}.</p>')
            head = "".join(f'<th class=num><span class="model-name">{e(_short(names[k].split(" ")[0]))}{" + reason" if k.endswith("-reason") else ""}</span></th>' for k in keys)
            trs = "".join(f"<tr><td>{e(str(p['value']))}</td>" + "".join(
                (lambda m: _acc_cell(m["correct"], m["n"], 0.0) if m else "<td class=num>–</td>")(p["models"].get(k)) for k in keys) + "</tr>"
                for p in sm["points"])
            body.append(f'<details class="table-view"><summary>Show the numbers</summary><div class="tbl-wrap"><table class="tbl rtbl"><thead><tr>'
                        f"<th>{e(sm['param'])}</th>{head}</tr></thead><tbody>{trs}</tbody></table></div></details></div>")

    section("validation", "Validation evidence", "Every generator has a second code path that re-derives the answer from the rendered pixels. "
            "A task is issued only when both agree.")
    rej_g = (validation or {}).get("rejected_by_generator", {})
    body.append('<div class="tbl-wrap"><table class="tbl rtbl"><thead><tr><th>Generator</th><th>Independent verification path</th>'
                "<th class=num>Tasks</th><th class=num>Rejected</th></tr></thead><tbody>"
                + "".join(f"<tr><td>{e(g.replace('_', ' '))}</td><td>{e(REGISTRY[g].verification)}</td>"
                          f"<td class=num>{sum(t['generator'] == g for t in tasks)}</td><td class=num>{rej_g.get(g, 0)}</td></tr>" for g in gens)
                + "</tbody></table></div>")
    rejected = read_jsonl(data / "rejected.jsonl")
    reasons = Counter((r["generator"], r["stage"], r["reason"].split(" (")[0][:70]) for r in rejected).most_common(12)
    if reasons:
        body.append("<h3>Most common rejection reasons</h3><p class=note>Each is a candidate a careful person could not answer "
                    "unambiguously, or one whose answer the pixel path could not confirm.</p><ul class=reasons>"
                    + "".join(f'<li><span class="tag">{e(st)}</span><span class="why">{e(r[0].upper() + r[1:])}<small>{e(g.replace("_", " "))}</small></span>'
                              f'<span class="n">×{c}</span></li>' for (g, st, r), c in reasons) + "</ul>")

    section("variation", "Variation", "How the tasks spread across generators, levels, question types and skills, and how many are near-duplicates.")
    body.append('<div class="vgrid"><figure class="figure rfig"><img src="coverage.png" alt="Task count by generator and difficulty level"></figure>'
                '<dl class="fields">' + "".join(
                    f'<div class="field"><dt>{e(k.replace("_", " "))}</dt><dd class="vval">{e(json.dumps(v) if isinstance(v, (dict, list)) else str(v))}</dd></div>'
                    for k, v in var.items() if not isinstance(v, (dict, list)) or len(json.dumps(v)) < 60) + "</dl></div>")
    qt = Counter((t["generator"], t["qtype"]) for t in tasks)
    body.append('<details class="table-view"><summary>All question types</summary><div class="tbl-wrap"><table class="tbl rtbl"><thead><tr>'
                "<th>Generator</th><th>Question type</th><th class=num>Tasks</th></tr></thead><tbody>"
                + "".join(f"<tr><td>{e(g.replace('_', ' '))}</td><td class=mono>{e(q)}</td><td class=num>{c}</td></tr>" for (g, q), c in sorted(qt.items()))
                + "</tbody></table></div></details>")

    model_keys = [k for k in results if not is_control(k)]
    if model_keys:
        from vtf.stats import primary_model

        section("failures", "Where models fail", "Up to four misses per generator for each model, with the stored answer and the model's reply.")
        for key in sorted(model_keys, key=lambda k: -_acc(results[k])):
            fails = [r for r in results[key] if not r["correct"]]
            name = _short(primary_model(results[key]) or key)
            body.append(f'<h3>{_model_cell(key, results[key])} <span class="muted" style="font-family:var(--sans);font-size:.9375rem;font-weight:400">'
                        f"missed {len(fails)} of {len(results[key])}</span></h3><div class=cards>")
            shown = Counter()
            for r in fails:
                if shown[r["generator"]] >= 4:
                    continue
                shown[r["generator"]] += 1
                marks = f'<span class="marks"><span class="bad">{ICON_BAD}{e(name)} answered <b>{e(json.dumps(r["pred"]))}</b></span></span>'
                body.append(_task_card(tmap[r["id"]], marks))
            body.append("</div>")

    section("samples", "Sample tasks", "Three tasks per generator, spread across the run. Each was re-verified from its pixels.")
    body.append("<div class=cards>")
    for g in gens:
        for t in [t for t in tasks if t["generator"] == g][::max(1, len(tasks) // (5 * len(gens) or 1))][:3]:
            marks = f'<span class="marks"><span class="ok">{ICON_OK}verified: {e(t["verification"]["detail"])}</span></span>'
            body.append(_task_card(t, marks))
    body.append("</div>")

    toc_html = "".join(f'<li><a href="#{sid}">{e(t)}</a></li>' for sid, t in toc)
    page = [head_html("../", "Technical report · Visual Task Factory", "Model results, difficulty curves, experiments, validation and variation for the reference run."),
            nav_html("../", "report/"),
            '<main id="main"><div class="wrap"><header class="ex-head rhead"><h1>Technical report</h1>'
            f'<p class="issuer">Reference run · seed {e(str(seed))} · {len(tasks)} verified tasks · {len(gens)} generators × 7 levels</p></header>'
            f'<dl class="fields fields-grid">{fields}</dl>'
            f'<div class="doc"><nav class="toc" aria-label="Contents"><p class="toc-h">Contents</p><ol>{toc_html}</ol></nav><div class="doc-body"><section>',
            "".join(body), "</section></div></div></div></main>",
            '<footer class="foot"><div class="wrap">Generated by <code>vtf report</code> from the files next to this page.</div></footer></body></html>']
    (out / "index.html").write_text("\n".join(page))
    print(f"report written to {out / 'index.html'}")
    return out / "index.html"
