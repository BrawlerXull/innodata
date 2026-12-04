"""Human label audit: a static page to check a random sample of tasks by eye, and a summariser for the result."""
from __future__ import annotations

import html
import json
import random
from collections import Counter
from pathlib import Path

from vtf.stats import fmt_acc
from vtf.util import read_jsonl

PAGE = """<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Label Audit</title><style>
:root{{--bg:#fbfbfa;--fg:#1d1d1f;--muted:#6b6b70;--card:#fff;--line:#e4e4e7;--ok:#1a7f37;--bad:#c4302b;--warn:#9a6700}}
@media (prefers-color-scheme: dark){{:root{{--bg:#141416;--fg:#ececf0;--muted:#9a9aa3;--card:#1d1d21;--line:#2e2e34;--ok:#4ac26b;--bad:#ff6b61;--warn:#d4a72c}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 -apple-system,system-ui,sans-serif;margin:0}}
main{{max-width:900px;margin:0 auto;padding:20px 16px 80px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:14px 0}}
.card img{{max-width:100%;background:#fff;border-radius:6px}}
.ans{{font-weight:700;color:var(--ok)}} .muted{{color:var(--muted);font-size:13px}}
.btns button{{font:inherit;padding:6px 14px;margin:6px 6px 0 0;border-radius:6px;border:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}}
.btns button.on[data-v=correct]{{background:var(--ok);color:#fff}} .btns button.on[data-v=wrong]{{background:var(--bad);color:#fff}}
.btns button.on[data-v=ambiguous]{{background:var(--warn);color:#fff}}
input.note{{width:100%;box-sizing:border-box;margin-top:8px;padding:6px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg)}}
#bar{{position:fixed;bottom:0;left:0;right:0;background:var(--card);border-top:1px solid var(--line);padding:10px 16px;display:flex;gap:12px;align-items:center;justify-content:center}}
#bar button{{font:inherit;padding:8px 16px;border-radius:6px;border:0;background:#2f5fd0;color:#fff;cursor:pointer}}
</style></head><body><main>
<h1>Label audit: {n} random tasks</h1>
<p class=muted>For each task, look at the image and decide whether the <b>stored answer</b> is right.
Mark it <b>ambiguous</b> if a careful person could reasonably give a different answer. Your marks are saved in this browser.
When you're done, download the results and run <code>vtf audit-summary --file audit.json</code>.</p>
{cards}
</main><div id=bar><span id=prog></span><button id=dl>Download audit.json</button></div>
<script>
const KEY="vtf-audit-{seed}-{n}";let st={{}};try{{st=JSON.parse(localStorage.getItem(KEY)||"{{}}")}}catch(e){{}}
function save(){{try{{localStorage.setItem(KEY,JSON.stringify(st))}}catch(e){{}};prog()}}
function prog(){{const d=Object.values(st).filter(x=>x.v).length;document.getElementById("prog").textContent=d+" / {n} marked"}}
document.querySelectorAll(".card").forEach(c=>{{const id=c.dataset.id;const s=st[id]||{{}};
 c.querySelectorAll(".btns button").forEach(b=>{{if(s.v===b.dataset.v)b.classList.add("on");
  b.onclick=()=>{{st[id]={{...(st[id]||{{}}),v:b.dataset.v}};c.querySelectorAll(".btns button").forEach(x=>x.classList.toggle("on",x===b));save()}}}});
 const note=c.querySelector(".note");note.value=s.note||"";note.oninput=()=>{{st[id]={{...(st[id]||{{}}),note:note.value}};save()}}}});
document.getElementById("dl").onclick=()=>{{const blob=new Blob([JSON.stringify({{seed:{seed},n:{n},marks:st}},null,2)],{{type:"application/json"}});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="audit.json";a.click()}};prog();
</script></body></html>"""


def build_audit(data_dir: str, n: int = 50, seed: int = 0) -> Path:
    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")
    sample = sorted(random.Random(seed).sample(tasks, min(n, len(tasks))), key=lambda t: t["id"])
    e = html.escape
    cards = []
    for i, t in enumerate(sample, 1):
        tol = f" (±{t['tolerance']})" if t["tolerance"] else ""
        cards.append(
            f"<div class=card data-id='{e(t['id'])}'><div class=muted>#{i} · {e(t['id'])} · level {t['difficulty']}</div>"
            f"<img loading=lazy src='../{e(t['image'])}' alt=''><p><b>{e(t['question'])}</b></p>"
            f"<p>Stored answer: <span class=ans>{e(json.dumps(t['answer']))}</span>{e(tol)}</p>"
            "<div class=btns><button data-v=correct>Correct</button><button data-v=wrong>Wrong</button>"
            "<button data-v=ambiguous>Ambiguous</button></div><input class=note placeholder='note (optional)'></div>")
    out = data / "audit"
    out.mkdir(exist_ok=True)
    page = PAGE.format(n=len(sample), seed=seed, cards="\n".join(cards))
    (out / "index.html").write_text(page)
    print(f"audit page written to {out / 'index.html'} ({len(sample)} tasks)")
    return out / "index.html"


def summarize_audit(file: str) -> dict:
    try:
        marks = json.loads(Path(file).read_text())["marks"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as e:
        raise SystemExit(f"{file}: not an audit.json downloaded from the audit page ({type(e).__name__})") from None
    c = Counter(m.get("v") for m in marks.values() if m.get("v"))
    n = sum(c.values())
    s = {"audited": n, "correct": c["correct"], "wrong": c["wrong"], "ambiguous": c["ambiguous"],
         "label_accuracy": fmt_acc(c["correct"], n),
         "flagged": {k: m for k, m in marks.items() if m.get("v") in ("wrong", "ambiguous")}}
    print(json.dumps(s, indent=2))
    return s
