"""Landing page for the exported samples, so the folder can be served as a static site (e.g. `vercel deploy samples`)."""
from __future__ import annotations

import html
import json
from pathlib import Path

from vtf.stats import display_name, wilson
from vtf.util import read_jsonl, read_results

REPO = "https://github.com/BrawlerXull/innodata"

SWEEPS = {
    "crowd_n": "Counting: accuracy vs. number of objects",
    "crowd_dense_haiku": "Counting: Haiku's breaking point, 36 scenes per point",
    "crowd_reason": "Counting: does step-by-step prompting help?",
    "wires_n": "Line tracing: accuracy vs. number of wires",
    "bar_truncation": "Misleading axis: truncated vs. honest bar charts",
}

PAGE = """<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Visual Task Factory</title>
<meta name=description content="Synthetic visual reasoning tasks with machine-verified answers, and where vision models break.">
<style>
:root{{--bg:#fbfbfa;--fg:#1d1d1f;--muted:#6b6b70;--card:#fff;--line:#e4e4e7;--accent:#2f5fd0}}
@media (prefers-color-scheme: dark){{:root{{--bg:#141416;--fg:#ececf0;--muted:#9a9aa3;--card:#1d1d21;--line:#2e2e34;--accent:#7aa2ff}}}}
body{{background:var(--bg);color:var(--fg);font:16px/1.55 -apple-system,system-ui,sans-serif;margin:0}}
main{{max-width:980px;margin:0 auto;padding:32px 18px 64px}}
h1{{font-size:2rem;margin:0 0 4px}} h2{{margin-top:40px;font-size:1.25rem}}
.lead{{color:var(--muted);font-size:1.05rem;margin:0 0 20px}}
a{{color:var(--accent)}}
.nav{{display:flex;flex-wrap:wrap;gap:10px;margin:18px 0 8px}}
.nav a{{text-decoration:none;border:1px solid var(--line);background:var(--card);padding:8px 14px;border-radius:8px;color:var(--fg)}}
.nav a.primary{{background:var(--accent);color:#fff;border-color:var(--accent)}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:24px 0}}
.stat{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}}
.stat b{{display:block;font-size:1.6rem;font-variant-numeric:tabular-nums}} .stat span{{color:var(--muted);font-size:.9rem}}
table{{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden}}
th,td{{text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}}
th{{font-size:.85rem;color:var(--muted);font-weight:600}}
img{{max-width:100%;border-radius:8px;border:1px solid var(--line);background:#fff}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px}}
figure{{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}}
figcaption{{font-size:.9rem;color:var(--muted);margin-top:6px}}
ol li{{margin:4px 0}} code{{font-size:.9em}}
footer{{margin-top:48px;color:var(--muted);font-size:.85rem}}
</style></head><body><main>
<h1>Visual Task Factory</h1>
<p class=lead>Generates visual reasoning tasks (charts, clocks, graphs, tables, shapes, crowds, wires) whose answers are
<b>guaranteed correct</b>, then measures exactly where vision models stop seeing.</p>
<div class=nav>
<a class=primary href="report/">Full results report</a>
<a href="audit/">Label audit</a>
<a href="{repo}">Source code</a>
<a href="tasks.jsonl">Sample tasks (JSONL)</a>
<a href="validation.json">Validation evidence</a>
<a href="manifest.json">Manifest + hashes</a>
</div>
<div class=stats>{stats}</div>

<h2>How a task is made</h2>
<ol>
<li><b>Sample</b> scene parameters from a seed. The parameters are the ground truth.</li>
<li><b>Render</b> the image deterministically (same seed, byte-identical PNG on any machine).</li>
<li><b>Ask</b> a question whose answer follows from the parameters.</li>
<li><b>Verify</b> independently: a second code path re-derives the answer from the pixels (measuring bars, counting
components, reading clock hands, tracing wires). Both must agree.</li>
<li><b>Filter ambiguity</b>: anything a careful person could answer differently is rejected, and the reason is logged.</li>
</ol>

<h2>Model results (all {n_tasks} tasks, 95% Wilson intervals)</h2>
<table><thead><tr><th>Model</th><th>Accuracy</th><th>95% CI</th><th>Answered</th></tr></thead><tbody>{rows}</tbody></table>

<h2>Examples</h2>
<figure><img src="gallery.png" alt="One example task per question family with each model's answer">
<figcaption>One task per question family; each model's answer in green (right) or red (wrong).</figcaption></figure>

<h2>Controlled experiments</h2>
<p>One setting varied at a time, everything else fixed, to find where each model breaks.</p>
<div class=grid>{sweeps}</div>

<footer>All tasks are reproducible from the seed: <code>vtf demo --out data/demo --n {n_tasks} --seed {seed}</code>.
Models were queried through the Claude Code CLI, each image alone in an empty folder
with only the Read tool and every tool call audited.</footer>
</main></body></html>"""


def write_landing(out: Path) -> Path:
    """Write out/index.html from the exported files (validation, manifest, results, sweeps)."""
    from vtf.report import BASELINES

    e = html.escape
    val = json.loads((out / "validation.json").read_text()) if (out / "validation.json").exists() else {}
    man = json.loads((out / "manifest.json").read_text()) if (out / "manifest.json").exists() else {}
    n_tasks = val.get("tasks") or man.get("counts", {}).get("tasks", "?")
    gens = sorted({t["generator"] for t in read_jsonl(out / "tasks.jsonl")})

    rows = []
    for f in sorted((out / "results").glob("*.jsonl")):
        if f.stem.split("-")[0] in BASELINES:
            continue
        rs = read_results(f)
        if not rs:
            continue
        k, n = sum(r["correct"] for r in rs), len(rs)
        lo, hi = wilson(k, n)
        rows.append((k / n, f"<tr><td>{e(display_name(f.stem, rs))}</td><td><b>{k / n:.1%}</b> ({k}/{n})</td>"
                            f"<td>{lo:.1%} – {hi:.1%}</td><td>{n}</td></tr>"))
    rows.sort(key=lambda x: -x[0])

    stats = [(f"{n_tasks}", "verified tasks in the full run"),
             (f"{val.get('reverification_pass_rate', 0):.0%}", "answers re-derived from pixels"),
             (f"{len(val.get('determinism_failures', []))} / {val.get('determinism_checked', '?')}",
              "determinism failures (regenerated from seed)"),
             (f"{val.get('rejected_candidates', '?')}", "ambiguous candidates rejected, with reasons"),
             (f"{len(gens)} × 7", "generators × difficulty levels")]

    figs = []
    for name, title in SWEEPS.items():
        if (out / "sweeps" / name / "sweep.png").exists():
            figs.append(f"<figure><img loading=lazy src='sweeps/{name}/sweep.png' alt='{e(title)}'>"
                        f"<figcaption>{e(title)}</figcaption></figure>")

    page = PAGE.format(
        repo=REPO, n_tasks=n_tasks, seed=man.get("config", {}).get("seed", "?"),
        stats="".join(f"<div class=stat><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in stats),
        rows="".join(r for _, r in rows) or "<tr><td colspan=4>No model results yet.</td></tr>",
        sweeps="".join(figs))
    (out / "index.html").write_text(page)
    return out / "index.html"
