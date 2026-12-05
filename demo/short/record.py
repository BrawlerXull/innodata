"""Drive the Visual Task Factory site scene by scene, timed to the narration, and capture frames via CDP screencast."""
import asyncio, base64, json, os, re, time

from playwright.async_api import async_playwright

S = os.path.dirname(os.path.abspath(__file__))
BASE = "http://127.0.0.1:8766/"
GAP = 0.5  # silence between scenes, seconds
TL = json.load(open(os.path.join(S, "timeline.json")))
FR = os.path.join(S, "frames")

OVERLAY = r"""
(() => {
  if (window.__demo) return; window.__demo = true;
  const css = `
  #demo-cursor{position:fixed;left:0;top:0;width:22px;height:22px;z-index:2147483647;pointer-events:none;transform:translate(-100px,-100px);transition:none}
  #demo-cursor svg{filter:drop-shadow(0 2px 3px rgb(0 0 0/.35))}
  #demo-cursor .ring{position:absolute;left:-14px;top:-14px;width:28px;height:28px;border-radius:50%;border:2px solid #2c4590;opacity:0;transform:scale(.4)}
  #demo-cursor.click .ring{animation:dring 420ms cubic-bezier(.23,1,.32,1)}
  @keyframes dring{0%{opacity:.9;transform:scale(.4)}100%{opacity:0;transform:scale(1.6)}}
  #demo-cap{position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:min(1080px,86vw);z-index:2147483646;pointer-events:none;
    background:rgb(18 26 51/.88);color:#fff;font:500 21px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;padding:10px 20px;border-radius:8px;
    text-align:center;box-shadow:0 10px 30px -12px rgb(0 0 0/.5);opacity:0;transition:opacity 180ms ease}
  #demo-cap.on{opacity:1}
  .demo-focus{outline:3px solid #2c4590 !important;outline-offset:6px !important;border-radius:4px;box-shadow:0 0 0 10px rgb(44 69 144/.12) !important;transition:outline-offset 300ms cubic-bezier(.23,1,.32,1)}
  #demo-lt{position:fixed;left:40px;bottom:118px;z-index:2147483645;background:#1b2f6b;color:#fff;padding:12px 18px;border-radius:6px;font:600 15px/1.35 -apple-system,sans-serif;
    box-shadow:0 12px 30px -12px rgb(27 47 107/.6);opacity:0;transform:translateY(-8px);transition:opacity 400ms cubic-bezier(.23,1,.32,1),transform 400ms cubic-bezier(.23,1,.32,1)}
  #demo-lt small{display:block;font-weight:400;opacity:.8;font-size:13px}
  #demo-lt.on{opacity:1;transform:none}
  #demo-badge{position:fixed;bottom:6px;left:12px;z-index:2147483645;display:flex;align-items:center;gap:10px;background:#1b2f6b;color:#fff;
    padding:7px 14px 7px 8px;border-radius:999px;font:600 13px/1 -apple-system,BlinkMacSystemFont,sans-serif;box-shadow:0 8px 22px -10px rgb(27 47 107/.7);pointer-events:none}
  #demo-badge .n{background:#fff;color:#1b2f6b;border-radius:999px;padding:4px 8px;font-size:12px}
  #demo-badge .w{opacity:.75;font-weight:500}
  #demo-chap{position:fixed;inset:0;z-index:2147483640;background:#1b2f6b;color:#fff;display:grid;place-items:center;text-align:center;
    transition:opacity 600ms cubic-bezier(.23,1,.32,1)}
  #demo-chap .k{font:600 15px/1 -apple-system,sans-serif;letter-spacing:.14em;text-transform:uppercase;opacity:.7}
  #demo-chap .t{font:600 62px/1.05 'Source Serif 4',Georgia,serif;letter-spacing:-.02em;margin:18px 0 20px;opacity:0;transform:translateY(12px);transition:opacity 600ms cubic-bezier(.23,1,.32,1) 120ms,transform 600ms cubic-bezier(.23,1,.32,1) 120ms}
  #demo-chap.in .t{opacity:1;transform:none}
  #demo-chap .w{display:inline-block;font:600 18px/1 -apple-system,sans-serif;border:1.5px solid rgb(255 255 255/.5);border-radius:999px;padding:9px 18px}
  #demo-chap .bar{display:flex;gap:8px;justify-content:center;margin-top:34px}
  #demo-chap .bar i{width:46px;height:5px;border-radius:3px;background:rgb(255 255 255/.22)}
  #demo-chap .bar i.on{background:#fff}
  html{scroll-behavior:auto !important}`;
  const st = document.createElement("style"); st.textContent = css;
  const add = () => {
    document.head.appendChild(st);
    const c = document.createElement("div"); c.id = "demo-cursor";
    c.innerHTML = '<span class="ring"></span><svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2l15 11-6.5 1.2L16 21l-3 1.4-3.4-6.8L4 19z" fill="#fff" stroke="#111" stroke-width="1.4" stroke-linejoin="round"/></svg>';
    document.body.appendChild(c);
    const cap = document.createElement("div"); cap.id = "demo-cap"; document.body.appendChild(cap);
    const pos = JSON.parse(sessionStorage.getItem("demo-pos") || "[640,400]");
    c.style.transform = `translate(${pos[0]}px,${pos[1]}px)`;
    window.__badge();
    document.addEventListener("mousemove", e => { c.style.transform = `translate(${e.clientX}px,${e.clientY}px)`;
      sessionStorage.setItem("demo-pos", JSON.stringify([e.clientX, e.clientY])); }, true);
    document.addEventListener("mousedown", () => { c.classList.remove("click"); void c.offsetWidth; c.classList.add("click"); }, true);
  };
  if (document.body) add(); else document.addEventListener("DOMContentLoaded", add);
  window.__caps = (chunks, offsetMs) => {
    (window.__capTimers || []).forEach(clearTimeout); window.__capTimers = [];
    const cap = () => document.getElementById("demo-cap");
    for (const [start, end, text] of chunks) {
      if (end <= offsetMs) continue;
      window.__capTimers.push(setTimeout(() => { const c = cap(); c.textContent = text; c.classList.add("on"); }, Math.max(0, start - offsetMs)));
      window.__capTimers.push(setTimeout(() => { const c = cap(); if (c.textContent === text) c.classList.remove("on"); }, end - offsetMs));
    }
  };
  window.__badge = () => {
    document.getElementById("demo-badge")?.remove();
    const ch = JSON.parse(sessionStorage.getItem("demo-ch") || "null"); if (!ch) return;
    const b = document.createElement("div"); b.id = "demo-badge";
    b.innerHTML = `<span class="n">${ch[0]} / 5</span><span>${ch[1]}</span><span class="w">${ch[2]}</span>`; document.body.appendChild(b);
  };
  window.__chapter = (n, title, weight, ms) => {
    sessionStorage.setItem("demo-ch", JSON.stringify([n, title, weight])); window.__badge();
    const t = document.createElement("div"); t.id = "demo-chap";
    t.innerHTML = `<div><div class="k">Judging criterion ${n} of 5</div><div class="t">${title}</div><span class="w">${weight} of the score</span>
      <div class="bar">${[1,2,3,4,5].map(i => `<i class="${i<=n?'on':''}"></i>`).join("")}</div></div>`;
    document.body.appendChild(t); requestAnimationFrame(() => requestAnimationFrame(() => t.classList.add("in")));
    setTimeout(() => { t.style.opacity = "0"; setTimeout(() => t.remove(), 700); }, ms);
  };
  window.__nobadge = () => { sessionStorage.removeItem("demo-ch"); document.getElementById("demo-badge")?.remove(); };
  window.__scroll = (y, ms) => new Promise(res => {
    const y0 = scrollY, t0 = performance.now(), ease = t => 1 - Math.pow(1 - t, 3) * (1 - t) ** 0; // cubic-ish
    const e2 = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const step = now => { const t = Math.min(1, (now - t0) / ms); scrollTo(0, y0 + (y - y0) * e2(t)); t < 1 ? requestAnimationFrame(step) : res(); };
    requestAnimationFrame(step);
  });
})();
"""


