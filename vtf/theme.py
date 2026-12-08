"""One visual system for every output: the site, the report, the audit page and the matplotlib charts.

Colours match `vtf/site_assets/site.css` (see DESIGN.md). Model colours are a validated categorical palette in a
fixed order and follow the model, never its rank.
"""
from __future__ import annotations

import shutil
from pathlib import Path

ASSETS = Path(__file__).parent / "site_assets"
PAPER, SHEET, INK, INK2, INK3 = "#f1f4f8", "#fbfcfe", "#1c1d22", "#4a4b55", "#6a6b75"
NAVY, RULE, RULE2, RED = "#1b2f6b", "#cfd3e0", "#e1e5ee", "#b3261e"
MODEL_COLORS = {"opus": "#2a4fb0", "sonnet": "#00897a", "haiku": "#c0661a"}
BASELINE_COLOR = "#8a8d99"


def model_color(name: str) -> str:
    n = (name or "").lower()
    return next((c for k, c in MODEL_COLORS.items() if k in n), BASELINE_COLOR)


def model_dash(name: str) -> str:
    """Prompt-style variants ('-reason') and baselines are dashed; the plain model is solid."""
    n = (name or "").lower()
    return "--" if ("reason" in n or not any(k in n for k in MODEL_COLORS)) else "-"


def install_assets(root: str | Path) -> Path:
    """Copy the stylesheet, script and fonts to <root>/assets, shared by the site, the report and the audit page."""
    dst = Path(root) / "assets"
    (dst / "fonts").mkdir(parents=True, exist_ok=True)
    for f in ("site.css", "explore.js", "grade.js", "play.js"):
        shutil.copy2(ASSETS / f, dst / f)
    for f in (ASSETS / "fonts").glob("*.woff2"):
        shutil.copy2(f, dst / "fonts" / f.name)
    from vtf.site import LOGO

    (dst / "icon.svg").write_text(LOGO.replace('width="26" height="26" ', 'xmlns="http://www.w3.org/2000/svg" ')
                                  .replace('aria-hidden="true"', "").replace("currentColor", NAVY))
    return dst


def apply_mpl() -> None:
    import matplotlib as mpl

    mpl.rcParams.update({
        "figure.facecolor": SHEET, "axes.facecolor": SHEET, "savefig.facecolor": SHEET,
        "axes.edgecolor": RULE, "axes.labelcolor": INK2, "axes.titlecolor": NAVY,
        "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelsize": 9, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": RULE2, "grid.linewidth": 0.8, "grid.alpha": 1.0,
        "xtick.color": INK3, "ytick.color": INK3, "xtick.labelsize": 8, "ytick.labelsize": 8,
        "legend.fontsize": 8, "legend.frameon": False, "text.color": INK,
        "lines.linewidth": 1.8, "lines.markersize": 4.5, "font.family": "DejaVu Sans",
    })


def nav_html(prefix: str, current: str) -> str:
    """The site's top bar. `prefix` is the path from the page to the site root ('' or '../')."""
    from vtf.site import LOGO, REPO

    items = [("index.html", "Certificate"), ("explore.html", "Explore tasks"), ("play.html", "Test your model"),
             ("report/", "Full report"), ("audit/", "Label audit")]
    links = "".join(f'<a href="{prefix}{h}"{" aria-current=page" if h == current else ""}>{t}</a>' for h, t in items)
    links += f'<a href="{REPO}">Source</a>'
    return (f'<a class="skip" href="#main">Skip to content</a><header class="bar"><div class="wrap">'
            f'<a class="mark" href="{prefix}index.html">{LOGO}Visual Task Factory</a><nav class="nav" aria-label="Site">{links}</nav>'
            f"</div></header>")


def head_html(prefix: str, title: str, desc: str = "") -> str:
    import html

    e = html.escape
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}</title><meta name="description" content="{e(desc)}"><meta name="theme-color" content="{PAPER}">'
            f'<link rel="preload" href="{prefix}assets/fonts/source-serif-4-latin.woff2" as="font" type="font/woff2" crossorigin>'
            f'<link rel="stylesheet" href="{prefix}assets/site.css"><link rel="icon" href="{prefix}assets/icon.svg" type="image/svg+xml">'
            f"</head><body>")
