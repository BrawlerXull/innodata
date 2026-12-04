"""Tangled wires: follow a line from a left label to its right label (a known VLM weak spot).

Independent verification: a pixel tracer starts at each left terminal and follows the ink with
a momentum (straight-through-crossings) rule until it reaches the right side; the terminal it
lands on must equal the scene's mapping.  Scenes where wires run near-parallel, cross at shallow
angles, or pass close to a terminal are rejected as ambiguous.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw

from vtf.generators.base import QA, Generator, Verdict
from vtf.util import font, load_rgb

W, H = 560, 480
XL, XR = 70, W - 70
COLS = [(200, 50, 50), (40, 90, 210), (40, 150, 70), (230, 130, 30), (130, 60, 170), (30, 160, 170),
        (170, 120, 40), (90, 90, 90)]
LETTERS = "ABCDEFGHIJKLMNOP"
MAX_WIRES = 9  # beyond this, steep-crossing layouts become rare on the 480 px canvas
MIN_CROSS_DEG = 40
NEAR_PX = 14  # wires closer than this (centre to centre) look like they touch


def _bezier(p0, p1, p2, p3, n=400):
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * p0 + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def max_turn_deg(q: np.ndarray, arc: float = 15.0) -> float:
    """Largest change of direction within any `arc` pixels of path length (kinks confuse humans too)."""
    d = np.diff(q, axis=0)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(d, axis=1))])
    ang = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    j = np.searchsorted(s, s[:-1] + arc)
    ok = j < len(ang)
    return float(np.degrees(np.abs(ang[j[ok]] - ang[np.nonzero(ok)[0]]).max())) if ok.any() else 0.0


def _path(w) -> np.ndarray:
    pts = [np.array(q, dtype=float) for q in w["ctrl"]]
    segs = [_bezier(*pts[i:i + 4]) for i in range(0, len(pts) - 1, 3)]
    return np.vstack(segs)


class Wires(Generator):
    name = "wires"
    verification = "pixel tracer follows each wire from its terminal (straight through crossings)"
    skills = ["line_tracing"]
    hard_qtypes = {"trace", "trace_reverse"}

    @staticmethod
    def _candidate(rng, d, p0, p3):
        """Control points; wires leave and enter terminals horizontally."""
        if d <= 3:
            return [p0, [rng.uniform(150, 260), p0[1]], [rng.uniform(300, 410), p3[1]], p3]
        mid = [rng.uniform(230, 330), rng.uniform(40, H - 40)]
        c1 = [rng.uniform(140, 210), p0[1]]
        dx, dy = rng.uniform(30, 70), rng.uniform(-80, 80) * (1 if d >= 6 else 0.5)
        c2, c3 = [mid[0] - dx, mid[1] - dy], [mid[0] + dx, mid[1] + dy]
        c4 = [rng.uniform(350, 420), p3[1]]
        return [p0, c1, c2, mid, c3, c4, p3]

    def sample(self, rng: random.Random, d: int) -> dict:
        n = {1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 8}[d]
        n = int(self.overrides.get("n", n))  # sweeps can go beyond 8 wires (terminal spacing shrinks)
        if not 2 <= n <= MAX_WIRES:
            raise ValueError(f"wire count must be 2..{MAX_WIRES}")
        ys = [round(H * (k + 1) / (n + 1), 1) for k in range(n)]
        perm = list(range(n))
        rng.shuffle(perm)
        wires, paths, crossings = [], [], []
        for k in range(n):
            p0, p3 = [XL, ys[k]], [XR, ys[perm[k]]]
            for _ in range(400):
                ctrl = [[round(a, 1), round(b, 1)] for a, b in self._candidate(rng, d, p0, p3)]
                w = {"ctrl": ctrl, "end": perm[k]}
                q = _path(w)
                reason, pts = self._conflict(q, k, perm[k], paths, ys, crossings)
                if reason is None:
                    crossings += pts
                    break
            else:
                raise ValueError("could not route wire without shallow crossings")
            wires.append(w)
            paths.append((q, k, perm[k]))
        same = d >= 3
        return {"wires": wires, "ys": ys, "difficulty": d,
                "colors": [[60, 60, 60]] * n if same else [list(c) for c in rng.sample(COLS, n)],
                "width": 3}

    @staticmethod
    def _conflict(q, start, end, placed, ys, crossings) -> tuple[str | None, list]:
        """Why a new wire would be ambiguous against already-placed wires (None if fine), plus its crossing points.

        A human can follow a wire through a crossing only if the crossing is steep, both wires are locally
        straight there (no "kiss" where a wire bottoms out on another), and crossings are not bunched together.
        """
        if np.any((q[:, 1] < 10) | (q[:, 1] > H - 10)):
            return "wire leaves the canvas", []
        if max_turn_deg(q) > 90:
            return "sharp kink", []
        qs = q[::3]
        tqs = np.gradient(q, axis=0)[::3]
        hq = np.unwrap(np.arctan2(tqs[:, 1], tqs[:, 0]))
        new_pts = []
        for (o, ostart, oend) in placed:
            os_ = o[::3]
            tos = np.gradient(o, axis=0)[::3]
            ho = np.unwrap(np.arctan2(tos[:, 1], tos[:, 0]))
            dmat = np.linalg.norm(qs[:, None, :] - os_[None, :, :], axis=2)
            close = np.argwhere(dmat < NEAR_PX)  # near-misses read like touches, so they must pass the same tests
            pair_pts = []
            for a, b in close:
                ta, tb = tqs[a], tos[b]
                cosang = abs(ta @ tb) / (np.linalg.norm(ta) * np.linalg.norm(tb) + 1e-9)
                if math.degrees(math.acos(min(1.0, cosang))) < MIN_CROSS_DEG:
                    return "shallow crossing", []
                for h, i in ((hq, a), (ho, b)):  # both wires nearly straight within ~12px of the crossing
                    lo_, hi_ = max(0, i - 4), min(len(h) - 1, i + 4)
                    if math.degrees(abs(h[hi_] - h[lo_])) > 30:
                        return "crossing on a bend", []
            # one crossing = one contiguous run of close samples along the new wire
            runs, cur = [], []
            for a, b in sorted(map(tuple, close)):
                if cur and a - cur[-1][0] > 2:
                    runs.append(cur)
                    cur = []
                cur.append((a, b))
            if cur:
                runs.append(cur)
            for run in runs:
                a, b = run[len(run) // 2]
                pair_pts.append((qs[a] + os_[b]) / 2)
            if len(pair_pts) > 1 and min(np.hypot(*(x - y)) for i, x in enumerate(pair_pts) for y in pair_pts[i + 1:]) < 30:
                return "double crossing", []
            new_pts += pair_pts
            # each wire keeps clear of the other's terminals, and vice versa
            for path_, (other_s, other_e) in ((q, (ostart, oend)), (o, (start, end))):
                for x, y in ((XL, ys[other_s]), (XR, ys[other_e])):
                    if np.min(np.hypot(path_[:, 0] - x, path_[:, 1] - y)) < 16:
                        return "passes near a terminal", []
        for i, x in enumerate(new_pts):  # crossings must not bunch into junctions
            for y in list(crossings) + new_pts[i + 1:]:
                if np.hypot(*(x - y)) < 18:
                    return "crossings bunched together", []
        return None, new_pts

    def render(self, p: dict, path: str) -> dict:
        im = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        for w, c in zip(p["wires"], p["colors"]):
            pts = [tuple(q) for q in _path(w)]
            dr.line(pts, fill=tuple(c), width=p["width"], joint="curve")
        f = font(18, bold=True)
        n = len(p["wires"])
        for k in range(n):
            for x, lab in ((XL - 26, LETTERS[k]), (XR + 26, str(k + 1))):
                y = p["ys"][k]
                dr.ellipse([x - 15, y - 15, x + 15, y + 15], fill=(235, 240, 250), outline=(60, 80, 140), width=2)
                dr.text((x, y), lab, font=f, fill=(20, 20, 40), anchor="mm")
            dr.line([(XL - 11, p["ys"][k]), (XL, p["ys"][k])], fill=tuple(p["colors"][k]), width=p["width"])
        for w, c in zip(p["wires"], p["colors"]):
            y = p["ys"][w["end"]]
            dr.line([(XR, y), (XR + 11, y)], fill=tuple(c), width=p["width"])
        im.save(path, optimize=False)
        return {"size": [W, H]}

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        n = len(p["wires"])
        k = rng.randrange(n)
        lab = LETTERS[k]
        end = p["wires"][k]["end"]
        nums = [str(i + 1) for i in range(n)]
        rev = next(i for i, w in enumerate(p["wires"]) if w["end"] == end)
        return [
            QA("trace", rng.choice([f"Follow the wire that starts at {lab} on the left. Which number does it end at on the right?",
                                    f"Which numbered terminal on the right is wire {lab} connected to?"]),
               str(end + 1), "enum", ["line_tracing"], choices=nums, meta={"args": {"k": k}}),
            QA("trace_reverse", f"Which letter on the left is connected to terminal {end + 1} on the right?",
               LETTERS[rev], "enum", ["line_tracing"], choices=list(LETTERS[:n]), meta={"args": {"end": end}}),
        ]

    def scene_ambiguity(self, image_path: str, p: dict, meta: dict) -> str | None:
        placed, crossings = [], []
        for k, w in enumerate(p["wires"]):
            q = _path(w)
            r, pts = self._conflict(q, k, w["end"], placed, p["ys"], crossings)
            if r:
                return f"wire {k}: {r}"
            crossings += pts
            placed.append((q, k, w["end"]))
        return None

    def trace(self, img: np.ndarray, y0: float) -> float | None:
        """Follow ink from a left terminal; prefer the straightest continuation that stays on ink 2.5px and 5px ahead."""
        x, y, th = float(XL), float(y0), 0.0
        ink = img.min(axis=2) < 200  # any wire colour (label fills are lighter than this)

        def on(px, py):
            xi, yi = int(round(px)), int(round(py))
            return 0 <= yi < H and 0 <= xi < W and ink[yi, xi]

        for _ in range(4000):
            for dt in sorted(range(-75, 76, 3), key=abs):
                t = th + math.radians(dt)
                c, s_ = math.cos(t), math.sin(t)
                if on(x + 2.5 * c, y + 2.5 * s_) and on(x + 5 * c, y + 5 * s_):
                    x, y, th = x + 2.5 * c, y + 2.5 * s_, t
                    break
            else:
                return None
            if x >= XR - 1:
                return y
        return None

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        img = load_rgb(image_path)
        landed = []
        for k in range(len(p["wires"])):
            y = self.trace(img, p["ys"][k])
            if y is None:
                return Verdict(False, None, f"tracer lost wire {k}")
            end = int(np.argmin([abs(y - yy) for yy in p["ys"]]))
            if abs(p["ys"][end] - y) > 10:
                return Verdict(False, None, f"wire {k} ended between terminals")
            landed.append(end)
        if landed != [w["end"] for w in p["wires"]]:
            return Verdict(False, landed, "traced mapping differs from scene")
        if qa.qtype == "trace":
            derived = str(landed[qa.meta["args"]["k"]] + 1)
        else:
            derived = LETTERS[landed.index(qa.meta["args"]["end"])]
        return Verdict(derived == qa.answer, derived, "all wires traced from pixels")
