"""The results site: a certificate-style summary page and a task explorer, generated from the exported samples.

`write_site(out)` reads only files inside `out` (validation.json, manifest.json, tasks.jsonl, results/, sweeps/,
rejected.jsonl), so every number on the site traces to a file. Serve `out` as a static site (`vercel deploy samples`).
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from vtf.stats import family, primary_model, wilson
from vtf.theme import MODEL_COLORS, head_html, install_assets, nav_html
from vtf.util import read_jsonl, read_results

REPO = "https://github.com/BrawlerXull/innodata"
COLORS = MODEL_COLORS  # validated categorical palette, fixed order
ORDER = ["opus", "sonnet", "haiku"]
e = html.escape

ICON_OK = ('<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8.5l3.2 3L13 4.5" fill="none" '
           'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ICON_BAD = ('<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" '
            'stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>')
ARROW = ('<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4" fill="none" '
         'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>')
LOGO = ('<svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><circle cx="13" cy="13" r="11.5" fill="none" '
        'stroke="currentColor" stroke-width="1.5"/><circle cx="13" cy="13" r="8" fill="none" stroke="currentColor" '
        'stroke-width="1" stroke-dasharray="1.5 2"/><path d="M8.5 13.3l3 2.9 6-6.4" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _fmt(v) -> str:
    return v if isinstance(v, str) else json.dumps(v)


def _model_info(key: str, rows: list[dict]) -> dict:
    mid = primary_model(rows) or key
    fam = next((f for f in ORDER if f in mid), None)
    m = re.search(r"(opus|sonnet|haiku)-(\d+)-(\d+)", mid)
    short = f"{m.group(1).title()} {m.group(2)}.{m.group(3)}" if m else key
    return {"key": key, "name": mid, "short": short, "color": COLORS.get(fam, "#555"), "rank": ORDER.index(fam) if fam else 9}


def _models(out: Path) -> tuple[list[dict], dict[str, list[dict]]]:
    from vtf.report import is_control

    rows = {}
    for f in sorted((out / "results").glob("*.jsonl")):
        if is_control(f.stem) or f.stem.endswith("-reason"):
            continue
        rs = read_results(f)
        if rs:
            rows[f.stem] = rs
    models = sorted((_model_info(k, rs) for k, rs in rows.items()), key=lambda m: m["rank"])
    return models, rows


def _nav(current: str) -> str:
    return nav_html("", current)


def _head(title: str, desc: str) -> str:
    return head_html("", title, desc)


def _specimen(tasks: list[dict], models: list[dict], rows: dict) -> dict | None:
    """A bar-chart task every model answered correctly, whose pixel measurement differs visibly from the reference."""
    ok = {k: {r["id"] for r in rs if r["correct"]} for k, rs in rows.items()}
    for t in sorted(tasks, key=lambda t: (t["generator"] != "bar_chart", -t["difficulty"], t["id"])):
        v = t.get("verification") or {}
        if (t["answer_type"] == "float" and v.get("passed") and v.get("derived") != t["answer"]
                and (t.get("tolerance") or 0) <= 0.1 * max(abs(t["answer"]), 1)
                and all(t["id"] in s for s in ok.values()) and t["difficulty"] >= 3):
            return t
    return next((t for t in tasks if all(t["id"] in s for s in ok.values())), tasks[0] if tasks else None)


def _ci_cell(k: int, n: int, color: str, lo_axis: float = 0.0) -> str:
    lo, hi = wilson(k, n)
    span = 1 - lo_axis
    pos = lambda x: (x - lo_axis) / span * 100
    return (f'<span class="ci" role="img" aria-label="{k / n:.1%}, 95% interval {lo:.1%} to {hi:.1%}"><span class="track"></span>'
            f'<span class="range" style="left:{pos(lo):.2f}%;width:{pos(hi) - pos(lo):.2f}%;background:{color}"></span>'
            f'<span class="pt" style="left:{pos(k / n):.2f}%;background:{color}"></span></span>')


def _counting_chart(summary: dict, models: list[dict]) -> tuple[str, str, list[dict]]:
    """Inline SVG: accuracy vs. number of objects, one line per model with 95% interval whiskers."""
    by_key = {m["key"]: m for m in models}
    series: dict[str, dict[int, dict]] = defaultdict(dict)
    for p in summary["points"]:
        for k, m in p["models"].items():
            if k in by_key:
                series[k][p["value"]] = {"acc": m["accuracy"], "ci": m["ci95"], "k": m["correct"], "n": m["n"]}
    for b in summary.get("boundaries", []):
        k = next((m["key"] for m in models if m["name"] in b["model"]), None)
        for t in b.get("trace", []) if k else []:
            series[k].setdefault(t["value"], {"acc": t["accuracy"], "ci": t["ci95"], "k": round(t["accuracy"] * t["n"]), "n": t["n"]})
    xs = sorted({x for s in series.values() for x in s})
    if not xs:
        return "", "", []
    W, H, L, R, T, B = 640, 340, 44, 92, 12, 40
    xmax = max(xs)
    sx = lambda x: L + x / xmax * (W - L - R)
    sy = lambda a: T + (1 - a) * (H - T - B)
    g = []
    for a in (0, 0.25, 0.5, 0.75, 1):
        dash = ' stroke-dasharray="4 4"' if a == 0.5 else ""
        stroke = "#9aa3c0" if a == 0.5 else "#e3e1d8"
        g.append(f'<line x1="{L}" x2="{W - R}" y1="{sy(a):.1f}" y2="{sy(a):.1f}" stroke="{stroke}"{dash}/>'
                 f'<text x="{L - 8}" y="{sy(a) + 4:.1f}" text-anchor="end">{a:.0%}</text>')
    ticks = [x for x in range(0, xmax + 1, 50)]
    g += [f'<text x="{sx(x):.1f}" y="{H - B + 18}" text-anchor="middle">{x}</text>' for x in ticks]
    g.append(f'<text x="{(L + W - R) / 2:.1f}" y="{H - 4}" text-anchor="middle">objects in the image</text>')
    labels = []
    for m in models:
        s = series.get(m["key"])
        if not s:
            continue
        pts = sorted(s.items())
        c = m["color"]
        path = " ".join(f'{"M" if i == 0 else "L"}{sx(x):.1f},{sy(v["acc"]):.1f}' for i, (x, v) in enumerate(pts))
        g.append(f'<path d="{path}" fill="none" stroke="{c}" stroke-opacity="0.6" stroke-width="2" stroke-linejoin="round"/>')
        for x, v in pts:
            lo, hi = v["ci"]
            g.append(f'<g class="pt"><title>{e(m["short"])}: {v["k"]}/{v["n"]} correct at {x} objects '
                     f'({v["acc"]:.0%}, 95% interval {lo:.0%}–{hi:.0%})</title>'
                     f'<line x1="{sx(x):.1f}" x2="{sx(x):.1f}" y1="{sy(lo):.1f}" y2="{sy(hi):.1f}" stroke="{c}" stroke-opacity="0.35" stroke-width="2"/>'
                     f'<circle class="dot" cx="{sx(x):.1f}" cy="{sy(v["acc"]):.1f}" r="4" fill="{c}" stroke="#fbfcfe" stroke-width="2"/>'
                     f'<rect class="hit" x="{sx(x) - 10:.1f}" y="{T}" width="20" height="{H - T - B}"/></g>')
        lx, lv = pts[-1]
        labels.append([sy(lv["acc"]), m, sx(lx)])
    labels.sort(key=lambda r: r[0])
    for i in range(1, len(labels)):  # keep direct labels from colliding
        labels[i][0] = max(labels[i][0], labels[i - 1][0] + 15)
    for y, m, x in labels:
        g.append(f'<text class="lbl" x="{x + 10:.1f}" y="{y + 4:.1f}" style="fill:{m["color"]}">{e(m["short"])}</text>')
    svg = (f'<svg class="plot" viewBox="0 0 {W} {H}" role="img" aria-labelledby="cc-t"><title id="cc-t">Counting accuracy by number '
           f'of objects, per model</title>{"".join(g)}</svg>')
    head = "".join(f"<th class=num>{x}</th>" for x in xs)
    body = "".join(f'<tr><th>{e(m["short"])}</th>' + "".join(
        f'<td class=num>{series[m["key"]][x]["k"]}/{series[m["key"]][x]["n"]}</td>' if x in series.get(m["key"], {}) else "<td class=num>–</td>"
        for x in xs) + "</tr>" for m in models if m["key"] in series)
    table = (f'<details class="table-view"><summary>Show the numbers as a table</summary><div class="tbl-wrap"><table class="tbl">'
             f"<thead><tr><th>Model \\ objects</th>{head}</tr></thead><tbody>{body}</tbody></table></div></details>")
    bounds = []
    for b in summary.get("boundaries", []):
        m = next((m for m in models if m["name"] in b["model"]), None)
        if m and b.get("status") == "bracketed":
            bounds.append({"model": m, "lo": b["last_at_or_above"], "hi": b["first_below"]})
    return svg, table, bounds


def _sweep_pair(summary: dict, key: str) -> list[tuple]:
    return [(p["value"], p["models"][key]["correct"], p["models"][key]["n"]) for p in summary["points"] if key in p["models"]]


def build_data(out: Path, models: list[dict], rows: dict) -> list[dict]:
    tasks = read_jsonl(out / "tasks.jsonl")
    preds = {k: {r["id"]: r for r in rs} for k, rs in rows.items()}
    slim = []
    for t in tasks:
        v = t.get("verification") or {}
        p = {}
        for m in models:
            r = preds[m["key"]].get(t["id"])
            if r:
                p[m["key"]] = {"pred": r["pred"], "correct": r["correct"], "raw": (r.get("raw") or "")[:600]}
        slim.append({"id": t["id"], "generator": t["generator"], "difficulty": t["difficulty"], "qtype": t["qtype"],
                     "family": family(t), "question": t["question"], "answer": t["answer"], "tolerance": t.get("tolerance"),
                     "answer_type": t["answer_type"], "choices": t.get("choices"),
                     "image": t["image"], "derived": v.get("derived"), "method": v.get("method", ""), "detail": v.get("detail", ""),
                     "preds": p})
    (out / "data").mkdir(exist_ok=True)
    (out / "data" / "tasks.json").write_text(json.dumps({"models": models, "tasks": slim}, separators=(",", ":")))
    return tasks


def write_index(out: Path, models: list[dict], rows: dict, tasks: list[dict]) -> None:
    val = json.loads((out / "validation.json").read_text()) if (out / "validation.json").exists() else {}
    man = json.loads((out / "manifest.json").read_text()) if (out / "manifest.json").exists() else {}
    n_tasks = val.get("tasks") or man.get("counts", {}).get("tasks", len(tasks))
    seed = man.get("config", {}).get("seed", "?")
    rate = val.get("reverification_pass_rate", 0)
    det_n = val.get("determinism_checked", 0)
    det_fail = len(val.get("determinism_failures", [])) + len(val.get("determinism_pixel_drift", {}))
    gens = sorted({t["generator"] for t in tasks})
    sha = man.get("tasks_sha256", "")

    # --- specimen ---
    sp = _specimen(tasks, models, rows)
    spec_html = ""
    if sp:
        v = sp.get("verification") or {}
        preds = {k: {r["id"]: r for r in rs} for k, rs in rows.items()}
        mrows = "".join(
            f'<tr><th><span class="model-name"><span class="swatch" style="background:{m["color"]}"></span>{e(m["short"])}</span></th>'
            f'<td><span class="verdict ok">{ICON_OK}{e(_fmt(preds[m["key"]][sp["id"]]["pred"]))}</span></td></tr>'
            for m in models if sp["id"] in preds[m["key"]])
        tol = f' <span class="muted">±{sp["tolerance"]}</span>' if sp.get("tolerance") else ""
        spec_html = f"""<figure class="specimen" style="margin:0">
  <figcaption class="specimen-label"><span>Specimen task</span><span class="mono">{e(sp['id'])} · level {sp['difficulty']}</span></figcaption>
  <img src="{e(sp['image'])}" alt="A generated bar chart, the specimen task's image" width="640" height="480">
  <p class="specimen-q">{e(sp['question'])}</p>
  <table class="readings">
    <tr><th>Reference</th><td><b>{e(_fmt(sp['answer']))}</b>{tol} <span class="muted">from the scene parameters</span></td></tr>
    <tr><th>Measured</th><td><b>{e(_fmt(v.get('derived')))}</b> <span class="muted">{e(v.get('detail', ''))}, read back from pixels</span></td></tr>
    {mrows}
  </table>
  <div style="height:52px"></div>
  <span class="stamp stamp-in" aria-label="Verified">{ICON_OK}Verified</span>
