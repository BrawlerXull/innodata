"""Human label audit: a static page to check a random sample of tasks by eye, and a summariser for the result."""
from __future__ import annotations

import html
import json
import random
from collections import Counter
from pathlib import Path

from vtf.stats import fmt_acc
from vtf.util import read_jsonl, read_results, write_jsonl

PAGE = """{head}{nav}<main id="main"><div class="wrap">
<header class="ex-head"><h1>Label audit</h1>
<p class="lede" style="margin:0">{n} tasks to check by eye. Look at each image and decide whether the <b>stored answer</b> is right; mark it
<b>ambiguous</b> if a careful person could reasonably give a different answer. Tasks marked suspect (several models wrong) come first,
because every labelling problem found so far looked like that; the rest are a random sample. Your marks stay in this browser.</p></header>
<div class="audit">{cards}</div>
</div></main>
<div class="audit-bar" role="region" aria-label="Audit progress"><div class="wrap">
<div class="audit-prog"><span id="prog" aria-live="polite"></span><span class="meter" aria-hidden="true"><span id="meter"></span></span></div>
<button class="btn btn-primary" id="dl" type="button">Download audit.json</button></div></div>
<footer class="foot"><div class="wrap">Then run <code>vtf audit-summary --file audit.json</code> for the label accuracy with a 95% interval.</div></footer>
<script>
const KEY="vtf-audit-{seed}-{n}";let st={{}};try{{st=JSON.parse(localStorage.getItem(KEY)||"{{}}")}}catch(e){{}}
function save(){{try{{localStorage.setItem(KEY,JSON.stringify(st))}}catch(e){{}};prog()}}
function prog(){{const d=Object.values(st).filter(x=>x.v).length;document.getElementById("prog").textContent=d+" of {n} marked";
 document.getElementById("meter").style.transform="scaleX("+(d/{n})+")"}}
document.querySelectorAll(".acard").forEach(c=>{{const id=c.dataset.id;const s=st[id]||{{}};
 if(s.v)c.dataset.v=s.v;
 c.querySelectorAll(".seg button").forEach(b=>{{b.setAttribute("aria-pressed",s.v===b.dataset.v);
  b.onclick=()=>{{st[id]={{...(st[id]||{{}}),v:b.dataset.v}};c.dataset.v=b.dataset.v;c.querySelectorAll(".seg button").forEach(x=>x.setAttribute("aria-pressed",x===b));save()}}}});
 const note=c.querySelector(".note");note.value=s.note||"";note.oninput=()=>{{st[id]={{...(st[id]||{{}}),note:note.value}};save()}}}});
document.getElementById("dl").onclick=()=>{{const blob=new Blob([JSON.stringify({{seed:{seed},n:{n},marks:st}},null,2)],{{type:"application/json"}});
 const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="audit.json";a.click()}};prog();
</script></body></html>"""


def find_suspects(data: Path) -> list[dict]:
    """Tasks most likely to hide a labelling problem: several real models wrong, especially with different answers.

    Every dataset ambiguity found so far showed this signature, so suspects are audited first.
    """
    from vtf.report import BASELINES

    preds: dict[str, dict[str, tuple]] = {}
    for f in sorted((data / "results").glob("*.jsonl")):
        if f.stem.split("-")[0] in BASELINES or f.stem.endswith("-reason"):
            continue
        for r in read_results(f):
            preds.setdefault(r["id"], {})[f.stem] = (r["correct"], json.dumps(r["pred"]))
    out = []
    for tid, by_model in preds.items():
        wrong = {k: p for k, (ok, p) in by_model.items() if not ok}
        if len(by_model) >= 2 and len(wrong) >= 2:
            out.append({"id": tid, "models_wrong": len(wrong), "models_answered": len(by_model),
                        "distinct_wrong_answers": len(set(wrong.values())), "wrong": wrong})
    out.sort(key=lambda x: (-x["models_wrong"], -x["distinct_wrong_answers"], x["id"]))
    return out


def build_audit(data_dir: str, n: int = 50, seed: int = 0, suspects: bool = True) -> Path:
    data = Path(data_dir)
    tasks = read_jsonl(data / "tasks.jsonl")
    tmap = {t["id"]: t for t in tasks}
    sus = [s for s in find_suspects(data) if s["id"] in tmap] if suspects else []
    sus_ids = [s["id"] for s in sus]
    rest = [t for t in tasks if t["id"] not in set(sus_ids)]
    sample = [tmap[i] for i in sus_ids] + sorted(random.Random(seed).sample(rest, min(n, len(rest))), key=lambda t: t["id"])
    why = {s["id"]: s for s in sus}
    e = html.escape
    cards = []
    for i, t in enumerate(sample, 1):
        tol = f" ±{t['tolerance']}" if t["tolerance"] else ""
        flag = ""
        if t["id"] in why:
            w = why[t["id"]]
            flag = (f'<span class="suspect">Suspect · {w["models_wrong"]} of {w["models_answered"]} models wrong, '
                    f'{w["distinct_wrong_answers"]} different wrong answers</span>')
        cards.append(
            f'<article class="acard" data-id="{e(t["id"])}" aria-labelledby="q{i}"><div class="aimg"><img loading=lazy src="../{e(t["image"])}" '
            f'alt="{e(t["generator"])} task image"></div><div class="abody"><p class="meta"><span>#{i}</span><span class="mono">{e(t["id"])}</span>'
            f'<span>level {t["difficulty"]}</span></p>{flag}<h2 class="aq" id="q{i}">{e(t["question"])}</h2>'
            f'<p class="astored">Stored answer <b>{e(t["answer"] if isinstance(t["answer"], str) else json.dumps(t["answer"]))}</b><span class="muted">{e(tol)}</span></p>'
            f'<div class="seg" role="group" aria-label="Is the stored answer right?">'
            '<button type="button" data-v="correct" aria-pressed="false">Correct</button>'
            '<button type="button" data-v="wrong" aria-pressed="false">Wrong</button>'
            '<button type="button" data-v="ambiguous" aria-pressed="false">Ambiguous</button></div>'
            f'<label class="sr-only" for="n{i}">Note for task {i}</label><input class="note" id="n{i}" placeholder="Note (optional)"></div></article>')
    out = data / "audit"
    out.mkdir(exist_ok=True)
    from vtf.theme import head_html, install_assets, nav_html

    install_assets(data)
    page = PAGE.format(n=len(sample), seed=seed, cards="\n".join(cards), head=head_html("../", "Label audit · Visual Task Factory",
                       "Check the stored answers by eye."), nav=nav_html("../", "audit/"))
    (out / "index.html").write_text(page)
    write_jsonl(out / "suspects.jsonl", sus)
    print(f"audit page written to {out / 'index.html'} ({len(sus)} suspects first, then {len(sample) - len(sus)} random tasks)")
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