def chunks_for(text, dur):
    """Split narration into caption chunks (≤ ~90 chars) with times proportional to their length."""
    sents = re.split(r"(?<=[.?!:])\s+", text.strip())
    parts = []
    for s in sents:
        words, cur = s.split(), ""
        for w in words:
            if len(cur) + len(w) + 1 > 92 and cur:
                parts.append(cur); cur = w
            else:
                cur = (cur + " " + w).strip()
        if cur:
            parts.append(cur)
    total = sum(len(p) + 6 for p in parts)
    out, t = [], 0.0
    for p in parts:
        d = dur * (len(p) + 6) / total
        out.append([round(t * 1000), round((t + d) * 1000) - 60, p])
        t += d
    return out


class Demo:
    def __init__(self, page):
        self.page = page
        self.mx, self.my = 640, 400

    async def caps(self, scene, offset_s):
        await self.page.evaluate("([c, o]) => window.__caps(c, o)", [scene["chunks"], offset_s * 1000])

    async def goto(self, path):
        await self.page.goto(BASE + path, wait_until="networkidle")
        await self.page.wait_for_timeout(150)
        await self.caps(self.sc, self.T.elapsed())

    async def chapter(self):
        n, title, w = self.sc["chapter"]
        await self.page.evaluate("([n,t,w]) => window.__chapter(n, t, w, 3300)", [n, title, w])

    def at(self, phrase, extra=0.0):
        """Time (s, scene-relative) at which a phrase is spoken, estimated from its character offset."""
        txt = self.sc["text"]; i = txt.find(phrase)
        assert i >= 0, phrase
        return self.sc["duration"] * i / len(txt) + extra

    async def when(self, phrase, extra=0.0):
        await self.T(self.at(phrase, extra))

    async def move_to(self, sel, ms=700, nth=0, dx=0.5, dy=0.5):
        loc = self.page.locator(sel).nth(nth)
        box = await loc.bounding_box()
        if not box:
            return None
        x, y = box["x"] + box["width"] * dx, box["y"] + box["height"] * dy
        steps = max(8, int(ms / 16))
        sx, sy = self.mx, self.my
        for i in range(1, steps + 1):
            t = i / steps
            e = 1 - (1 - t) ** 3
            await self.page.mouse.move(sx + (x - sx) * e, sy + (y - sy) * e)
            await self.page.wait_for_timeout(ms / steps)
        self.mx, self.my = x, y
        return loc

    async def click(self, sel, ms=700, nth=0):
        await self.move_to(sel, ms, nth)
        await self.page.mouse.down(); await self.page.wait_for_timeout(90); await self.page.mouse.up()

    async def scroll_to(self, sel=None, y=None, ms=1200, offset=90):
        if sel is not None:
            y = await self.page.evaluate("([s,o]) => { const e=document.querySelector(s); return e ? e.getBoundingClientRect().top + scrollY - o : scrollY }", [sel, offset])
        await self.page.evaluate("([y,ms]) => window.__scroll(y, ms)", [y, ms])

    async def focus(self, sel, on=True, nth=0):
        await self.page.evaluate("([s,n,on]) => { const e=document.querySelectorAll(s)[n]; if(e) e.classList.toggle('demo-focus', on) }", [sel, nth, on])

    async def unfocus_all(self):
        await self.page.evaluate("() => document.querySelectorAll('.demo-focus').forEach(e => e.classList.remove('demo-focus'))")


