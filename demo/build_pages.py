"""Build the demo-only pages (setup terminal, source view, engineering, deliverables) from the real repo."""
import json, os, subprocess

S = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(S, "site")
REPO = os.environ.get("VTF_REPO", os.path.dirname(S))  # repo root; this folder is demo/

HEAD = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><link rel="stylesheet" href="assets/site.css"><style>
body{{background:var(--paper);margin:0}}
.term{{background:#121a33;border-radius:8px;box-shadow:0 18px 40px -20px rgb(27 47 107/.6);display:flex;flex-direction:column;overflow:hidden;border:1px solid #24305a}}
.term-bar{{display:flex;align-items:center;gap:8px;padding:10px 14px;background:#1b2547;color:#9aa6cf;font:12px var(--mono)}}
.term-bar i{{width:11px;height:11px;border-radius:50%;background:#3a4676;display:inline-block}}
.term-body{{flex:1;padding:16px 18px;font:13px/1.55 var(--mono);color:#dfe5f7;overflow:hidden;white-space:pre-wrap;word-break:break-word}}
.prompt{{color:#7fa2ff}}.cmd{{color:#fff}}.out{{color:#b9c3e3}}.okl{{color:#7fd6a4}}.dim{{color:#7a86ad}}
.caret{{display:inline-block;width:8px;height:15px;background:#dfe5f7;vertical-align:-3px;animation:blink 1s steps(1) infinite}}
@keyframes blink{{50%{{opacity:0}}}}
.kicker{{font:600 12px/1 var(--sans,system-ui);letter-spacing:.1em;text-transform:uppercase;color:var(--navy);opacity:.75;margin:0 0 8px}}
h2.t{{font:600 26px/1.15 var(--serif);margin:0 0 6px;color:var(--ink,#16213e)}}
p.sub{{margin:0 0 18px;color:var(--muted,#5a6480);font-size:15px}}
.reveal{{opacity:0;transform:translateY(10px);transition:opacity 420ms cubic-bezier(.23,1,.32,1),transform 420ms cubic-bezier(.23,1,.32,1)}}
.reveal.on{{opacity:1;transform:none}}
{css}</style></head><body>"""


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def run(cmd):
    return subprocess.run(cmd, shell=True, cwd=REPO, capture_output=True, text=True).stdout


# ---------------------------------------------------------------- setup.html
help_out = run(".venv/bin/vtf --help").rstrip().splitlines()
setup = {
    "steps": [
        {"cmd": "git clone https://github.com/BrawlerXull/innodata && cd innodata", "out": ["Cloning into 'innodata'..."]},
        {"cmd": 'python3.12 -m venv .venv && .venv/bin/pip install -e ".[claude,dev]"',
         "out": ["Successfully installed visual-task-factory-0.2.0"], "ok": True},
        {"cmd": "vtf --help", "out": help_out},
        {"cmd": "pytest -q", "out": ["................................................................ [100%]",
                                      "64 passed in 85.30s (0:01:25)"], "ok": True},
        {"cmd": "vtf demo --out data/demo --n 980", "out": ["# offline end-to-end: generate, validate, baselines, report"], "dim": True},
    ]
}
SETUP_CSS = """
.stage{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);gap:26px;padding:30px 34px;height:100vh;box-sizing:border-box}
.side{display:flex;flex-direction:column;gap:14px}
.box{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:14px 16px}
.box h3{font:600 15px/1.2 var(--serif);margin:0 0 8px}
.box pre{margin:0;font:12.5px/1.55 var(--mono);background:#eef2f8;border:1px solid var(--rule);padding:8px 10px;border-radius:3px;white-space:pre-wrap}
.box ul{margin:0;padding-left:18px;font-size:14px;line-height:1.55}
.box p{margin:6px 0 0;font-size:13.5px;color:var(--muted,#5a6480)}
"""
html = HEAD.format(title="vtf · setup", css=SETUP_CSS) + f"""
<div class="stage">
 <div class="term"><div class="term-bar"><i></i><i></i><i></i><span style="margin-left:8px">innodata — zsh</span></div><div class="term-body" id="tb"></div></div>
 <div class="side">
  <div><p class="kicker">README · Quick start</p><h2 class="t">Setup in two commands</h2><p class="sub">Python 3.12, no API key needed for the offline demo.</p></div>
  <div class="box reveal" id="b0"><h3>Install</h3><pre>python3.12 -m venv .venv
.venv/bin/pip install -e ".[claude,dev]"</pre></div>
  <div class="box reveal" id="b1"><h3>Run everything offline</h3><pre>vtf demo --out data/demo --n 980</pre><p>Generates 980 tasks, validates them, runs oracle and random baselines, writes the HTML report.</p></div>
  <div class="box reveal" id="b2"><h3>Also included</h3><ul><li>Dockerfile: <code>docker build -t vtf .</code></li><li>CI on every push: ruff, 64 tests, a 70-task smoke run</li><li>Evaluate Claude with an API key or a Claude Code login</li></ul></div>
 </div>
</div>
<script>const SETUP={json.dumps(setup)};
const tb=document.getElementById("tb"),sleep=ms=>new Promise(r=>setTimeout(r,ms));
const esc=s=>String(s).replace(/[&<>]/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;"}}[c]));
const caret=document.createElement("span");caret.className="caret";tb.appendChild(caret);
function line(h,c){{const s=document.createElement("div");s.className=c||"out";s.innerHTML=h;tb.insertBefore(s,caret);tb.scrollTop=tb.scrollHeight;return s}}
async function type(cmd){{const l=line('<span class="prompt">$ </span><span class="cmd"></span>',"");const c=l.querySelector(".cmd");for(const ch of cmd){{c.textContent+=ch;await sleep(26)}}await sleep(250)}}
window.box=i=>document.getElementById("b"+i).classList.add("on");
window.step=async i=>{{const s=SETUP.steps[i];await type(s.cmd);for(const o of s.out){{line(esc(o),s.ok?"okl":s.dim?"dim":"out");await sleep(s.out.length>6?28:200)}}}};
</script></body></html>"""
open(os.path.join(SITE, "setup.html"), "w").write(html)

# ---------------------------------------------------------------- code.html
def lines(path, a, b):
    L = open(os.path.join(REPO, path)).read().splitlines()
    return [[i, L[i - 1]] for i in range(a, b + 1)]


files = [
    {"path": "vtf/factory.py", "title": "The pipeline: sample, render, filter, verify, keep", "code": lines("vtf/factory.py", 26, 86)},
    {"path": "vtf/generators/base.py", "title": "One interface for every generator", "code": lines("vtf/generators/base.py", 42, 75)},
    {"path": "vtf/generators/bar_chart.py", "title": "Independent check: measure the bars in the PNG", "code": lines("vtf/generators/bar_chart.py", 262, 277)},
]
tree = []
for f in sorted(os.listdir(os.path.join(REPO, "vtf"))):
    if f.endswith(".py"):
        tree.append(["vtf/" + f, f, sum(1 for _ in open(os.path.join(REPO, "vtf", f))), 1])
tree.insert(0, ["vtf/", "vtf/", None, 0])
gi = [t[0] for t in tree].index("vtf/factory.py")
tree.insert(len(tree), ["vtf/generators/", "generators/", None, 1])
for f in sorted(os.listdir(os.path.join(REPO, "vtf/generators"))):
    if f.endswith(".py"):
        tree.append(["vtf/generators/" + f, f, sum(1 for _ in open(os.path.join(REPO, "vtf/generators", f))), 2])
tree += [["tests/", "tests/", None, 0], ["tests/test_factory.py", "test_factory.py", None, 1], ["tests/test_grading.py", "test_grading.py", None, 1],
         ["tests/test_stats.py", "test_stats.py", None, 1], ["docs/TECHNICAL.md", "docs/TECHNICAL.md", None, 0], ["README.md", "README.md", None, 0]]
CODE_CSS = """
.stage{display:grid;grid-template-columns:250px minmax(0,1fr);gap:22px;padding:26px 30px;height:100vh;box-sizing:border-box}
.tree{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:12px 8px;font:12.5px/1 var(--mono);overflow:hidden}
.tree div{display:flex;justify-content:space-between;padding:4px 8px;border-radius:3px;color:#3a4566;transition:background 250ms,color 250ms}
.tree div.dir{color:var(--navy);font-weight:600}
.tree div span.n{color:#97a0b8;font-size:11px}
.tree div.on{background:var(--navy);color:#fff}.tree div.on span.n{color:#c9d3f2}
.right{display:flex;flex-direction:column;min-width:0}
.code{flex:1;background:#121a33;border-radius:8px;border:1px solid #24305a;overflow:hidden;position:relative;box-shadow:0 18px 40px -20px rgb(27 47 107/.6)}
.code .bar{padding:9px 14px;background:#1b2547;color:#9aa6cf;font:12px var(--mono)}
.code pre{margin:0;padding:10px 0;font:12.5px/1.62 var(--mono);color:#dfe5f7;transition:transform 700ms cubic-bezier(.23,1,.32,1)}
.code .ln{display:block;padding:0 16px 0 0;transition:background 300ms}
.code .ln i{display:inline-block;width:46px;text-align:right;margin-right:16px;color:#56618a;font-style:normal}
.code .ln.hl{background:rgb(127 162 255/.17);box-shadow:inset 3px 0 0 #7fa2ff}
.kw{color:#c792ea}.st{color:#a5d6a7}.cm{color:#7a86ad;font-style:italic}.fn{color:#82aaff}
#title{transition:opacity 250ms}
"""
html = HEAD.format(title="vtf · source", css=CODE_CSS) + f"""
<div class="stage">
 <div class="tree" id="tree"></div>
 <div class="right"><p class="kicker" id="kick">Source code · github.com/BrawlerXull/innodata</p><h2 class="t" id="title"></h2><p class="sub" id="sub">4,031 lines of Python across 23 modules, 64 tests</p>
 <div class="code"><div class="bar" id="fname"></div><div style="position:absolute;inset:36px 0 0 0;overflow:hidden"><pre id="pre"></pre></div></div></div>
</div>
<script>const FILES={json.dumps(files)},TREE={json.dumps(tree)};
const esc=s=>s.replace(/[&<>]/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;"}}[c]));
function hi(s){{let q=null,k=-1;for(let j=0;j<s.length;j++){{const c=s[j];if(q){{if(c===q)q=null}}else if(c==='"'||c==="'")q=c;else if(c==="#"){{k=j;break}}}}
 let h=esc(k>=0?s.slice(0,k):s);const cm=k>=0?'<span class="cm">'+esc(s.slice(k))+'</span>':"";
 h=h.replace(/("[^"]*"|'[^']*')|\\b(def|class|return|if|elif|else|for|in|not|and|or|continue|try|except|as|import|from|raise|None|True|False|with)\\b|\\b(sample|render|questions|ambiguity|scene_ambiguity|verify|measure|answers_match|make_task)\\b(?=\\()/g,(m,st,kw,fn)=>st?'<span class="st">'+st+'</span>':kw?'<span class="kw">'+kw+'</span>':'<span class="fn">'+fn+'</span>');return h+cm}}
const tr=document.getElementById("tree");
TREE.forEach(([p,n,c,d])=>{{const e=document.createElement("div");e.dataset.p=p;if(c===null)e.className="dir";e.style.paddingLeft=(8+d*14)+"px";e.innerHTML=`<span>${{n}}</span><span class="n">${{c??""}}</span>`;tr.appendChild(e)}});
let cur=-1;
window.show=(i,a,b)=>{{const f=FILES[i],pre=document.getElementById("pre");
 if(i!==cur){{cur=i;document.getElementById("title").textContent=f.title;document.getElementById("fname").textContent=f.path;
  pre.innerHTML=f.code.map(([n,s])=>`<span class="ln" data-n="${{n}}"><i>${{n}}</i>${{hi(s)}}</span>`).join("");pre.style.transform="none";
  tr.querySelectorAll("div").forEach(e=>e.classList.toggle("on",e.dataset.p===f.path))}}
 pre.querySelectorAll(".ln").forEach(e=>{{const n=+e.dataset.n;e.classList.toggle("hl",a!=null&&n>=a&&n<=b)}});
 if(a!=null){{const el=pre.querySelector(`.ln[data-n="${{a}}"]`),box=pre.parentElement.clientHeight;const y=Math.max(0,Math.min(el.offsetTop-box*0.3,pre.scrollHeight-box+20));pre.style.transform=`translateY(${{-y}}px)`}}
}};
window.tree=p=>tr.querySelectorAll("div").forEach(e=>e.classList.toggle("on",e.dataset.p.startsWith(p)&&e.dataset.p!==p.replace(/\\/$/,"")));
window.show(0);
</script></body></html>"""
open(os.path.join(SITE, "code.html"), "w").write(html)

# ---------------------------------------------------------------- engineering.html
cards = [
    ("Two independent answer paths", "The answer comes from the scene parameters. A second code path re-reads it from the rendered pixels. A task ships only if they agree.", "vtf/generators/*.verify"),
    ("Ambiguity filters", "Swappable clock hands, near-equal shapes, shallow wire crossings: anything a careful person could read two ways is rejected and logged.", "rejected.jsonl"),
    ("Deterministic by seed", "Every task regenerates byte-identically from its seed. SHA-256 of every image and of tasks.jsonl in the manifest.", "vtf validate"),
    ("Plugin generators", "Seven generators behind one interface. Adding one is a single class; difficulty, sweeps and reports work unchanged.", "generators/base.py"),
    ("Isolated model evaluation", "One image per empty folder, only a file reader allowed, every tool call audited, so no model can see the answers.", "vtf eval"),
    ("Controlled experiments", "Sweeps change one knob with everything else fixed; adaptive bisection finds the exact breaking point.", "vtf sweep · vtf boundary"),
    ("Honest statistics", "Wilson 95% intervals on every accuracy, exact McNemar tests between models, negative results reported.", "vtf/stats.py"),
    ("Tested and reproducible", "64 tests, ruff, and a 70-task smoke run in CI on every push. Docker image included.", ".github/workflows"),
]
ENG_CSS = """
.wrap{padding:34px 40px;height:100vh;box-sizing:border-box;display:flex;flex-direction:column}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;flex:1;align-content:start;margin-top:6px}
.card{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:16px 16px 14px;display:flex;flex-direction:column;gap:8px;transition:opacity 420ms cubic-bezier(.23,1,.32,1),transform 420ms cubic-bezier(.23,1,.32,1),border-color 300ms,box-shadow 300ms}
.card b{font:600 17px/1.2 var(--serif);color:var(--navy)}
.card p{margin:0;font-size:14px;line-height:1.5;color:#3a4566;flex:1}
.card code{font:11.5px var(--mono);color:#5a6480;background:#eef2f8;padding:3px 6px;border-radius:3px;align-self:flex-start}
.card .n{font:600 12px var(--mono);color:#97a0b8}
.card.hot{border-color:var(--navy);box-shadow:0 0 0 4px rgb(44 69 144/.12)}
"""
html = HEAD.format(title="vtf · engineering", css=ENG_CSS) + """
<div class="wrap"><p class="kicker">How it is built</p><h2 class="t">Engineering decisions that make the numbers trustworthy</h2><p class="sub">Each one is in the repository and exercised by the test suite.</p>
<div class="grid">""" + "".join(
    f'<div class="card reveal" id="c{i}"><span class="n">0{i + 1}</span><b>{esc(t)}</b><p>{esc(p)}</p><code>{esc(c)}</code></div>'
    for i, (t, p, c) in enumerate(cards)) + """</div></div>
<script>window.reveal=i=>{document.querySelectorAll(".card").forEach(c=>c.classList.remove("hot"));const c=document.getElementById("c"+i);c.classList.add("on","hot")};
window.cool=()=>document.querySelectorAll(".card").forEach(c=>c.classList.remove("hot"));</script></body></html>"""
open(os.path.join(SITE, "engineering.html"), "w").write(html)

# ---------------------------------------------------------------- checklist.html
items = [
    ("Working solution", "vtf command line tool, 11 subcommands, plus a live results site", "visual-task-factory.vercel.app"),
    ("Source code", "Python package, 7 generators, 64 tests, CI", "github.com/BrawlerXull/innodata"),
    ("Setup instructions", "Quick start, Docker, evaluating Claude", "README.md"),
    ("Sample outputs", "317 tasks with images, model results, gallery, sweeps", "samples/"),
    ("Validation evidence", "Pixel re-verification, hashes, determinism, rejections, label audit", "samples/validation.json · report"),
    ("Technical write-up", "Generators, verification, ambiguity filters, results, limitations", "docs/TECHNICAL.md"),
]
CHK_CSS = """
.wrap{padding:40px 56px;height:100vh;box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:40px;align-items:center}
ol{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:10px}
li{display:grid;grid-template-columns:34px minmax(0,1fr) auto;gap:14px;align-items:center;background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:12px 16px}
li .ck{width:26px;height:26px;border-radius:50%;border:2px solid #c3cadb;display:grid;place-items:center;color:#fff;transition:background 300ms,border-color 300ms}
li.done .ck{background:#1d7a4d;border-color:#1d7a4d}
li .ck svg{opacity:0;transform:scale(.5);transition:opacity 300ms cubic-bezier(.23,1,.32,1),transform 300ms cubic-bezier(.23,1,.32,1)}
li.done .ck svg{opacity:1;transform:none}
li b{font:600 17px/1.2 var(--serif);display:block}
li span.d{font-size:13.5px;color:#5a6480}
li code{font:12px var(--mono);color:var(--navy);background:#eef2f8;padding:4px 8px;border-radius:3px;white-space:nowrap}
.crit{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:18px 20px}
.crit h3{font:600 17px var(--serif);margin:0 0 12px}
.crit div{display:grid;grid-template-columns:minmax(0,1fr) 48px;gap:8px;padding:7px 0;border-top:1px solid var(--rule);font-size:14.5px}
.crit div span:last-child{text-align:right;font:600 14px var(--mono);color:var(--navy)}
.links{margin-top:16px;font:600 15px/1.6 var(--mono);color:var(--navy)}
"""
OK = '<svg width="14" height="14" viewBox="0 0 16 16"><path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
crit = [("Working Implementation", "25%"), ("Accuracy &amp; Validation", "25%"), ("Meaningful Variation", "20%"),
        ("Originality &amp; Engineering", "15%"), ("Practical Impact &amp; Clarity", "15%")]
html = HEAD.format(title="vtf · deliverables", css=CHK_CSS) + """
<div class="wrap"><div><p class="kicker">Submission</p><h2 class="t">Everything the challenge asks for</h2><p class="sub">Each required deliverable and where to find it.</p><ol>""" + "".join(
    f'<li id="i{i}"><span class="ck">{OK}</span><div><b>{esc(t)}</b><span class="d">{esc(d)}</span></div><code>{esc(w)}</code></li>'
    for i, (t, d, w) in enumerate(items)) + """</ol></div>
<div><div class="crit"><h3>Judged on</h3>""" + "".join(f"<div><span>{a}</span><span>{b}</span></div>" for a, b in crit) + """</div>
<div class="links reveal" id="links">visual-task-factory.vercel.app<br>github.com/BrawlerXull/innodata</div></div></div>
<script>window.tick=i=>document.getElementById("i"+i).classList.add("done");window.links=()=>document.getElementById("links").classList.add("on");</script></body></html>"""
open(os.path.join(SITE, "checklist.html"), "w").write(html)
print("ok")