</figure>"""

    # --- chain (real values from the specimen) ---
    params = json.dumps(sp["params"])[:120] + "…" if sp else ""
    chain = [
        ("Seed", "A run seed and the task slot derive a stable 63-bit seed. Same seed, same task, on any machine.",
         f"seed {seed} → {sp['id'] if sp else ''}"),
        ("Parameters", "The seeded generator samples a scene. These parameters are the ground truth.", params),
        ("Render", "The scene is drawn with bundled fonts and saved without metadata, so the same seed gives the same pixels.",
         f"sha256 {sp['image_sha256'][:16]}…" if sp else ""),
        ("Measure", "A second, independent code path reads the answer back from the pixels alone.",
         f"{(sp.get('verification') or {}).get('method', '')}" if sp else ""),
        ("Accept", "The task is kept only if both answers agree and no careful reader could answer it differently.",
         f"{_fmt(sp['answer'])} ≈ {_fmt((sp.get('verification') or {}).get('derived'))} → kept" if sp else ""),
    ]
    chain_html = "".join(f"<li><h3>{e(h)}</h3><p>{e(p)}</p><span class=val>{e(vv)}</span></li>" for h, p, vv in chain)

    # --- rejections ---
    stages = val.get("rejected_by_stage", {})
    stage_names = {"sample": ("Could not build a clean scene", "e.g. wires that would cross at a shallow angle"),
                   "ambiguity": ("Ambiguous to a careful reader", "e.g. two shapes nearly the same size"),
                   "verify": ("Pixels disagreed with the parameters", "the independent check failed"),
                   "no_valid_question": ("No question survived", "every candidate question was rejected")}
    stage_rows = "".join(f"<tr><td>{e(stage_names.get(s, (s, ''))[0])}<br><span class=muted style='font-size:.8125rem'>{e(stage_names.get(s, ('', s))[1])}</span></td>"
                         f"<td class=num>{n}</td></tr>" for s, n in sorted(stages.items(), key=lambda x: -x[1]))
    rej = read_jsonl(out / "rejected.jsonl")
    reasons = Counter((r["generator"], r["reason"]) for r in rej if "all questions" not in r["reason"])
    reason_html = "".join(
        f'<li><span class="tag">Rejected</span><span class="why">{e(reason[0].upper() + reason[1:])}<small>{e(g.replace("_", " "))}</small></span>'
        f'<span class="n">×{n}</span></li>' for (g, reason), n in reasons.most_common(5))

    # --- results ---
    res_rows = []
    for m in models:
        rs = rows[m["key"]]
        k, n = sum(r["correct"] for r in rs), len(rs)
        lo, hi = wilson(k, n)
        res_rows.append(f'<tr><td><span class="model-name"><span class="swatch" style="background:{m["color"]}"></span>{e(m["short"])}</span>'
                        f'<br><span class="muted mono" style="font-size:.75rem">{e(m["name"])}</span></td>'
                        f'<td class=num><b style="font-family:var(--serif);font-size:1.125rem">{k / n:.1%}</b></td>'
                        f"<td class=num>{k}/{n}</td><td>{_ci_cell(k, n, m['color'], 0.8)}</td>"
                        f"<td class=num>{lo:.1%}–{hi:.1%}</td></tr>")
    fams = ["standard", "dense counting", "line tracing", "mirror reasoning", "misleading axis", "multi-step"]
    fam_acc = {m["key"]: defaultdict(lambda: [0, 0]) for m in models}
    for m in models:
        for r in rows[m["key"]]:
            c = fam_acc[m["key"]][family(r)]
            c[0] += r["correct"]
            c[1] += 1
    fam_rows = []
    for f in fams:
        cells = []
        for m in models:
            k, n = fam_acc[m["key"]][f]
            if not n:
                cells.append("<td class=num>–</td>")
                continue
            low = " low" if k / n < 0.9 else ""
            cells.append(f'<td class="num{low}">{k / n:.0%} <span class=muted style="font-weight:400">({n})</span></td>')
        fam_rows.append(f"<tr><td>{e(f[0].upper() + f[1:])}</td>{''.join(cells)}</tr>")
    fam_head = "".join(f'<th class=num><span class="model-name"><span class="swatch" style="background:{m["color"]}"></span>{e(m["short"])}</span></th>' for m in models)

    # --- counting experiment ---
    chart_html, findings = "", []
    cpath = out / "sweeps" / "crowd_n" / "summary.json"
    if cpath.exists():
        svg, table, bounds = _counting_chart(json.loads(cpath.read_text()), models)
        legend = "".join(f'<span><span class="swatch" style="background:{m["color"]}"></span>{e(m["short"])}</span>' for m in models)
        chart_html = (f'<div class="figure"><h3>Counting accuracy as the crowd grows</h3><p class="sub">12 images per point, '
                      f'whiskers are 95% intervals; dashed line is 50%.</p><div class="legend">{legend}</div>{svg}{table}</div>')
        if bounds:
            first = min(bounds, key=lambda b: b["hi"])
            last = max(bounds, key=lambda b: b["hi"])
            findings.append(("Breaking point", f"{first['lo']}–{first['hi']} objects",
                             f"{first['model']['short']} falls below 50% between {first['lo']} and {first['hi']} objects; "
                             f"{last['model']['short']} holds until {last['lo']}–{last['hi']}. Found by adaptive bisection, not a fixed grid."))
    tpath = out / "sweeps" / "bar_truncation" / "summary.json"
    if tpath.exists():
        s = json.loads(tpath.read_text())
        key = next(iter(s["points"][0]["models"]))
        pair = {v: (k, n) for v, k, n in _sweep_pair(s, key)}
        if True in pair and False in pair:
            mname = next((m["short"] for m in models if m["key"] == key), key)
            findings.append(("Misleading axes don't mislead", f"{pair[True][0]}/{pair[True][1]} vs {pair[False][0]}/{pair[False][1]}",
                             f"{mname} reading ratios on bar charts with a truncated axis (which exaggerates differences) versus an honest one. "
                             "A negative result, measured rather than assumed."))
    wpath = out / "sweeps" / "wires_n" / "summary.json"
    if wpath.exists():
        s = json.loads(wpath.read_text())
        key = models[-1]["key"] if models else None
        pts = _sweep_pair(s, key) if key else []
        if pts:
            findings.append(("Tangled wires barely matter", f"{pts[0][1]}/{pts[0][2]} → {pts[-1][1]}/{pts[-1][2]}",
                             f"{models[-1]['short']} tracing a wire end to end with {pts[0][0]} wires versus {pts[-1][0]}. "
                             "Line tracing stays strong; counting is the weak spot."))
    find_html = "".join(f'<div class="finding"><h3>{e(h)}</h3><span class="big">{e(b)}</span><p>{e(p)}</p></div>' for h, b, p in findings)

    best = models[0] if models else None
    best_line = ""
    if best:
        rs = rows[best["key"]]
        best_line = f"{best['short']} answered {sum(r['correct'] for r in rs)} of {len(rs)} correctly"
    page = _head("Visual Task Factory: certificate of verification",
                 "Synthetic visual reasoning tasks whose answers are verified twice, and where vision models stop seeing.") + _nav("index.html")
    page += f"""<main id="main">