async def scene_intro(d, sc, T):
    await d.page.evaluate("() => window.__nobadge()")
    await d.page.evaluate("""() => { const t=document.createElement('div'); t.id='demo-title';
      t.style.cssText='position:fixed;inset:0;z-index:2147483640;background:#1b2f6b;display:grid;place-items:center;text-align:center;color:#fff;transition:opacity 700ms cubic-bezier(.23,1,.32,1),transform 700ms cubic-bezier(.23,1,.32,1)';
      t.innerHTML='<div><div style="font:600 64px/1.05 \\'Source Serif 4\\',Georgia,serif;letter-spacing:-.02em">Visual Task Factory</div>'+
        '<div style="margin-top:14px;font:400 20px/1.4 -apple-system,sans-serif;opacity:.85">Synthetic visual reasoning tasks with answers checked twice</div>'+
        '<div style="margin-top:28px;font:500 14px/1 -apple-system,sans-serif;letter-spacing:.12em;text-transform:uppercase;opacity:.7">Innodata AI Hackathon 2026 · Challenge 02</div></div>';
      document.body.appendChild(t); }""")
    await T(4.0)
    await d.page.evaluate("() => { const t=document.getElementById('demo-title'); t.style.opacity='0'; t.style.transform='scale(1.03)'; setTimeout(()=>t.remove(), 800); }")
    await d.move_to(".cert-head h1", 1400)
    await d.when("proves every")
    await d.move_to(".specimen img", 1200)
    await d.when("Here it is")
    await d.move_to(".statement", 1000)


