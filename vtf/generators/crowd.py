"""Dense counting: many small, similar objects (a known VLM weak spot).

Independent verification: objects are re-counted from the PNG with per-colour connected
components; scenes guarantee a minimum gap so components never merge.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

from vtf.generators.base import QA, Generator, Verdict, answers_match
from vtf.util import load_rgb

SIZE = 512
COLORS = {"red": (215, 45, 45), "blue": (45, 95, 215), "green": (45, 155, 75), "orange": (240, 135, 35),
          "purple": (135, 65, 175)}
KINDS = ["dot", "star", "square"]


def _star(cx, cy, r, rot):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = rot + math.pi * i / 5 - math.pi / 2
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


class Crowd(Generator):
    name = "crowd"
    verification = "per-colour connected-component recount from pixels"
    skills = ["counting"]
    hard_qtypes = {"total", "count_color", "count_color_kind"}

    def sample(self, rng: random.Random, d: int) -> dict:
        n = rng.randint(*{1: (5, 10), 2: (10, 20), 3: (20, 35), 4: (35, 50), 5: (50, 70),
                          6: (70, 100), 7: (100, 150)}[d])
        n = int(self.overrides.get("n", n))
        ncol = 1 if d <= 2 else (2 if d <= 4 else 3)
        palette = rng.sample(sorted(COLORS), ncol)
        kinds = ["dot"] if d <= 3 else (rng.sample(KINDS, 2) if d <= 5 else KINDS)
        rmin, rmax = (9, 13) if d <= 4 else (6, 11)
        gap = 6 if d <= 4 else 3
        objs, tries = [], 0
        while len(objs) < n:
            tries += 1
            if tries > 20000:
                raise ValueError("could not place crowd")
            r = rng.uniform(rmin, rmax)
            x, y = rng.uniform(r + 4, SIZE - r - 4), rng.uniform(r + 4, SIZE - r - 4)
            if any(math.hypot(x - o["x"], y - o["y"]) < r + o["r"] + gap for o in objs):
                continue
            objs.append({"x": round(x, 1), "y": round(y, 1), "r": round(r, 1), "color": rng.choice(palette),
                         "kind": rng.choice(kinds), "rot": round(rng.uniform(0, math.pi), 3)})
        return {"objects": objs, "difficulty": d, "bg": [255, 255, 255] if d <= 5 else [246, 244, 238]}

    def render(self, p: dict, path: str) -> dict:
        im = Image.new("RGB", (SIZE, SIZE), tuple(p["bg"]))
        dr = ImageDraw.Draw(im)
        for o in p["objects"]:
            c = COLORS[o["color"]]
            x, y, r = o["x"], o["y"], o["r"]
            if o["kind"] == "dot":
                dr.ellipse([x - r, y - r, x + r, y + r], fill=c)
            elif o["kind"] == "square":
                a = o["rot"]
                dr.polygon([(x + r * math.cos(a + math.pi / 4 + k * math.pi / 2),
                             y + r * math.sin(a + math.pi / 4 + k * math.pi / 2)) for k in range(4)], fill=c)
            else:
                dr.polygon(_star(x, y, r, o["rot"]), fill=c)
        im.save(path, optimize=False)
        return {"size": [SIZE, SIZE]}

    @staticmethod
    def _answer(qtype, objs, args):
        if qtype == "total":
            return len(objs)
        if qtype == "count_color":
            return sum(o["color"] == args["color"] for o in objs)
        if qtype == "count_color_kind":
            return sum(o["color"] == args["color"] and o["kind"] == args["kind"] for o in objs)
        raise KeyError(qtype)

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        objs = p["objects"]
        colors = sorted({o["color"] for o in objs})
        kinds = sorted({o["kind"] for o in objs})
        # squares are drawn at random rotations; a 45-degree square reads as a "diamond", so say so explicitly
        # "dots" was ambiguous (Sonnet read it as any small mark), so filled circles are called circles
        word = {"dot": "circles", "star": "stars", "square": "squares (including tilted ones)"}
        out = [QA("total", rng.choice(["How many objects are in the image?", "Count every object in the picture. How many are there?"]),
                  len(objs), "int", ["counting", "dense_counting"], meta={"args": {}})]
        if len(colors) > 1:
            c = rng.choice(colors)
            out.append(QA("count_color", f"How many {c} objects are there?", self._answer("count_color", objs, {"color": c}),
                          "int", ["counting", "dense_counting", "color"], meta={"args": {"color": c}}))
        if len(kinds) > 1:
            c, k = rng.choice(colors), rng.choice(kinds)
            out.append(QA("count_color_kind", f"How many {c} {word[k]} are there?",
                          self._answer("count_color_kind", objs, {"color": c, "kind": k}), "int",
                          ["counting", "dense_counting", "color", "shape"], meta={"args": {"color": c, "kind": k}}))
        return out

    def ambiguity(self, p: dict, meta: dict, qa: QA) -> str | None:
        if qa.answer == 0:
            return "zero-count question"
        return None

    def detect(self, image_path: str) -> list[dict]:
        img = load_rgb(image_path)
        found = []
        for name, rgb in COLORS.items():
            mask = np.abs(img - np.array(rgb)).max(axis=2) <= 12
            if not mask.any():
                continue
            lab, k = ndimage.label(mask)
            sizes = ndimage.sum(mask, lab, range(1, k + 1))
            for i, area in enumerate(sizes, 1):
                if area < 25:
                    continue
                ys, xs = np.nonzero(lab == i)
                cx, cy = xs.mean(), ys.mean()
                rmax = np.sqrt(((xs - cx) ** 2 + (ys - cy) ** 2).max()) + 0.5
                ratio = area / (math.pi * rmax * rmax)
                kind = "dot" if ratio > 0.8 else ("square" if ratio > 0.5 else "star")
                found.append({"color": name, "kind": kind, "area": float(area)})
        return found

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        det = self.detect(image_path)
        if len(det) != len(p["objects"]):
            return Verdict(False, None, f"recounted {len(det)}, expected {len(p['objects'])}")
        if qa.qtype == "count_color_kind" and sorted((o["color"], o["kind"]) for o in det) != \
                sorted((o["color"], o["kind"]) for o in p["objects"]):
            return Verdict(False, None, "detected colour/kind inventory differs")
        derived = self._answer(qa.qtype, det, qa.meta["args"])
        return Verdict(answers_match(derived, qa.answer, "int", 0), derived, f"{len(det)} objects recounted")