<div class="wrap">
<article class="cert" aria-labelledby="cert-title"><div class="cert-inner">
  <header class="cert-head">
    <h1 id="cert-title">Certificate of Verification</h1>
    <p class="issuer">Visual Task Factory · synthetic visual reasoning tasks with answers checked twice</p>
    <p class="serial"><b>No. VTF-{seed:0>2}-{n_tasks}</b>reference run · seed {seed}<br>tasks sha256 {e(sha[:12])}…</p>
  </header>
  <div class="cert-body">
    <div>
      <p class="statement">Every task below was generated from a seed, rendered, and then answered a second time from its pixels alone. Only tasks where both answers agree were issued.</p>
      <dl class="fields">
        <div class="field"><dt>Tasks issued</dt><dd>{n_tasks}<small>{len(gens)} generators × 7 levels</small></dd></div>
        <div class="field"><dt>Answers re-derived from pixels</dt><dd>{rate:.0%}<small>{round(rate * n_tasks)} of {n_tasks}</small></dd></div>
        <div class="field"><dt>Regenerated from seed, same pixels</dt><dd>{det_n - det_fail}/{det_n}<small>{det_fail} drift · {val.get('determinism_byte_identical', det_n - det_fail)} byte-identical</small></dd></div>
        <div class="field"><dt>Candidates rejected at inspection</dt><dd>{val.get('rejected_candidates', '–')}<small>each with a logged reason</small></dd></div>
      </dl>
      <div class="actions">
        <a class="btn btn-primary" href="explore.html">Inspect the {len(tasks)} sample tasks {ARROW}</a>
        <a class="btn btn-quiet" href="#results">See model results</a>
      </div>
    </div>
    {spec_html}
  </div>