async def scene_impl(d, sc, T):
    await d.goto("setup.html")
    await d.chapter()
    await d.page.mouse.move(-50, -50)
    await d.when("Setup is two")
    await d.page.evaluate("() => { box(0); box(1); step(1) }")
    await d.when("and all sixty")
    await d.page.evaluate("() => { step(3); box(2) }")
    await d.when("One command")
    await d.goto("terminal.html")
    await d.page.mouse.move(-50, -50)
    rest = (sc["duration"] - d.at("One command")) * 1000
    await d.page.evaluate("ms => { window.play(ms) }", rest)


async def scene_valid(d, sc, T):
    await d.goto("index.html")
    await d.chapter()
    await d.when("The reference run")
    await d.focus(".fields .field", True, 0)
    await d.move_to(".fields .field dd", 600, 0)
    await d.when("and every answer")
    await d.unfocus_all()
    await d.focus(".fields .field", True, 1)
    await d.move_to(".fields .field dd", 600, 1)
    await d.when("Take this bar")
    await d.unfocus_all()
    await d.scroll_to(".specimen-q", ms=1000, offset=120)
    await d.move_to(".specimen-q", 700)
    await d.when("the scene parameters")
    await d.focus(".readings tr", True, 0)
    await d.move_to(".readings tr b", 600, 0)
    await d.when("the bars measured")
    await d.focus(".readings tr", False, 0)
    await d.focus(".readings tr", True, 1)
    await d.move_to(".readings tr b", 600, 1)
    await d.when("so the task")
    await d.move_to(".stamp", 700)
    await d.when("Three hundred")
    await d.unfocus_all()
    await d.scroll_to("#rejected", ms=1100, offset=70)
    await d.focus(".stage-table")
    await d.move_to(".stage-table tbody tr td.num", 700, 0)
    await d.when("and a label audit")
    await d.focus(".stage-table", False)
    await d.goto("audit/")
    await d.page.evaluate("() => localStorage.clear()")
    await d.scroll_to(".acard", ms=900, offset=90)
    await d.click(".acard .seg button[data-v=correct]", 700, 0)


async def scene_var(d, sc, T):
    await d.goto("explore.html")
    await d.chapter()
    await d.when("Seven generators")
    await d.move_to("#f-gen", 800)
    await d.when("Difficulty changes")
    await d.click("#f-gen label.chip:has(input[value=clock]) > span", 700)
    await d.click("#f-level label.chip:has(input[value='1']) > span", 700)
    await d.move_to("#cards .card img", 700, 0)
    await d.when("while level seven")
    await d.click("#f-level label.chip:has(input[value='1']) > span", 600)
    await d.click("#f-level label.chip:has(input[value='7']) > span", 600)
    await d.move_to("#cards .card img", 700, 1)
    await d.when("Every image")
    await d.goto("report/#variation")
    await d.scroll_to("#variation", ms=10, offset=70)
    await d.focus("#variation .fields .field", True, 1)
    await d.move_to("#variation .fields .field dd", 600, 1)
    await d.when("and the near-duplicate")
    await d.unfocus_all()
    await d.focus("#variation .fields .field", True, 5)
    await d.move_to("#variation .fields .field dd", 600, 5)


async def scene_eng(d, sc, T):
    await d.goto("engineering.html")
    await d.chapter()
    for i, ph in enumerate(["Two independent", "Ambiguity filters", "Deterministic seeds", "Generators are plugins",
                            "Models are evaluated", "Sweeps and", "Wilson", "and continuous"]):
        await d.when(ph)
        await d.page.evaluate("i => reveal(i)", i)
        await d.move_to(f"#c{i} b", 450)
    await T(sc["duration"] - 0.6)
    await d.page.evaluate("() => cool()")


