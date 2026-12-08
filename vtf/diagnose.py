"""Failure-mode attribution: give every wrong answer one cause, computed by code from the scene parameters.

The causes are checked against the scene, not guessed from the reply text. For example "hands swapped" means
the predicted time is exactly the time you would read with the hour and minute hands exchanged, and
"jumped at a crossing" means the predicted terminal belongs to a wire that actually crosses the asked wire.

    vtf diagnose --data data/demo [--json out.json]
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from vtf.grading import time_to_minutes
from vtf.util import read_jsonl

COUNT_QTYPES = {"total", "count_color", "count_shape", "count_color_shape", "count_color_kind", "count_above",
                "above_average", "same_color_as_largest", "n_edges", "n_components", "degree", "count_gt"}

MODES = {
    "no_answer": "no parseable answer in the reply",
    "off_by_one_over": "count one too high",
    "off_by_one_under": "count one too low",
    "overcount": "count more than one too high",
    "undercount": "count more than one too low",
    "hands_swapped": "read the hour hand as the minute hand and vice versa",
    "mirror_not_undone": "read the reflected clock as if it were a normal one",
    "wrong_hour": "minutes right, hour wrong",
    "wrong_minutes": "hour right, minutes wrong",
    "wrong_time": "hour and minutes both wrong",
    "jumped_at_crossing": "ended on a wire that crosses the asked wire (switched tracks at a crossing)",
    "neighbour_terminal": "ended one terminal away, on a wire that does not cross the asked one",
    "lost_wire": "ended on an unrelated terminal",
    "runner_up": "picked the item ranked next to the right one",
    "wrong_item": "picked an item far from the right one in the ranking",
    "used_bar_lengths": "computed the ratio from bar lengths on a truncated axis (fooled by the axis)",
    "misread_value": "read a numeric value off the chart wrongly",
    "path_off_by_one": "shortest path one edge too long or short",
    "arithmetic": "sum or lookup wrong",
    "wrong_yes_no": "yes/no flipped",
    "other": "none of the above",
}


def _count_mode(gold: float, pred: float) -> str:
    d = pred - gold
    if d == 1:
        return "off_by_one_over"
    if d == -1:
        return "off_by_one_under"
    return "overcount" if d > 0 else "undercount"


def _near(a: int, b: int, tol: int = 2) -> bool:
    d = abs(a - b) % 720
    return min(d, 720 - d) <= tol


def _clock_mode(t: dict, pred) -> str:
    p = t["params"]
    h, m = p["hour"], p["minute"]
    gold = (h % 12) * 60 + m
    swapped_m = (5 * (h % 12) + m // 12) % 60  # minute you read if you take the hour hand for the minute hand
    swapped_h = (m // 5) % 12
    if t["answer_type"] == "time":
        try:
            pm = time_to_minutes(pred)
        except ValueError:
            return "no_answer"
        if p.get("mirrored") and _near(pm, (720 - gold) % 720, 3):
            return "mirror_not_undone"
        if _near(pm, swapped_h * 60 + swapped_m, 3):
            return "hands_swapped"
        ph, pmin = divmod(pm, 60)
        if abs(pmin - m) <= max(2, t["tolerance"]):
            return "wrong_hour"
        return "wrong_minutes" if ph == h % 12 else "wrong_time"
    v = int(round(float(pred)))
    if t["qtype"] in ("minutes_past", "mirror_minutes"):
        if t["qtype"] == "mirror_minutes" and abs(v - (60 - m) % 60) <= 1:
            return "mirror_not_undone"
        if abs(v - swapped_m) <= 1:
            return "hands_swapped"
        return "wrong_minutes"
    if t["qtype"] == "hour":
        return "hands_swapped" if v % 12 == swapped_h else "wrong_hour"
    return "other"


def _wire_points(w) -> np.ndarray:
    from vtf.generators.wires import _path

    return _path(w)


def _wires_cross(a, b, px: float = 6.0) -> bool:
    pa, pb = _wire_points(a), _wire_points(b)
    d = np.hypot(pa[:, None, 0] - pb[None, :, 0], pa[:, None, 1] - pb[None, :, 1])
    return bool(d.min() < px)


def _asked_wire(t: dict) -> int:
    wires = t["params"]["wires"]
    if t["qtype"] == "trace":
        return t["qa_meta"]["args"]["k"]
    return next(j for j, w in enumerate(wires) if w["end"] == t["qa_meta"]["args"]["end"])


def crossing_chance(t: dict) -> float:
    """Share of the other wires that cross the asked wire: the chance a wrong answer picked at random among the
    other terminals would be classed `jumped_at_crossing`."""
    wires, k = t["params"]["wires"], _asked_wire(t)
    others = [j for j in range(len(wires)) if j != k]
    return sum(_wires_cross(wires[k], wires[j]) for j in others) / len(others)


def poisson_binomial_tail(ps: list[float], k: int) -> float:
    """P(at least k successes) for independent trials with success probabilities ps (exact, by convolution)."""
    dist = [1.0]
    for p in ps:
        nxt = [0.0] * (len(dist) + 1)
        for i, q in enumerate(dist):
            nxt[i] += q * (1 - p)
            nxt[i + 1] += q * p
        dist = nxt
    return sum(dist[k:])


def _wires_mode(t: dict, pred) -> str:
    wires = t["params"]["wires"]
    from vtf.generators.wires import LETTERS

    if t["qtype"] == "trace":
        k = _asked_wire(t)
        try:
            end = int(str(pred).strip()) - 1
        except ValueError:
            return "no_answer"
        other = next((j for j, w in enumerate(wires) if w["end"] == end), None)
        gold_pos, pred_pos = wires[k]["end"], end
    else:
        end = t["qa_meta"]["args"]["end"]
        k = next(j for j, w in enumerate(wires) if w["end"] == end)
        s = str(pred).strip().upper()[:1]
        other = LETTERS.index(s) if s and s in LETTERS[:len(wires)] else None
        gold_pos, pred_pos = k, other
    if other is None:
        return "no_answer"
    if _wires_cross(wires[k], wires[other]):
        return "jumped_at_crossing"
    return "neighbour_terminal" if abs(gold_pos - pred_pos) == 1 else "lost_wire"


def _rank_mode(order: list[str], gold: str, pred) -> str:
    """order: items from best to worst for the question asked."""
    norm = {o.lower(): i for i, o in enumerate(order)}
    pi = norm.get(str(pred).strip().lower())
    if pi is None:
        return "wrong_item"
    return "runner_up" if abs(pi - norm[gold.lower()]) == 1 else "wrong_item"


def _enum_mode(t: dict, pred) -> str:
    g, q, p = t["generator"], t["qtype"], t["params"]
    if g == "wires":
        return _wires_mode(t, pred)
    if g == "bar_chart" and q in ("argmax", "argmin", "second_highest"):
        order = [c for _, c in sorted(zip(p["values"], p["categories"]), reverse=(q != "argmin"))]
        return _rank_mode(order, t["answer"], pred)
    if g == "table" and q in ("argmax", "argmin", "argmax_sum"):
        a = t["qa_meta"]["args"]
        cols = p["columns"]
        if q == "argmax_sum":
            score = [r[cols.index(a["c1"])] + r[cols.index(a["c2"])] for r in p["data"]]
        else:
            score = [r[cols.index(a["col"])] for r in p["data"]]
        order = [r for _, r in sorted(zip(score, p["rows"]), reverse=(q != "argmin"))]
        return _rank_mode(order, t["answer"], pred)
    return "wrong_item"


def classify(t: dict, r: dict) -> str:
    pred = r.get("pred")
    if pred is None or (isinstance(pred, str) and not pred.strip()):
        return "no_answer"
    g, q, at = t["generator"], t["qtype"], t["answer_type"]
    try:
        if g == "clock":
            return _clock_mode(t, pred)
        if at == "bool":
            return "wrong_yes_no"
        if at == "enum":
            return _enum_mode(t, pred)
        if at == "float":
            if q == "ratio" and t["params"].get("axis_min"):
                a, b = t["qa_meta"]["args"]["a"], t["qa_meta"]["args"]["b"]
                vals, cats, lo = t["params"]["values"], t["params"]["categories"], t["params"]["axis_min"]
                naive = (vals[cats.index(a)] - lo) / (vals[cats.index(b)] - lo)
                if abs(float(pred) - naive) <= max(0.1, 0.1 * naive):
                    return "used_bar_lengths"
            return "misread_value"
        if at == "int":
            v = float(pred)
            if q == "shortest_path":
                return "path_off_by_one" if abs(v - t["answer"]) == 1 else "other"
            if q in COUNT_QTYPES:
                return _count_mode(t["answer"], v)
            if g == "table":
                return "arithmetic"
    except (TypeError, ValueError, KeyError, IndexError):
        return "other"
    return "other"


def diagnose(data_dir: str, json_out: str | None = None, quiet: bool = False) -> dict:
    data = Path(data_dir)
    tasks = {t["id"]: t for t in read_jsonl(data / "tasks.jsonl")}
    out = {}
    for f in sorted((data / "results").glob("*.jsonl")):
        if f.stem in ("oracle", "random"):
            continue
        rows = [r for r in read_jsonl(f) if r.get("error") is None and r["id"] in tasks]
        wrong = [r for r in rows if not r["correct"]]
        modes, by_gen, examples = Counter(), defaultdict(Counter), defaultdict(list)
        for r in wrong:
            m = classify(tasks[r["id"]], r)
            modes[m] += 1
            by_gen[r["generator"]][m] += 1
            if len(examples[m]) < 5:
                examples[m].append({"id": r["id"], "gold": r["gold"], "pred": r["pred"]})
        wire_wrong = [r for r in wrong if r["generator"] == "wires" and classify(tasks[r["id"]], r) != "no_answer"]
        crossing = None
        if wire_wrong:
            ps = [crossing_chance(tasks[r["id"]]) for r in wire_wrong]
            k = modes["jumped_at_crossing"]
            crossing = {"wrong_traces": len(ps), "jumped_at_crossing": k, "expected_by_chance": round(sum(ps), 1),
                        "p_value": poisson_binomial_tail(ps, k)}
        out[f.stem] = {"answered": len(rows), "wrong": len(wrong), "modes": dict(modes.most_common()),
                       "crossing_test": crossing,
                       "by_generator": {g: dict(c.most_common()) for g, c in sorted(by_gen.items())},
                       "examples": dict(examples)}
        if quiet:
            continue
        print(f"\n{f.stem}: {len(wrong)} wrong of {len(rows)}")
        for m, n in modes.most_common():
            print(f"  {n:>4}  {m:<20} {MODES[m]}")
        if crossing:
            print(f"  wire traces: {crossing['jumped_at_crossing']}/{crossing['wrong_traces']} wrong answers ended on a"
                  f" crossing wire; {crossing['expected_by_chance']} expected if the wrong terminal were random"
                  f" (exact p = {crossing['p_value']:.2g})")
    if json_out:
        Path(json_out).write_text(json.dumps({"modes": MODES, "models": out}, indent=1))
    return out