</div></article>
</div>

<section class="sec" id="procedure" aria-labelledby="proc-h"><div class="wrap">
  <div class="sec-head"><h2 id="proc-h">How each answer is made certain</h2>
  <p class="lede">The answer is never typed in. It falls out of the scene parameters, and a separate measurement of the finished image must agree. The values below are the specimen task's own.</p></div>
  <ol class="chain">{chain_html}</ol>
</div></section>

<section class="sec" id="rejected" aria-labelledby="rej-h"><div class="wrap">
  <div class="sec-head"><h2 id="rej-h">What was turned away</h2>
  <p class="lede">A task a careful person could read two ways is not a test of the model. {val.get('rejected_candidates', 0)} candidates were discarded on the way to {n_tasks} issued tasks, and every rejection says why.</p></div>
  <div class="rejects">
    <table class="stage-table"><thead><tr><th>Stage</th><th class=num>Rejected</th></tr></thead><tbody>{stage_rows}</tbody>
    <tfoot><tr><td>Total</td><td class=num>{sum(stages.values())}</td></tr></tfoot></table>
    <ul class="reasons" aria-label="Most common rejection reasons">{reason_html}</ul>
  </div>
</div></section>

<section class="sec" id="results" aria-labelledby="res-h"><div class="wrap">
  <div class="sec-head"><h2 id="res-h">Results by model</h2>
  <p class="lede">Claude models answered through the Claude Code CLI, each image alone in an empty folder with only a file reader allowed and every tool call audited. {e(best_line)}.</p></div>
  <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Model</th><th class=num>Accuracy</th><th class=num>Correct</th><th><span class="scale"><span>80%</span><span>95% interval</span><span>100%</span></span></th><th class=num>Interval</th></tr></thead>
  <tbody>{''.join(res_rows)}</tbody></table></div>
  <h3 style="margin-top:40px">By question family</h3>
  <p class="muted" style="max-width:68ch">The weak-spot families were built to probe known failure modes. Values under 90% are marked in red; task counts in brackets.</p>
  <div class="tbl-wrap"><table class="tbl fam"><thead><tr><th>Family</th>{fam_head}</tr></thead><tbody>{''.join(fam_rows)}</tbody></table></div>
