"""Terminal dashboard for a dataset folder: browse every task, see its image, every model's reply, and why it failed.

    vtf tui --data samples                # interactive (needs a terminal); ? for keys
    vtf tui --data samples --once         # one snapshot to stdout (works in CI, pipes and on Windows)
    vtf tui --data samples --once --svg docs/tui.svg

Read-only: it reads tasks.jsonl, images/, results/, validation.json and failure_modes.json and never writes to the
dataset. The image is drawn with half-block characters (two pixels per character cell), so it works over SSH.
Needs `rich` (pip install -e ".[tui]").
"""
from __future__ import annotations

import contextlib
import importlib
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    from rich import box
    from rich.color import Color
    from rich.console import Console, ConsoleOptions, Group, RenderResult
    from rich.layout import Layout
    from rich.panel import Panel
    from rich.segment import Segment
    from rich.style import Style
    from rich.table import Table
    from rich.text import Text
except ImportError:  # pragma: no cover - exercised only without the extra
    raise SystemExit('vtf tui needs rich: pip install -e ".[tui]"  (or: pip install rich)') from None

from vtf.diagnose import MODES, classify
from vtf.report import is_control
from vtf.stats import primary_model, wilson
from vtf.theme import BASELINE_COLOR, MODEL_COLORS
from vtf.util import read_jsonl, read_results

TABS = ("image", "answers", "evidence", "run")
TAB_LABELS = {"image": "1 Image", "answers": "2 Answers", "evidence": "3 Evidence", "run": "4 Run"}
VIEWS = ("all tasks", "some model wrong", "every model wrong")
OK, BAD, NONE = "✓", "✗", "·"


def _label(key: str, rows: list[dict]) -> str:
    """'claude-code-haiku-blind' -> 'Haiku 5.5 blind', using the model the run reported."""
    import re

    name = primary_model(rows) or ""
    m = re.search(r"(opus|sonnet|haiku)-(\d+)-(\d+)", name)
    base = f"{m.group(1).title()} {m.group(2)}.{m.group(3)}" if m else key.removesuffix("-blind")
    return base + (" blind" if key.endswith("-blind") else "")


def _color(label: str) -> str:
    n = label.lower()
    return next((c for k, c in MODEL_COLORS.items() if k in n), BASELINE_COLOR)


@dataclass
class Run:
    data: Path
    tasks: list[dict]
    results: dict[str, dict[str, dict]]  # model key -> task id -> graded row
    models: list[str]  # real models by accuracy, then controls
    labels: dict[str, str]
    validation: dict | None = None
    failure_modes: dict | None = None
    manifest: dict | None = None

    @classmethod
    def load(cls, data_dir: str) -> Run:
        data = Path(data_dir)
        tasks = read_jsonl(data / "tasks.jsonl")
        if not tasks:
            raise SystemExit(f"no tasks.jsonl in {data}")
        rows = {p.stem: read_results(p) for p in sorted((data / "results").glob("*.jsonl"))}
        rows = {k: v for k, v in rows.items() if v}
        acc = {k: sum(r["correct"] for r in v) / len(v) for k, v in rows.items()}
        order = sorted(rows, key=lambda k: (is_control(k), -acc[k], k))

        def js(name):
            p = data / name
            return json.loads(p.read_text()) if p.exists() else None

        return cls(data, tasks, {k: {r["id"]: r for r in v} for k, v in rows.items()}, order,
                   {k: _label(k, v) for k, v in rows.items()}, js("validation.json"), js("failure_modes.json"),
                   js("manifest.json"))

    @property
    def real(self) -> list[str]:
        return [k for k in self.models if not is_control(k)]