async def scene_impact(d, sc, T):
    await d.goto("index.html")
    await d.chapter()
    await d.scroll_to("#results", ms=1100, offset=70)
    await d.when("Opus scored")
    await d.focus("#results table.tbl tbody tr", True, 0)
    await d.move_to("#results table.tbl tbody tr .ci", 700, 0)
    await d.when("Haiku and Sonnet")
    await d.focus("#results table.tbl tbody tr", False, 0)
    await d.focus("#results table.tbl tbody tr", True, 1)
    await d.focus("#results table.tbl tbody tr", True, 2)
    await d.move_to("#results table.tbl tbody tr .ci", 600, 2)
    await d.when("Line tracing")
    await d.unfocus_all()
    await d.scroll_to("table.fam", ms=900, offset=170)
    await d.focus("table.fam tbody tr", True, 2)
    await d.move_to("table.fam tbody tr td.num", 600, 2 * 3 + 1)
    await d.when("Controlled experiments")
    await d.unfocus_all()
    await d.scroll_to("#limits", ms=1100, offset=70)
    await d.focus("#limits .figure")
    n = await d.page.locator("svg.plot g.pt").count()
    for i in list(range(0, n, max(1, n // 6)))[:6]:
        await d.move_to("svg.plot g.pt .dot", 280, i)
    await d.when("Haiku drops")
    await d.focus("#limits .figure", False)
    await d.focus(".finding", True, 0)
    await d.move_to(".finding .big", 700, 0)
    await T(sc["duration"] - 0.5)
    await d.unfocus_all()


async def scene_close(d, sc, T):
    await d.page.evaluate("() => window.__nobadge()")
    await d.goto("checklist.html")
    await d.page.evaluate("() => window.__nobadge()")
    for i, ph in enumerate(["a working tool", "source code", "setup instructions", "sample outputs", "validation evidence", "technical write-up"]):
        await d.when(ph)
        await d.page.evaluate("i => tick(i)", i)
        await d.move_to(f"#i{i} code", 400)
    await d.when("Visual Task Factory")
    await d.page.evaluate("() => links()")
    await d.move_to("#links", 800)


SCENES = {k[6:]: v for k, v in dict(globals()).items() if k.startswith("scene_")}


async def main():
    os.makedirs(FR, exist_ok=True)
    for f in os.listdir(FR):
        os.remove(os.path.join(FR, f))
    for sc in TL:
        sc["chunks"] = chunks_for(sc["text"], sc["duration"])
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 1280, "height": 800}, device_scale_factor=1.5)
        await ctx.add_init_script(OVERLAY)
        page = await ctx.new_page()
        cdp = await ctx.new_cdp_session(page)
        frames = []

        def on_frame(ev):
            frames.append((ev["metadata"]["timestamp"], ev["data"]))
            asyncio.ensure_future(cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]}))

        cdp.on("Page.screencastFrame", on_frame)
        d = Demo(page)
        await page.goto(BASE + "index.html", wait_until="networkidle")
        await page.mouse.move(640, 400)
        await page.wait_for_timeout(800)
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 1920, "maxHeight": 1200, "everyNthFrame": 1})
        await page.wait_for_timeout(500)
        t_start_wall = time.time()  # screencast timestamps are wall-clock seconds
        mono0 = time.monotonic()
        start = 0.0
        marks = []
        for sc in TL:
            s0 = start

            class Timer:
                def elapsed(self_inner):
                    return time.monotonic() - mono0 - s0

                async def __call__(self_inner, at):
                    w = s0 + at - (time.monotonic() - mono0)
                    if w > 0:
                        await asyncio.sleep(w)

            T = Timer()
            marks.append(s0)
            d.sc, d.T = sc, T
            await d.caps(sc, T.elapsed())
            await SCENES[sc["id"]](d, sc, T)
            over = T.elapsed() - sc["duration"]
            print(f"{sc['id']:12s} start {s0:6.1f}s  actions overran by {over:+.1f}s" if over > 0 else f"{sc['id']:12s} start {s0:6.1f}s ok")
            await T(sc["duration"] + GAP)
            start = s0 + sc["duration"] + GAP
        await asyncio.sleep(1.5)
        await cdp.send("Page.stopScreencast")
        await b.close()
    # write frames + timing
    for i, (ts, data) in enumerate(frames):
        with open(os.path.join(FR, f"{i:06d}.jpg"), "wb") as f:
            f.write(base64.b64decode(data))
    json.dump({"t_start": t_start_wall, "frames": [ts for ts, _ in frames], "marks": marks, "gap": GAP,
               "scenes": [{"id": s["id"], "duration": s["duration"], "chunks": s["chunks"]} for s in TL]},
              open(os.path.join(S, "frames.json"), "w"))
    print(len(frames), "frames")


asyncio.run(main())
