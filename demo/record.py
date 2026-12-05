"""Drive the Visual Task Factory site scene by scene, timed to the narration, and capture frames via CDP screencast."""
import asyncio, base64, json, os, re, time

from playwright.async_api import async_playwright

S = os.path.dirname(os.path.abspath(__file__))
BASE = "http://127.0.0.1:8766/"
GAP = 0.7  # silence between scenes, seconds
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
    await d.page.evaluate("""() => { const t=document.createElement('div'); t.id='demo-title';
      t.style.cssText='position:fixed;inset:0;z-index:2147483640;background:#1b2f6b;display:grid;place-items:center;text-align:center;color:#fff;transition:opacity 700ms cubic-bezier(.23,1,.32,1),transform 700ms cubic-bezier(.23,1,.32,1)';
      t.innerHTML='<div><div style="font:600 64px/1.05 \\'Source Serif 4\\',Georgia,serif;letter-spacing:-.02em">Visual Task Factory</div>'+
        '<div style="margin-top:14px;font:400 20px/1.4 -apple-system,sans-serif;opacity:.85">Synthetic visual reasoning tasks with answers checked twice</div>'+
        '<div style="margin-top:28px;font:500 14px/1 -apple-system,sans-serif;letter-spacing:.12em;text-transform:uppercase;opacity:.7">Innodata AI Hackathon 2026 · Challenge 02</div></div>';
      document.body.appendChild(t); }""")
    await T(4.2)
    await d.page.evaluate("() => { const t=document.getElementById('demo-title'); t.style.opacity='0'; t.style.transform='scale(1.03)'; setTimeout(()=>t.remove(), 800); }")
    await d.move_to(".cert-head h1", 1600)
    await T(10)
    await d.move_to(".specimen img", 1400)
    await T(17)
    await d.move_to(".statement", 1200)


async def scene_certificate(d, sc, T):
    await d.focus(".serial")
    await d.move_to(".serial", 900)
    await T(4.5)
    await d.focus(".serial", False)
    marks = [5.5, 11, 16.5, 21.5]
    for i, at in enumerate(marks):
        await T(at)
        await d.unfocus_all()
        await d.focus(".fields .field", True, i)
        await d.move_to(".fields .field dd", 700, i)
    await T(27.5)
    await d.unfocus_all()


async def scene_specimen(d, sc, T):
    await d.scroll_to(".specimen", ms=1300, offset=70)
    await d.focus(".specimen")
    await d.move_to(".specimen img", 900, dx=0.55, dy=0.35)
    await T(3)
    await T(5.5)
    await d.scroll_to(".specimen-q", ms=1100, offset=120)
    await d.move_to(".specimen-q", 800)
    await T(7.5)
    await d.focus(".specimen", False)
    await d.focus(".readings tr", True, 0)
    await d.move_to(".readings tr b", 700, 0)
    await T(12.5)
    await d.focus(".readings tr", False, 0)
    await d.focus(".readings tr", True, 1)
    await d.move_to(".readings tr b", 700, 1)
    await T(20)
    await d.focus(".readings tr", False, 1)
    for i in (2, 3, 4):
        await d.focus(".readings tr", True, i)
    await d.move_to(".stamp", 900)
    await T(24.6)
    await d.unfocus_all()
    await d.scroll_to(y=0, ms=900)


async def scene_terminal(d, sc, T):
    await d.goto("terminal.html")
    await d.caps(sc, T.elapsed())
    await d.page.mouse.move(-50, -50)
    await d.page.evaluate("ms => { window.play(ms) }", sc["duration"] * 1000)


async def scene_procedure(d, sc, T):
    await d.goto("index.html")
    await d.caps(sc, T.elapsed())
    await d.scroll_to("#procedure", ms=1400, offset=70)
    for i, at in enumerate([3.5, 5.5, 7.5, 10.5, 12.5]):
        await T(at)
        await d.unfocus_all()
        await d.focus(".chain li", True, i)
        await d.move_to(".chain li .val", 600, i)
    await T(15)
    await d.unfocus_all()


async def scene_rejected(d, sc, T):
    await d.scroll_to("#rejected", ms=1400, offset=70)
    await d.focus(".stage-table")
    await d.move_to(".stage-table tbody tr td.num", 900, 0)
    await T(5.5)
    await d.focus(".stage-table", False)
    for i, at in enumerate([6, 9.5, 13]):
        await T(at)
        await d.unfocus_all()
        await d.focus(".reasons li", True, [0, 1, 3][i])
        await d.move_to(".reasons li .why", 600, [0, 1, 3][i])
    await T(20)
    await d.unfocus_all()


async def scene_results(d, sc, T):
    await d.scroll_to("#results", ms=1400, offset=70)
    await d.move_to("#results .lede", 900)
    await T(13)
    await d.focus("#results table.tbl tbody tr", True, 0)
    await d.move_to("#results table.tbl tbody tr .ci", 900, 0)
    await T(20.5)
    await d.focus("#results table.tbl tbody tr", False, 0)
    await d.focus("#results table.tbl tbody tr", True, 1)
    await d.focus("#results table.tbl tbody tr", True, 2)
    await d.move_to("#results table.tbl tbody tr .ci", 800, 2)
    await T(25)
    await d.unfocus_all()
    await d.move_to("#results table.tbl thead th", 700, 4)