@dataclass
class State:
    run: Run
    sel: int = 0
    tab: str = "image"
    view: int = 0
    gen: str | None = None
    level: int | None = None
    help: bool = False
    scroll: int = 0
    _cache: dict = field(default_factory=dict)

    def visible(self) -> list[dict]:
        key = (self.view, self.gen, self.level)
        if key not in self._cache:
            out = []
            for t in self.run.tasks:
                if (self.gen and t["generator"] != self.gen) or (self.level and t["difficulty"] != self.level):
                    continue
                marks = [self.run.results[m][t["id"]]["correct"] for m in self.run.real if t["id"] in self.run.results[m]]
                if self.view == 1 and (not marks or all(marks)):
                    continue
                if self.view == 2 and (not marks or any(marks)):
                    continue
                out.append(t)
            self._cache[key] = out
        return self._cache[key]

    def current(self) -> dict | None:
        v = self.visible()
        return v[min(self.sel, len(v) - 1)] if v else None

    def refilter(self, change) -> None:
        cur = self.current()
        change()
        v = self.visible()
        ids = [t["id"] for t in v]
        self.sel = ids.index(cur["id"]) if cur and cur["id"] in ids else 0
        self.scroll = 0

    def cycle(self, attr: str, options: list) -> None:
        opts = [None] + options
        self.refilter(lambda: setattr(self, attr, opts[(opts.index(getattr(self, attr)) + 1) % len(opts)]))

    def select(self, task_id: str) -> None:
        ids = [t["id"] for t in self.visible()]
        if task_id not in ids:  # not in this filter: show every task rather than refuse
            self.view, self.gen, self.level = 0, None, None
            ids = [t["id"] for t in self.visible()]
        if task_id not in ids:
            raise SystemExit(f"unknown task {task_id!r}")
        self.sel = ids.index(task_id)


# ---------------------------------------------------------------- image
@lru_cache(maxsize=64)
def _pixels(path: str, w: int, h: int) -> tuple:
    from PIL import Image

    with Image.open(path) as im:
        im = im.convert("RGB").resize((w, h * 2), Image.LANCZOS)
        px = im.load()
        return tuple(tuple((px[x, 2 * y], px[x, 2 * y + 1]) for x in range(w)) for y in range(h))


class HalfBlockImage:
    """An image drawn with '▀': foreground = upper pixel, background = lower pixel. Fits the space it is given."""

    def __init__(self, path: Path, max_height: int | None = None):
        from PIL import Image

        self.path = str(path)
        with Image.open(path) as im:
            self.size = im.size
        self.max_height = max_height

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        iw, ih = self.size
        w = max(8, min(options.max_width, 96))
        h = max(4, round(w * ih / iw / 2))
        limit = self.max_height or options.height
        if limit and h > limit:
            h = max(4, limit)
            w = max(8, round(h * 2 * iw / ih))
        styles: dict = {}
        for row in _pixels(self.path, w, h):
            for top, bot in row:
                st = styles.get((top, bot))
                if st is None:
                    st = styles[(top, bot)] = Style(color=Color.from_rgb(*top), bgcolor=Color.from_rgb(*bot))
                yield Segment("▀", st)
            yield Segment.line()


# ---------------------------------------------------------------- panels
def _fmt(v: Any) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return "—" if v is None else str(v)


def _header(st: State) -> Panel:
    r = st.run
    v = r.validation or {}
    bits = [Text("Visual Task Factory", style="bold"), Text(f"  {r.data}", style="dim"),
            Text(f"   {len(r.tasks)} tasks", style="bold")]
    if v:
        n_det = v.get("determinism_checked", 0)
        det_ok = n_det - len(v.get("determinism_failures", [])) - len(v.get("determinism_pixel_drift", {}))
        bits.append(Text(f"   re-verified from pixels {v.get('reverification_pass_rate', 0):.0%}"
                         f"   regenerated identically {det_ok}/{n_det}", style="green"))
    filt = [f"view: {VIEWS[st.view]}"] + ([f"generator: {st.gen}"] if st.gen else []) + \
           ([f"level: {st.level}"] if st.level else [])
    return Panel(Group(Text.assemble(*bits), Text("   ".join(filt), style="cyan")), box=box.SQUARE, padding=(0, 1))


