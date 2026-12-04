"""Synthetic shape scenes: counting, colour, size and spatial relations.

Independent verification: every object is re-detected from the PNG (per-colour masks ->
connected components), its shape is classified from a rotation-invariant compactness
measure, and the answer is recomputed from the detected objects.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from vtf.generators.base import QA, Generator, Verdict, answers_match
from vtf.util import load_rgb

COLORS = {
    "red": (220, 40, 40), "blue": (40, 90, 220), "green": (40, 160, 70),
    "yellow": (240, 200, 30), "purple": (140, 60, 180), "orange": (245, 130, 30),
    "black": (30, 30, 30), "pink": (240, 120, 190), "brown": (130, 80, 40), "cyan": (40, 200, 210),
}
SHAPES = ["circle", "square", "triangle"]
SIZE = 512
MIN_AREA = 80  # components smaller than this are clutter, not objects
CLUTTER = [(150, 150, 150), (175, 175, 175), (125, 125, 125)]
SPECK_NOTE = "Ignore the tiny grey specks. "


def _polygon(shape: str, cx: float, cy: float, r: float, rot: float):
    k = 4 if shape == "square" else 3
    start = rot + (math.pi / 4 if shape == "square" else -math.pi / 2)
    return [(cx + r * math.cos(start + 2 * math.pi * i / k), cy + r * math.sin(start + 2 * math.pi * i / k))
            for i in range(k)]


def _area(shape: str, r: float) -> float:
    return {"circle": math.pi * r * r, "square": 2 * r * r, "triangle": 3 * math.sqrt(3) / 4 * r * r}[shape]


def _plural(shape: str) -> str:
    return shape + "s"


class Shapes(Generator):
    name = "shapes"
    verification = "per-colour connected components + compactness shape classifier"
    skills = ["counting", "color", "spatial"]
    hard_qtypes = {"total", "count_shape", "count_color", "same_color_as_largest"}

    def sample(self, rng: random.Random, d: int) -> dict:
        n = rng.randint(*{1: (3, 5), 2: (5, 8), 3: (8, 12), 4: (12, 16), 5: (16, 22), 6: (24, 32), 7: (32, 42)}[d])
        palette = rng.sample(sorted(COLORS), {1: 3, 2: 4, 3: 5, 4: 7, 5: 10, 6: 10, 7: 10}[d])
        rmin, rmax = (28, 36) if d <= 2 else ((16, 42) if d <= 5 else (11, 22))
        objs = []
        tries = 0
        while len(objs) < n:
            tries += 1
            if tries > 5000:
                raise ValueError("could not place objects")
            r = rng.uniform(rmin, rmax)
            cx, cy = rng.uniform(r + 6, SIZE - r - 6), rng.uniform(r + 6, SIZE - r - 6)
            if any(math.hypot(cx - o["x"], cy - o["y"]) < r + o["r"] + 8 for o in objs):
                continue
            objs.append({"shape": rng.choice(SHAPES), "color": rng.choice(palette), "x": round(cx, 1),
                         "y": round(cy, 1), "r": round(r, 1),
                         "rot": round(rng.uniform(0, 2 * math.pi), 3) if d >= 3 else 0.0})
        clutter = []
        if d >= 4:
            for _ in range(rng.randint(10, 40) if d <= 5 else rng.randint(60, 120)):
                x, y = rng.uniform(4, SIZE - 4), rng.uniform(4, SIZE - 4)
                if all(math.hypot(x - o["x"], y - o["y"]) > o["r"] + 8 for o in objs):
                    # neutral grey specks: never the colour of a real shape, so colour counts stay unambiguous
                    clutter.append({"x": round(x, 1), "y": round(y, 1), "rgb": list(rng.choice(CLUTTER))})
        return {"objects": objs, "clutter": clutter, "bg": [255, 255, 255] if d <= 3 else [238, 238, 232],
                "difficulty": d}

    def render(self, p: dict, path: str) -> dict:
        im = Image.new("RGB", (SIZE, SIZE), tuple(p["bg"]))
        dr = ImageDraw.Draw(im)
        for c in p["clutter"]:
            dr.ellipse([c["x"] - 2, c["y"] - 2, c["x"] + 2, c["y"] + 2], fill=tuple(c["rgb"]))
        for o in p["objects"]:
            col = COLORS[o["color"]]
            if o["shape"] == "circle":
                dr.ellipse([o["x"] - o["r"], o["y"] - o["r"], o["x"] + o["r"], o["y"] + o["r"]], fill=col)
            else:
                dr.polygon(_polygon(o["shape"], o["x"], o["y"], o["r"], o["rot"]), fill=col)
        im.save(path, optimize=False)
        return {"size": [SIZE, SIZE]}

    # ---------- answers from an object list (shared by params path and pixel path) ----------
    @staticmethod
    def _answer(qtype: str, objs: list[dict], args: dict):
        if qtype == "total":
            return len(objs)
        if qtype == "count_shape":
            return sum(o["shape"] == args["shape"] for o in objs)
        if qtype == "count_color":
            return sum(o["color"] == args["color"] for o in objs)
        if qtype == "count_color_shape":
            return sum(o["color"] == args["color"] and o["shape"] == args["shape"] for o in objs)
        if qtype == "largest_color":
            return max(objs, key=lambda o: o["area"])["color"]
        if qtype == "same_color_as_largest":
            c = max(objs, key=lambda o: o["area"])["color"]
            return sum(o["color"] == c for o in objs) - 1
        if qtype == "more_than":
            return sum(o["shape"] == args["s1"] for o in objs) > sum(o["shape"] == args["s2"] for o in objs)
        if qtype == "left_of":
            a = [o for o in objs if o["color"] == args["c1"] and o["shape"] == args["s1"]]
            b = [o for o in objs if o["color"] == args["c2"] and o["shape"] == args["s2"]]
            if len(a) != 1 or len(b) != 1:
                return None
            return a[0]["x"] < b[0]["x"]
        raise KeyError(qtype)

    def _objs(self, p):
        return [dict(o, area=_area(o["shape"], o["r"])) for o in p["objects"]]

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        objs = self._objs(p)
        colors_present = sorted({o["color"] for o in objs})
        out = []

        def add(qtype, templates, atype, skills, args=None, choices=None):
            args = args or {}
            ans = self._answer(qtype, objs, args)
            if ans is None:
                return
            fmt = dict(args)
            tilted = any(o["shape"] == "square" and o["rot"] for o in objs)
            for k in ("shape", "s1", "s2"):
                if k in fmt:
                    fmt[k + "s"] = _plural(fmt[k])
                    if fmt[k] == "square" and tilted:  # a rotated square reads as a "diamond": say it counts
                        fmt[k + "s"] += " (including tilted ones)"
            note = SPECK_NOTE if p["clutter"] else ""
            out.append(QA(qtype, note + rng.choice(templates).format(**fmt), ans, atype, skills, 0.0, choices,
                          {"args": args}))

        shape = rng.choice(SHAPES)
        color = rng.choice(colors_present)
        add("total", ["How many shapes are in the image?", "Count all the shapes in the picture."],
            "int", ["counting"])
        add("count_shape", ["How many {shapes} are there?", "Count the {shapes} in the image."],
            "int", ["counting", "shape"], {"shape": shape})
        add("count_color", ["How many {color} shapes are there?", "How many shapes are {color}?"],
            "int", ["counting", "color"], {"color": color})
        add("count_color_shape", ["How many {color} {shapes} are there?"], "int",
            ["counting", "color", "shape"], {"color": color, "shape": shape})
        add("largest_color", ["What color is the largest shape?", "What is the color of the biggest shape?"],
            "enum", ["size", "color"], choices=sorted(COLORS))
        if p["difficulty"] >= 5:
            add("same_color_as_largest", ["How many other shapes have the same color as the largest shape?"],
                "int", ["size", "color", "counting", "multi_hop"])
        s1, s2 = rng.sample(SHAPES, 2)
        add("more_than", ["Are there more {s1s} than {s2s}?"], "bool", ["counting", "comparison"],
            {"s1": s1, "s2": s2})
        uniq = [o for o in objs if sum(q["color"] == o["color"] and q["shape"] == o["shape"] for q in objs) == 1]
        if len(uniq) >= 2:
            a, b = rng.sample(uniq, 2)
            add("left_of", ["Is the {c1} {s1} to the left of the {c2} {s2}?"], "bool", ["spatial"],
                {"c1": a["color"], "s1": a["shape"], "c2": b["color"], "s2": b["shape"]})
        return out

    def ambiguity(self, p: dict, meta: dict, qa: QA) -> str | None:
        objs = self._objs(p)
        args = qa.meta["args"]
        if qa.qtype in ("largest_color", "same_color_as_largest"):
            a = sorted((o["area"] for o in objs), reverse=True)
            if len(a) > 1 and a[0] < 1.25 * a[1]:
                return "largest shape is not >=25% bigger than the runner-up"
        if qa.qtype == "more_than":
            if sum(o["shape"] == args["s1"] for o in objs) == sum(o["shape"] == args["s2"] for o in objs):
                return "tie between shape counts"
        if qa.qtype == "left_of":
            a = next(o for o in objs if o["color"] == args["c1"] and o["shape"] == args["s1"])
            b = next(o for o in objs if o["color"] == args["c2"] and o["shape"] == args["s2"])
            if abs(a["x"] - b["x"]) < 25:
                return "objects nearly vertically aligned"
        return None

    # ---------- independent pixel path ----------
    def detect(self, image_path: str) -> list[dict]:
        img = load_rgb(image_path)
        found = []
        for name, rgb in COLORS.items():
            mask = (np.abs(img - np.array(rgb)).max(axis=2) <= 12)
            if not mask.any():
                continue
            lab, k = ndimage.label(mask)
            for i in range(1, k + 1):
                ys, xs = np.nonzero(lab == i)
                area = len(xs)
                if area < MIN_AREA:
                    continue
                cx, cy = xs.mean(), ys.mean()
                rmax = np.sqrt(((xs - cx) ** 2 + (ys - cy) ** 2).max()) + 0.5
                ratio = area / (math.pi * rmax * rmax)
                shape = "circle" if ratio > 0.82 else ("square" if ratio > 0.52 else "triangle")
                found.append({"color": name, "shape": shape, "x": float(cx), "y": float(cy),
                              "area": float(area), "ratio": round(float(ratio), 3)})
        return found

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        det = self.detect(image_path)
        if len(det) != len(p["objects"]):
            return Verdict(False, None, f"detected {len(det)} objects, expected {len(p['objects'])}")
        if sorted((o["color"], o["shape"]) for o in det) != sorted((o["color"], o["shape"]) for o in p["objects"]):
            return Verdict(False, None, "detected colour/shape inventory differs from scene")
        derived = self._answer(qa.qtype, det, qa.meta["args"])
        return Verdict(derived is not None and answers_match(derived, qa.answer, qa.answer_type, 0), derived,
                       f"{len(det)} objects re-detected")