async def scene_families(d, sc, T):
    await d.scroll_to("table.fam", ms=1200, offset=170)
    await d.focus("table.fam")
    await d.move_to("table.fam tbody tr td", 900, 0)
    await T(9)
    for at, row in [(9, 1), (10.5, 2), (12, 3), (13.5, 4), (15, 5)]:
        await T(at)
        await d.move_to("table.fam tbody tr td", 450, row * 4)
    await T(17)
    await d.focus("table.fam", False)
    await d.focus("table.fam tbody tr", True, 2)
    await d.move_to("table.fam tbody tr td.num", 700, 2 * 3 + 1)
    await T(21.5)
    await d.unfocus_all()


async def scene_limits(d, sc, T):
    await d.scroll_to("#limits", ms=1400, offset=70)
    await T(3)
    await d.focus("#limits .figure")
    n = await d.page.locator("svg.plot g.pt").count()
    idx = list(range(0, n, max(1, n // 10)))[:10]
    for k, i in enumerate(idx):
        await d.move_to("svg.plot g.pt .dot", 330, i)
    await T(12)
    await d.focus("#limits .figure", False)
    await d.focus(".finding", True, 0)
    await d.move_to(".finding .big", 800, 0)
    await T(21.5)
    await d.focus(".finding", False, 0)
    await d.focus(".finding", True, 1)
    await d.move_to(".finding .big", 800, 1)
    await T(28)
    await d.unfocus_all()


async def scene_explorer(d, sc, T):
    await d.goto("explore.html")
    await d.caps(sc, T.elapsed())
    await d.move_to(".ex-status b", 900)
    await T(5.5)
    await d.click("label.chip:has(input[value=missed]) > span", 800)
    await T(8.5)
    await d.click("#f-gen label.chip:has(input[value=wires]) > span", 900)
    await T(11)
    await d.click("#cards .card", 900, 0)
    await d.page.wait_for_timeout(500)
    await d.move_to("#detail .readings tr", 800, 0)
    await T(14.5)
    await d.move_to("#detail .readings tr", 600, 1)
    await T(16)
    await d.move_to("#detail .readings tr", 600, 3)
    await T(18.6)
    await d.click("#detail .x", 600)


async def scene_report(d, sc, T):
    await d.goto("report/")
    await d.caps(sc, T.elapsed())
    await d.move_to(".fields-grid .field", 800, 0)
    await T(2.5)
    await d.click(".toc a", 700, 0)
    await d.scroll_to("#models", ms=900, offset=70)
    await d.move_to("#models table tbody tr td.num b", 700, 3)
    await T(7)
    await d.scroll_to("#models h3:last-of-type", ms=1000, offset=80)
    await T(9.5)
    await d.click(".toc a", 600, 1)
    await d.scroll_to("#difficulty", ms=1000, offset=70)
    await d.move_to("#difficulty img", 900)
    await T(13)
    await d.click(".toc a", 600, 2)
    await d.scroll_to("#experiments", ms=1000, offset=70)
    await d.scroll_to("#experiments .rfig:nth-of-type(4)", ms=1800, offset=90)
    await T(16.5)
    await d.click(".toc a", 600, 3)
    await d.scroll_to("#validation", ms=1000, offset=70)
    await d.move_to("#validation table tbody tr td", 700, 1)
    await T(20)
    await d.click(".toc a", 600, 4)
    await d.scroll_to("#variation", ms=1000, offset=70)
    await d.focus("#variation .fields .field", True, 2)
    await d.move_to("#variation .fields .field dd", 700, 2)


async def scene_audit(d, sc, T):
    await d.goto("audit/")
    await d.caps(sc, T.elapsed())
    await d.page.evaluate("() => localStorage.clear()")
    await d.move_to(".ex-head h1", 800)
    await T(5)
    await d.scroll_to(".acard", ms=1000, offset=90)
    await d.focus(".suspect", True, 0)
    await d.move_to(".suspect", 800)
    await T(9.5)
    await d.focus(".suspect", False, 0)
    await d.move_to(".acard .aimg img", 900)
    await T(12.5)
    await d.click(".acard .seg button[data-v=correct]", 800, 0)
    await T(14.5)
    await d.scroll_to(".acard:nth-of-type(2)", ms=900, offset=90)
    await d.click(".acard .seg button[data-v=correct]", 800, 1)
    await T(17)
    await d.move_to("#prog", 800)


async def scene_close(d, sc, T):
    await d.goto("index.html")
    await d.caps(sc, T.elapsed())
    await d.scroll_to(".close", ms=1600, offset=120)
    await d.focus("pre.cmd")
    await d.move_to("pre.cmd", 900)
    await T(7.5)
    await d.unfocus_all()
    await d.scroll_to(y=0, ms=1800)
    await d.page.evaluate("""() => { const l=document.createElement('div'); l.id='demo-lt'; l.style.bottom='auto'; l.style.top='76px'; l.style.left='50%'; l.style.transform='translateX(-50%)';
      l.innerHTML='visual-task-factory.vercel.app<small>github.com/BrawlerXull/innodata</small>'; document.body.appendChild(l);
      requestAnimationFrame(()=>{ l.classList.add('on'); l.style.transform='translateX(-50%)'; }); }""")
    await d.move_to(".stamp", 1200)


SCENES = {"intro": scene_intro, "certificate": scene_certificate, "specimen": scene_specimen, "terminal": scene_terminal,
          "procedure": scene_procedure, "rejected": scene_rejected, "results": scene_results, "families": scene_families,
          "limits": scene_limits, "explorer": scene_explorer, "report": scene_report, "audit": scene_audit, "close": scene_close}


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
        await d.goto("index.html")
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
            if sc["id"] not in ("terminal", "procedure", "explorer", "report", "audit", "close"):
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