def _task_list(st: State, height: int) -> Panel:
    r, v = st.run, st.visible()
    t = Table(box=None, pad_edge=False, expand=True, show_edge=False, padding=(0, 1))
    t.add_column("task", no_wrap=True, min_width=15)
    t.add_column("L", justify="right", width=1)
    for m in r.real[:4]:
        t.add_column(Text(r.labels[m].split()[0][:6], style=_color(r.labels[m])), justify="center", width=6)
    rows = max(3, height)
    if st.sel < st.scroll:
        st.scroll = st.sel
    elif st.sel >= st.scroll + rows:
        st.scroll = st.sel - rows + 1
    for i, task in enumerate(v[st.scroll:st.scroll + rows], st.scroll):
        marks = []
        for m in r.real[:4]:
            row = r.results[m].get(task["id"])
            marks.append(Text(NONE, style="dim") if row is None else
                         Text(OK, style="green") if row["correct"] else Text(BAD, style="bold red"))
        t.add_row(Text(task["id"]), str(task["difficulty"]), *marks,
                  style="bold on grey30" if i == st.sel else None)
    title = f"tasks {st.sel + 1 if v else 0}/{len(v)}"
    return Panel(t, title=title, title_align="left", box=box.SQUARE)


def _question(t: dict) -> Text:
    gold = _fmt(t["answer"]) + (f" ± {_fmt(t['tolerance'])}" if t.get("tolerance") else "")
    return Text.assemble((t["question"], "bold"), "\n",
                         ("answer ", "dim"), (gold, "bold green"),
                         ("   type ", "dim"), t["answer_type"],
                         ("   level ", "dim"), str(t["difficulty"]),
                         ("   skills ", "dim"), ", ".join(t["skills"]))


def _answers(st: State, t: dict) -> Table:
    r = st.run
    tb = Table(box=box.SIMPLE_HEAD, expand=True, pad_edge=False)
    tb.add_column("model", no_wrap=True)
    tb.add_column("answer", no_wrap=True)
    tb.add_column("", width=1)
    tb.add_column("failure mode (by code)", no_wrap=True)
    tb.add_column("reply", ratio=1, overflow="ellipsis", no_wrap=True)
    for m in r.models:
        row = r.results[m].get(t["id"])
        if row is None:
            continue
        mode = "" if row["correct"] else classify(t, row)
        raw = " ".join(str(row.get("raw") or "").split())
        tb.add_row(Text(r.labels[m], style=_color(r.labels[m])), _fmt(row.get("pred")),
                   Text(OK, style="green") if row["correct"] else Text(BAD, style="bold red"),
                   Text(mode, style="yellow") if mode else "", Text(raw, style="dim"))
    if not tb.row_count:
        return Text("No model has answered this task.", style="dim")
    seen = sorted({classify(t, r[t["id"]]) for m in r.models if (r := st.run.results[m]).get(t["id"])
                   and not r[t["id"]]["correct"]})
    notes = [Text.assemble((k, "yellow"), (f": {MODES.get(k, '')}", "dim")) for k in seen]
    return Group(tb, *notes)


def _evidence(t: dict) -> Group:
    ver = t.get("verification") or {}
    kv = Table.grid(padding=(0, 2))
    kv.add_column(style="dim", no_wrap=True)
    kv.add_column()
    kv.add_row("verified", Text("passed" if ver.get("passed") else "FAILED", style="green" if ver.get("passed") else "red"))
    kv.add_row("method", str(ver.get("method", "—")))
    kv.add_row("derived from pixels", _fmt(ver.get("derived")))
    kv.add_row("detail", str(ver.get("detail", "—")))
    kv.add_row("seed / attempt", f"{t.get('seed')} / {t.get('attempt')}")
    kv.add_row("image sha256", t.get("image_sha256", "")[:32] + "…")
    params = json.dumps(t.get("params", {}), separators=(", ", ": "))
    return Group(kv, Text(""), Text("scene parameters (the ground truth the image was drawn from)", style="dim"),
                 Text(params[:1200] + ("…" if len(params) > 1200 else "")))