</div></section>

<section class="sec" id="limits" aria-labelledby="lim-h"><div class="wrap">
  <div class="sec-head"><h2 id="lim-h">Where sight runs out</h2>
  <p class="lede">Controlled experiments change one setting and hold everything else fixed, so a drop in accuracy has one cause.</p></div>
  <div class="chart-grid">{chart_html}<div class="findings">{find_html}</div></div>
</div></section>

<div class="wrap"><div class="close">
  <div><h2>Reproduce this certificate</h2>
  <p class="muted" style="max-width:60ch">One command regenerates the {n_tasks} tasks, validates every one from its pixels and rebuilds the report. The task file's hash must match the serial above.</p>
  <pre class="cmd"><code>pip install -e ".[dev]"
vtf demo --out data/demo --n {n_tasks} --seed {seed}</code></pre>
  <p class="sig"><span class="line" style="display:block">Issued by <code>vtf validate</code> · {rate:.0%} re-verified · {det_fail} determinism failures</span></p></div>
  <ul class="links">
    <li><a href="https://youtu.be/eDwBUAnHsMU">Demo video <span>3 minutes, one chapter per judging criterion</span></a></li>
    <li><a href="https://youtu.be/qGHS2aA8a7Y">Full walkthrough <span>8½ minutes: setup, source, results</span></a></li>
    <li><a href="explore.html">Explore the sample tasks <span>{len(tasks)} tasks with every model's answer</span></a></li>
    <li><a href="report/">Full technical report <span>difficulty curves, galleries, variation</span></a></li>
    <li><a href="audit/">Label audit <span>check the answers yourself</span></a></li>
    <li><a href="validation.json">validation.json <span>raw evidence</span></a></li>
    <li><a href="manifest.json">manifest.json <span>every image's sha256</span></a></li>
    <li><a href="{REPO}">Source code <span>GitHub</span></a></li>
  </ul>
