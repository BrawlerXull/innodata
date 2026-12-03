"""Bar charts with known values.

Independent verification: bar lengths are *measured from the PNG* by scanning pixels of the
bar colour outward from the baseline, converted to data units with the axis calibration, and
the answer is recomputed from those measured values.
"""
from __future__ import annotations

import math
import random
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from vtf.generators.base import QA, Generator, Verdict, answers_match  # noqa: E402
from vtf.util import load_rgb  # noqa: E402

POOLS = {
    "Fruit sales (kg)": ["Apple", "Banana", "Cherry", "Mango", "Grape", "Kiwi", "Lemon", "Peach",
                         "Pear", "Plum", "Guava", "Papaya", "Lychee", "Fig", "Melon", "Lime", "Orange",
                         "Apricot", "Date", "Jackfruit", "Olive", "Quince", "Berry", "Coconut"],
    "Monthly visitors": ["Delhi", "Mumbai", "Pune", "Jaipur", "Kochi", "Indore", "Surat", "Agra",
                         "Nagpur", "Patna", "Ranchi", "Mysore", "Shimla", "Goa", "Leh", "Ooty", "Puri",
                         "Bhuj", "Hampi", "Munnar", "Gaya", "Kota", "Alwar", "Tezpur"],
    "Units sold": ["Alpha", "Bravo", "Delta", "Echo", "Falcon", "Gamma", "Helix", "Ion",
                   "Juno", "Kappa", "Lumen", "Nova", "Orion", "Pulse", "Quartz", "Radian", "Sigma",
                   "Titan", "Ultra", "Vector", "Willow", "Xenon", "Yonder", "Zephyr"],
    "Points scored": ["Tigers", "Eagles", "Sharks", "Wolves", "Lions", "Hawks", "Bears", "Foxes",
                      "Owls", "Bulls", "Cobras", "Rhinos", "Falcons", "Pumas", "Ravens", "Panthers",
                      "Stallions", "Vipers", "Jaguars", "Bison", "Herons", "Lynx", "Orcas", "Yaks"],
}
PALETTE = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2",
           "#17becf", "#bcbd22", "#393b79", "#637939", "#843c39", "#7b4173", "#3182bd"]
SINGLE = ["#4c72b0", "#dd8452", "#55a868", "#c44e52", "#8172b3"]
MIN_PX = 4  # two bars must differ by at least this many pixels to be "visibly" different


def _hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