def _run_tab(st: State) -> Group:
    r = st.run
    lb = Table(box=box.SIMPLE_HEAD, expand=True, pad_edge=False, title="leaderboard (controls in grey)",
               title_justify="left", title_style="bold")
    for c, j in (("model", "left"), ("accuracy", "right"), ("95% CI", "right"), ("answered", "right")):
        lb.add_column(c, justify=j, no_wrap=True)
    for m in r.models:
        rows = list(r.results[m].values())
        k, n = sum(x["correct"] for x in rows), len(rows)
        lo, hi = wilson(k, n)
        style = "dim" if is_control(m) else _color(r.labels[m])
        lb.add_row(Text(r.labels[m], style=style), f"{k / n:.0%}", f"{lo:.0%}–{hi:.0%}", str(n))
    parts: list = [lb]
    sizes = {len(r.results[m]) for m in r.models}
    if len(sizes) > 1:
        parts.append(Text("Answered counts differ: the reference models ran on the full run; a sample folder keeps the "
                          "controls only for its own tasks. `vtf eval --replay` on a regenerated full run scores all of "
                          "them on every task.", style="dim"))
    fm = (r.failure_modes or {}).get("models", {})
    if fm:
        modes = Table(box=box.SIMPLE_HEAD, expand=True, pad_edge=False, title="most common failure modes (full run)",
                      title_justify="left", title_style="bold")
        modes.add_column("model", no_wrap=True)
        modes.add_column("wrong", justify="right")
        modes.add_column("top modes", ratio=1)
        for m in r.real:
            d = fm.get(m)
            if not d:
                continue
            top = ", ".join(f"{k} {v}" for k, v in Counter(d["modes"]).most_common(3))
            modes.add_row(Text(r.labels[m], style=_color(r.labels[m])), str(d["wrong"]), top)
        parts.append(modes)
        for m in r.real:
            ct = (fm.get(m) or {}).get("crossing_test")
            if ct and ct.get("wrong_traces"):
                parts.append(Text(f"{r.labels[m]}: {ct['jumped_at_crossing']} of {ct['wrong_traces']} wrong wire traces "
                                  f"ended on a crossing wire, {ct['expected_by_chance']} expected by chance "
                                  f"(p = {ct['p_value']:.3f})", style="yellow"))
    gens = Counter(t["generator"] for t in r.tasks)
    parts.append(Text("generators: " + ", ".join(f"{g} {n}" for g, n in sorted(gens.items())), style="dim"))
    return Group(*parts)


HELP = """[bold]keys[/]
  ↑ ↓  j k        select task          PgUp PgDn  page
  1–4  ← →  Tab   switch view          Home End   first / last
  w               all tasks → some model wrong → every model wrong
  g               cycle generator      d          cycle difficulty level
  ?               this help            q          quit

✓ right  ✗ wrong  · not run.  Failure modes are assigned by code from the scene (vtf diagnose), not by a model.
Controls: oracle (must score 100%), random guesser, and each model with the image withheld (blind)."""


def _inspector(st: State, height: int) -> Panel:
    t = st.current()
    tabs = Text("  ").join(Text(f" {TAB_LABELS[k]} ", style="reverse bold" if k == st.tab else "dim") for k in TABS)
    if st.help:
        body: Any = Text.from_markup(HELP)
    elif t is None:
        body = Text("No task matches this filter. Press w, g or d to change it.", style="dim")
    elif st.tab == "image":
        body = Group(HalfBlockImage(st.run.data / t["image"], max_height=max(4, height - 8)),
                     Text(f"preview at two pixels per character; full resolution: {st.run.data / t['image']}", style="dim"))
    elif st.tab == "answers":
        body = _answers(st, t)
    elif st.tab == "evidence":
        body = _evidence(t)
    else:
        body = _run_tab(st)
    head = _question(t) if (t is not None and st.tab != "run" and not st.help) else Text("")
    title = t["id"] + f"  ({t['generator']}, {t['qtype']})" if t is not None else ""
    return Panel(Group(tabs, Text(""), head, Text(""), body), title=title, title_align="left", box=box.SQUARE)