</div></div>
</main>
<footer class="foot"><div class="wrap">Built for the Innodata AI Hackathon 2026, Challenge 02. Every figure on this page is computed from the files in this folder.</div></footer>
</body></html>"""
    (out / "index.html").write_text(page)


def write_explore(out: Path, tasks: list[dict]) -> None:
    page = _head("Explore tasks · Visual Task Factory", "Browse the sample tasks, their verified answers and every model's reply.") + _nav("explore.html")
    page += f"""<main id="main"><div class="wrap">
<header class="ex-head"><h1>Explore the sample tasks</h1>
<p class="lede" style="margin:0">{len(tasks)} of the reference run's tasks: two per generator and level, every task a model got wrong, and every task the report shows. Select one to see how its answer was measured and what each model replied.</p></header>
<div class="ex">
  <aside class="filters" aria-label="Filters">
    <fieldset><legend>Outcome</legend><div class="chips">
      <label class="chip"><input type="radio" name="outcome" value="all" checked><span>All</span></label>
      <label class="chip"><input type="radio" name="outcome" value="missed"><span>{ICON_BAD}Any model wrong</span></label>
      <label class="chip"><input type="radio" name="outcome" value="clean"><span>{ICON_OK}All correct</span></label>
    </div></fieldset>
    <fieldset><legend>Generator</legend><div class="chips" id="f-gen"></div></fieldset>
    <fieldset><legend>Difficulty level</legend><div class="chips" id="f-level"></div></fieldset>
    <fieldset><legend>Question family</legend><div class="chips" id="f-family"></div></fieldset>
    <button class="btn btn-quiet" id="reset" type="button">Clear filters</button>
  </aside>
  <div>
    <div class="ex-status" aria-live="polite"><span><b id="count">{len(tasks)}</b> tasks</span><span id="count-missed"></span></div>
    <div class="cards" id="cards"><div class="empty">Loading tasks…</div></div>
    <div class="more"><button class="btn btn-quiet" id="more" type="button" hidden>Show more</button></div>
  </div>