class BarChart(Generator):
    name = "bar_chart"
    verification = "pixel-measured bar lengths -> recomputed answer"
    skills = ["chart_reading"]
    hard_qtypes = {"value_of", "diff", "count_above", "second_highest", "ratio", "above_average"}

    def sample(self, rng: random.Random, d: int) -> dict:
        n = rng.randint(*{1: (3, 4), 2: (4, 6), 3: (6, 8), 4: (8, 10), 5: (10, 13), 6: (14, 18), 7: (18, 24)}[d])
        gap = {1: 0.20, 2: 0.12, 3: 0.06, 4: 0.03, 5: 0.015, 6: 0.01, 7: 0.006}[d]
        title = rng.choice(sorted(POOLS))
        cats = rng.sample(POOLS[title], n)
        scale = rng.choice([50, 100, 500, 1000] if n <= 6 else [100, 500, 1000])
        lo = max(1, int(scale * 0.05))
        # levels 6-7: half the charts use a truncated value axis. Values sit in a high band (55-100% of the
        # scale) and the axis starts just below the smallest, so bar *lengths* badly exaggerate the ratios.
        truncated = d >= 6 and rng.random() < 0.5
        truncated = bool(self.overrides.get("truncated", truncated))
        if truncated or self.overrides.get("high_band"):
            lo = int(scale * 0.55)
        vals = None
        if d >= 6:  # constructive: guaranteed gaps (rejection sampling is hopeless for ~24 bars)
            g = max(1, math.ceil(gap * scale))
            span = scale - lo - (n - 1) * g
            if span < 0:
                raise ValueError("value range too small for requested separation")
            base = sorted(rng.randint(0, span) for _ in range(n))
            vals = [lo + b + i * g for i, b in enumerate(base)]
            rng.shuffle(vals)
        for _ in range(0 if vals else 500):
            cand = [rng.randint(lo, scale) for _ in range(n)]
            s = sorted(cand)
            if all(b - a >= max(1, gap * scale) for a, b in zip(s, s[1:])):
                vals = cand
                break
        if vals is None:
            raise ValueError("could not sample separated values")
        # levels 6-7: half the charts use a truncated value axis, which visually exaggerates differences
        axis_min = int(min(vals) - (min(vals) - scale * 0.5) * rng.uniform(0.3, 0.9)) if truncated else 0
        multicolor = (d == 1 or rng.random() < 0.3) and n <= len(PALETTE)
        colors = rng.sample(PALETTE, n) if multicolor else [rng.choice(SINGLE)] * n
        return {
            "title": title, "categories": cats, "values": vals, "colors": colors,
            "orientation": "vertical" if d <= 3 else rng.choice(["vertical", "horizontal"]),
            "value_labels": d <= 2, "grid": d >= 3, "difficulty": d, "axis_min": axis_min,
        }

    def render(self, p: dict, path: str) -> dict:
        n = len(p["values"])
        big = p["difficulty"] >= 6
        fig, ax = plt.subplots(figsize=(8, 6) if big else (6.4, 4.8), dpi=100)
        pos = list(range(n))
        vmax = max(p["values"]) * 1.15
        if p["orientation"] == "vertical":
            bars = ax.bar(pos, p["values"], color=p["colors"], width=0.6, linewidth=0)
            ax.set_xticks(pos, p["categories"], rotation=40 if n > 6 else 0,
                          ha="right" if n > 6 else "center", fontsize=8 if big else None)
            ax.set_ylim(p.get("axis_min", 0), vmax)
        else:
            bars = ax.barh(pos, p["values"], color=p["colors"], height=0.6, linewidth=0)
            ax.set_yticks(pos, p["categories"], fontsize=8 if big else None)
            ax.set_xlim(p.get("axis_min", 0), vmax)
        ax.set_axisbelow(True)
        if p["grid"]:
            ax.grid(axis="y" if p["orientation"] == "vertical" else "x", color="#dddddd")
        if p["value_labels"]:
            ax.bar_label(bars, fmt="%d", padding=2, fontsize=9)
        ax.set_title(p["title"])
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        fig.tight_layout()
        fig.canvas.draw()
        W, H = fig.canvas.get_width_height()

        def px(xd, yd):
            dx, dy = ax.transData.transform((xd, yd))
            return float(dx), float(H - dy)

        amin = p.get("axis_min", 0)
        if p["orientation"] == "vertical":
            centers = [px(i, amin)[0] for i in pos]
            base = px(0, amin)[1]
            unit = base - px(0, amin + 1.0)[1]
        else:
            centers = [px(amin, i)[1] for i in pos]
            base = px(amin, 0)[0]
            unit = px(amin + 1.0, 0)[0] - base
        fig.savefig(path, dpi=100, metadata={"Software": None})
        plt.close(fig)
        return {"size": [W, H], "centers": centers, "baseline": base, "px_per_unit": unit,
                "axis_max": vmax, "axis_min": amin}

    # ---------- answers (from params) ----------
    @staticmethod
    def _answer(qtype: str, cats: list[str], vals: list[float], args: dict):
        order = sorted(range(len(vals)), key=lambda i: vals[i], reverse=True)
        if qtype == "argmax":
            return cats[order[0]]
        if qtype == "argmin":
            return cats[order[-1]]
        if qtype == "second_highest":
            return cats[order[1]]
        if qtype == "value_of":
            return vals[cats.index(args["a"])]
        if qtype == "diff":
            return abs(vals[cats.index(args["a"])] - vals[cats.index(args["b"])])
        if qtype == "compare":
            return vals[cats.index(args["a"])] > vals[cats.index(args["b"])]
        if qtype == "count_above":
            return sum(v > args["t"] for v in vals)
        if qtype == "ratio":
            return round(vals[cats.index(args["a"])] / vals[cats.index(args["b"])], 2)
        if qtype == "above_average":
            mean = sum(vals) / len(vals)
            return sum(v > mean for v in vals)
        raise KeyError(qtype)

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        cats, vals, d = p["categories"], p["values"], p["difficulty"]
        num_tol = 0.5 if p["value_labels"] else round((0.04 if d <= 5 else 0.02) * meta["axis_max"], 2)
        a, b = rng.sample(cats, 2)
        s = sorted(vals)
        k = rng.randrange(len(s) - 1)
        t = (s[k] + s[k + 1]) // 2
        if t in vals:
            t = None
        out = []

        def add(qtype, templates, atype, skills, tol=0.0, args=None):
            args = args or {}
            ans = self._answer(qtype, cats, vals, args)
            out.append(QA(qtype, rng.choice(templates).format(**args), ans, atype,
                          ["chart_reading"] + skills, tol,
                          cats if atype == "enum" else None, {"args": args}))

        add("argmax", ["Which category has the highest value?",
                       "Which bar is the largest?",
                       "Name the category with the biggest value in the chart."], "enum", ["comparison"])
        add("argmin", ["Which category has the lowest value?",
                       "Which bar is the smallest?"], "enum", ["comparison"])
        if d >= 2:
            add("second_highest", ["Which category has the second-highest value?",
                                   "Which bar is the second largest?"], "enum", ["comparison", "ranking"])
        add("value_of", ["What is the value of {a}?", "What value does the chart show for {a}?"],
            "float", ["value_reading"], num_tol, {"a": a})
        add("compare", ["Is the value of {a} greater than the value of {b}?",
                        "Is {a} larger than {b}?"], "bool", ["comparison"], args={"a": a, "b": b})
        if d >= 3:
            add("diff", ["What is the difference between the values of {a} and {b}?"],
                "float", ["value_reading", "arithmetic"], num_tol * 2, {"a": a, "b": b})
        if d >= 5:
            hi, lo_ = sorted(rng.sample(cats, 2), key=lambda c: -vals[cats.index(c)])
            if vals[cats.index(hi)] >= 1.25 * vals[cats.index(lo_)]:
                r = vals[cats.index(hi)] / vals[cats.index(lo_)]
                add("ratio", ["How many times larger is the value of {a} than the value of {b}?",
                              "{a}'s value is how many times {b}'s value?"], "float",
                    ["value_reading", "arithmetic", "misleading_axis"], round(max(0.1, 0.08 * r), 2),
                    {"a": hi, "b": lo_})
            add("above_average", ["How many categories have a value above the average of all categories?"],
                "int", ["value_reading", "arithmetic", "multi_hop"])
        if t is not None and d >= 2:
            add("count_above", ["How many categories have a value greater than {t}?",
                                "How many bars exceed {t}?"], "int", ["counting", "value_reading"],
                args={"t": t})
        return out

    # ---------- ambiguity ----------
    def ambiguity(self, p: dict, meta: dict, qa: QA) -> Optional[str]:
        u = meta["px_per_unit"]
        vals, cats = p["values"], p["categories"]
        s = sorted(vals, reverse=True)
        if qa.qtype == "argmax" and (s[0] - s[1]) * u < MIN_PX:
            return "top two bars within %dpx" % MIN_PX
        if qa.qtype == "argmin" and (s[-2] - s[-1]) * u < MIN_PX:
            return "bottom two bars within %dpx" % MIN_PX
        if qa.qtype == "second_highest" and min(s[0] - s[1], s[1] - s[2] if len(s) > 2 else 1e9) * u < MIN_PX:
            return "second-highest not visibly separated"
        if qa.qtype == "compare":
            a, b = qa.meta["args"]["a"], qa.meta["args"]["b"]
            if abs(vals[cats.index(a)] - vals[cats.index(b)]) * u < MIN_PX:
                return "compared bars within %dpx" % MIN_PX
        if qa.qtype == "above_average":
            mean = sum(vals) / len(vals)
            if min(abs(v - mean) for v in vals) * u < MIN_PX:
                return "a bar ends within %dpx of the mean" % MIN_PX
        if qa.qtype == "count_above":
            t = qa.meta["args"]["t"]
            if min(abs(v - t) for v in vals) * u < MIN_PX:
                return "a bar ends within %dpx of the threshold" % MIN_PX
        return None

    # ---------- independent verification from pixels ----------
    def measure(self, image_path: str, p: dict, meta: dict) -> list[float]:
        img = load_rgb(image_path)
        H, W = img.shape[:2]
        base, u = meta["baseline"], meta["px_per_unit"]
        vertical = p["orientation"] == "vertical"
        out = []
        for c, col in zip(meta["centers"], p["colors"]):
            rgb = np.array(_hex_rgb(col))
            lengths = []
            for off in (-2, 0, 2):
                line = int(round(c)) + off
                start = int(round(base))
                length = 0
                for step in range(2, 4000):
                    pos = start - step if vertical else start + step
                    if not (0 <= pos < (H if vertical else W)):
                        break
                    pix = img[pos, line] if vertical else img[line, pos]
                    if np.abs(pix - rgb).max() > 40:
                        break
                    length = step
                lengths.append(length)
            out.append(meta.get("axis_min", 0) + float(np.median(lengths)) / u)
        return out

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        measured = self.measure(image_path, p, meta)
        err = max(abs(m - v) for m, v in zip(measured, p["values"]))
        px_err = err * meta["px_per_unit"]
        if px_err > 3:
            return Verdict(False, None, f"bar length mismatch {px_err:.1f}px")
        if qa.qtype == "ratio":
            derived = self._answer("ratio", p["categories"], measured, qa.meta["args"])
            return Verdict(abs(derived - qa.answer) <= qa.tolerance / 2, derived, f"max bar err {px_err:.1f}px")
        if qa.qtype in ("value_of", "diff"):
            derived = self._answer(qa.qtype, p["categories"], measured, qa.meta["args"])
            ok = abs(derived - qa.answer) <= max(3 / meta["px_per_unit"], 0.5) * (2 if qa.qtype == "diff" else 1)
            return Verdict(ok, round(derived, 2), f"max bar err {px_err:.1f}px")
        derived = self._answer(qa.qtype, p["categories"], measured, qa.meta["args"])
        return Verdict(answers_match(derived, qa.answer, qa.answer_type, 0), derived,
                       f"max bar err {px_err:.1f}px")