def render(st: State, width: int, height: int) -> Layout:
    root = Layout()
    root.split_column(Layout(_header(st), size=4), Layout(name="body"),
                      Layout(Text(" ↑↓ select  1-4 view  w wrong only  g generator  d level  ? help  q quit",
                                  style="dim"), size=1))
    body_h = height - 5
    list_w = 24 + 8 * min(4, len(st.run.real))
    root["body"].split_row(Layout(_task_list(st, body_h - 3), size=min(list_w, width // 2)),
                           Layout(_inspector(st, body_h - 2)))
    return root


# ---------------------------------------------------------------- input
@contextlib.contextmanager
def _raw_keys():
    """Put the terminal in character mode for the whole session (before the first frame is drawn, so no key typed
    early is lost to line buffering) and yield a function that reads one key: 'up', 'down', 'pgup', ... or the
    character typed. The terminal is restored on exit, whatever happens."""
    if os.name == "nt":
        msvcrt = importlib.import_module("msvcrt")
        special = {"H": "up", "P": "down", "K": "left", "M": "right", "I": "pgup", "Q": "pgdn", "G": "home", "O": "end"}

        def read_nt() -> str:
            ch = msvcrt.getwch()
            return special.get(msvcrt.getwch(), "") if ch in ("\x00", "\xe0") else ch

        yield read_nt
        return
    termios, tty, select = (importlib.import_module(m) for m in ("termios", "tty", "select"))
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    seq = {"[A": "up", "[B": "down", "[C": "right", "[D": "left", "[5~": "pgup", "[6~": "pgdn",
           "[H": "home", "[F": "end", "[1~": "home", "[4~": "end", "OH": "home", "OF": "end"}

    def read() -> str:
        ch = os.read(fd, 1).decode(errors="ignore")
        if ch != "\x1b":
            return ch
        rest = ""
        while select.select([fd], [], [], 0.05)[0] and len(rest) < 4:
            rest += os.read(fd, 1).decode(errors="ignore")
            if rest in seq:
                break
        return seq.get(rest, "esc")

    tty.setcbreak(fd)
    try:
        yield read
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def handle(st: State, key: str, page: int) -> bool:
    """Apply one key press. Returns False to quit."""
    n = len(st.visible())
    if key in ("q", "esc", "\x03"):
        if st.help and key == "esc":
            st.help = False
            return True
        return False
    if key == "?":
        st.help = not st.help
    elif key in ("down", "j"):
        st.sel = min(n - 1, st.sel + 1)
    elif key in ("up", "k"):
        st.sel = max(0, st.sel - 1)
    elif key in ("pgdn", " "):
        st.sel = min(n - 1, st.sel + page)
    elif key in ("pgup", "b"):
        st.sel = max(0, st.sel - page)
    elif key == "home":
        st.sel = 0
    elif key == "end":
        st.sel = max(0, n - 1)
    elif key in ("1", "2", "3", "4"):
        st.tab, st.help = TABS[int(key) - 1], False
    elif key in ("right", "\t", "left"):
        i = TABS.index(st.tab) + (-1 if key == "left" else 1)
        st.tab, st.help = TABS[i % len(TABS)], False
    elif key == "w":
        st.refilter(lambda: setattr(st, "view", (st.view + 1) % len(VIEWS)))
    elif key == "g":
        st.cycle("gen", sorted({t["generator"] for t in st.run.tasks}))
    elif key == "d":
        st.cycle("level", sorted({t["difficulty"] for t in st.run.tasks}))
    return True


# ---------------------------------------------------------------- entry point
def tui(data_dir: str, once: bool = False, task: str | None = None, tab: str = "image", view: int = 0,
        width: int | None = None, height: int | None = None, svg: str | None = None) -> None:
    st = State(Run.load(data_dir), tab=tab, view=view)
    if task:
        st.select(task)
    interactive = not once and not svg and sys.stdin.isatty() and sys.stdout.isatty()
    if not interactive:
        if hasattr(sys.stdout, "reconfigure"):  # piped output on Windows defaults to cp1252, which lacks '▀'
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        w, h = width or 150, height or 44
        import io

        con = Console(width=w, height=h, record=bool(svg), force_terminal=bool(svg) or None,
                      color_system="truecolor" if svg else "auto", file=io.StringIO() if svg else None)
        con.print(render(st, w, h), height=h)
        if svg:
            Path(svg).parent.mkdir(parents=True, exist_ok=True)
            con.save_svg(svg, title=f"vtf tui --data {data_dir}")
        if not once and not svg:
            print("(not a terminal: printed one snapshot; use --once to silence this note)", file=sys.stderr)
        return

    from rich.live import Live

    con = Console()
    with _raw_keys() as read_key, Live(console=con, screen=True, auto_refresh=False) as live:
        while True:
            live.update(render(st, con.size.width, con.size.height), refresh=True)
            if not handle(st, read_key(), max(1, con.size.height - 12)):
                break