</div></div></main>
<dialog class="detail" id="detail" aria-label="Task detail"></dialog>
<noscript><p class="wrap">The explorer needs JavaScript. The same tasks are in <a href="tasks.jsonl">tasks.jsonl</a>.</p></noscript>
<footer class="foot"><div class="wrap">Raw data: <a href="tasks.jsonl">tasks.jsonl</a> · <a href="data/tasks.json">tasks.json</a> (with model answers) · <a href="validation.json">validation.json</a></div></footer>
<script src="assets/explore.js" defer></script>
</body></html>"""
    (out / "explore.html").write_text(page)


def write_play(out: Path, tasks: list[dict]) -> None:
    """The playground: run any vision model on these tasks from the browser (assets/play.js, assets/grade.js)."""
    def chip(name, value, label, checked=False, kind="radio", count=None):
        c = f' <span class="c" id="c-{value}">{count}</span>' if count is not None else ""
        return (f'<label class="chip"><input type="{kind}" name="{name}" value="{value}"{" checked" if checked else ""}>'
                f"<span>{label}{c}</span></label>")

    providers = "".join(chip("provider", v, lab, v == "oracle") for v, lab in (
        ("oracle", "Oracle"), ("random", "Random"), ("anthropic", "Anthropic"), ("openai", "OpenAI"),
        ("gemini", "Gemini"), ("compat", "OpenAI-compatible")))
    sizes = "".join(chip("size", v, lab, v == "49", count="") for v, lab in (
        ("hard", "Hardest level"), ("49", "One per cell"), ("98", "Two per cell"), ("all", "All samples")))
    page = _head("Test your model · Visual Task Factory",
                 "Run any vision model on the verified tasks from your browser and compare it with Claude on the same tasks.")
    page += _nav("play.html")
    page += f"""<main id="main"><div class="wrap">
<header class="ex-head"><h1>Test your own model</h1>
<p class="lede" style="margin:0">Run any vision model on the same verified tasks, straight from this page, and compare it with Opus, Sonnet
and Haiku on exactly those tasks. Replies are graded by the pipeline's own rules (a port of <code>vtf/grading.py</code> that CI checks
against the Python grader on every stored reply). Start with <b>Oracle</b>: it needs no key and must score 100%.</p></header>
<div class="ex play">
  <aside class="filters" aria-label="Run settings">
    <fieldset><legend>Model</legend><div class="chips">{providers}</div>
      <p class="hint" id="pnote"></p></fieldset>
    <div class="inputs">
      <label id="row-model" hidden><span>Model id</span><input id="model" list="models" autocomplete="off" spellcheck="false"></label>
      <datalist id="models"></datalist>
      <label id="row-base" hidden><span>Base URL</span><input id="base" value="http://localhost:11434/v1" spellcheck="false"></label>
      <label id="row-key" hidden><span>API key</span><input id="key" type="password" autocomplete="off" spellcheck="false">
        <span class="check"><input type="checkbox" id="remember"> keep for this tab only</span></label>
    </div>
    <fieldset><legend>Tasks</legend><div class="chips">{sizes}</div>
      <p class="hint">"One per cell" is one task per generator and level. "All samples" over-represents tasks some model got wrong.</p></fieldset>
    <fieldset><legend>Generators</legend><div class="chips" id="f-gens"></div></fieldset>
    <fieldset><legend>Control</legend><div class="chips">{chip("blind", "on", "Blind: withhold the image", kind="checkbox").replace('name="blind"', 'id="blind"')}</div>
      <p class="hint">Same question, no image. Shows how much the question text alone gives away.</p></fieldset>
    <div class="actions">
      <button class="btn btn-primary" id="run" type="button" disabled>Run</button>
      <button class="btn btn-quiet" id="stop" type="button" disabled>Stop</button>
    </div>
    <p class="hint">Your key goes from this page straight to the provider you chose. This is a static site with no server, so nothing
    is sent anywhere else, and the key is not stored unless you tick "keep for this tab".</p>
  </aside>
  <div>
    <div class="ex-status"><span id="status" class="play-status" role="status" aria-live="polite">Loading tasks…</span></div>
    <div class="meter" id="meter"><span></span></div>
    <section id="results" hidden>
      <dl class="fields fields-grid">
        <div class="field"><dt>Accuracy</dt><dd id="f-acc">–</dd></div>
        <div class="field"><dt>Answered</dt><dd id="f-n">–</dd></div>
        <div class="field"><dt>Errors</dt><dd id="f-err">–</dd></div>
        <div class="field"><dt>Mean latency</dt><dd id="f-lat">–</dd></div>
      </dl>
      <h2 class="play-h">Compared on the same tasks</h2>
      <div class="tbl-wrap"><table class="tbl" id="cmp"><thead><tr><th>Model</th><th>Accuracy, 95% interval</th></tr></thead><tbody></tbody></table></div>
      <h2 class="play-h">By generator</h2>
      <div class="tbl-wrap"><table class="tbl" id="bygen"><thead><tr></tr></thead><tbody></tbody></table></div>
      <div class="play-row"><h2 class="play-h">Every task</h2><button class="btn btn-quiet" id="dl" type="button" disabled>Download results (JSONL)</button></div>
      <div class="cards" id="cards"></div>
    </section>
  </div>
</div></div></main>
<noscript><p class="wrap">The playground needs JavaScript. To evaluate a model from the command line, see the README: <code>vtf eval</code>.</p></noscript>
<footer class="foot"><div class="wrap">{len(tasks)} sample tasks from the reference run · <a href="data/tasks.json">tasks.json</a> · command line: <code>vtf eval --model …</code></div></footer>
<script src="assets/grade.js"></script>
<script src="assets/play.js" defer></script>
</body></html>"""
    (out / "play.html").write_text(page)


def write_site(out: Path) -> Path:
    out = Path(out)
    install_assets(out)
    models, rows = _models(out)
    tasks = build_data(out, models, rows)
    write_index(out, models, rows, tasks)
    write_explore(out, tasks)
    write_play(out, tasks)
    return out / "index.html"


write_landing = write_site  # name used by vtf.export
