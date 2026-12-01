"""Analog clocks.

Independent verification: hand angles are recovered from the PNG by polar sampling of dark
pixels on rings at two radii (only the minute hand reaches the outer ring), then the time is
recomputed from the measured angles.
"""
from __future__ import annotations

import math
import random
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from vtf.generators.base import QA, Generator, Verdict, answers_match
from vtf.util import font, load_rgb

SIZE = 512


def fmt_time(h: int, m: int) -> str:
    return f"{h}:{m:02d}"


class Clock(Generator):
    name = "clock"
    verification = "polar ring sampling of hand pixels -> recomputed time"
    skills = ["clock_reading"]
    hard_qtypes = {"read_time", "minutes_past", "mirror_time", "mirror_minutes"}

    def sample(self, rng: random.Random, d: int) -> dict:
        h = rng.randint(1, 12)
        step = {1: 30, 2: 15, 3: 5, 4: 1, 5: 1, 6: 1, 7: 1}[d]
        m = rng.randrange(0, 60, step)
        p = {
            "hour": h, "minute": m,
            "numerals": "all" if d <= 3 else ("quarters" if d == 4 else "none"),
            "minute_ticks": 3 <= d <= 6,
            "hour_ticks": d <= 6,
            "hour_len": 0.50 if d <= 3 else (0.60 if d <= 5 else 0.68),
            "minute_len": 0.80 if d <= 3 else 0.74,
            "hour_w": 11 if d <= 5 else 7,
            "second_hand": rng.randint(0, 59) if d >= 5 else None,
            "face": rng.choice(["#ffffff", "#fdf6e3", "#eef3f8", "#f3f0ff", "#eefaf0"]),
            "hand_color": rng.choice([[20, 20, 20], [25, 30, 70], [60, 35, 20]]),
            "R": (R := rng.randint(170, 235)),
            "cx": 256 + rng.randint(-(256 - R - 12), 256 - R - 12),
            "cy": 256 + rng.randint(-(256 - R - 12), 256 - R - 12),
            # levels 5-7: sometimes the image is a mirror reflection; numerals stay on so the mirroring is visible
            "mirrored": d >= 5 and rng.random() < 0.4,
            "difficulty": d,
        }
        if p["mirrored"]:
            p["numerals"] = "all"
        return p

    @staticmethod
    def angles(p: dict) -> tuple[float, float]:
        return ((p["hour"] % 12) * 30 + p["minute"] * 0.5) % 360, (p["minute"] * 6) % 360

    def render(self, p: dict, path: str) -> dict:
        im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        C, CY, R, HAND = p["cx"], p["cy"], p["R"], tuple(p["hand_color"])
        dr.ellipse([C - R, CY - R, C + R, CY + R], fill=p["face"], outline=(40, 40, 40), width=5)

        def pt(deg, r):
            a = math.radians(deg)
            return C + r * math.sin(a), CY - r * math.cos(a)

        for i in range(60):
            if i % 5 == 0 and p.get("hour_ticks", True):
                dr.line([pt(i * 6, 0.90 * R), pt(i * 6, 0.99 * R)], fill=(40, 40, 40), width=5)
            elif p["minute_ticks"]:
                dr.line([pt(i * 6, 0.94 * R), pt(i * 6, 0.99 * R)], fill=(90, 90, 90), width=2)
        mir = p.get("mirrored", False)  # mirrored clocks keep numerals clear of the long hands
        f = font(max(16, R // (11 if mir else 8)), bold=True)
        for hnum in range(1, 13):
            if p["numerals"] == "all" or (p["numerals"] == "quarters" and hnum % 3 == 0):
                dr.text(pt(hnum * 30, (0.84 if mir else 0.80) * R), str(hnum), font=f, fill=(30, 30, 30), anchor="mm")
        ha, ma = self.angles(p)
        dr.line([(C, CY), pt(ha, p["hour_len"] * R)], fill=HAND, width=p.get("hour_w", 11))
        dr.line([(C, CY), pt(ma, p["minute_len"] * R)], fill=HAND, width=6)
        if p["second_hand"] is not None:
            dr.line([pt(p["second_hand"] * 6 + 180, 0.15 * R), pt(p["second_hand"] * 6, 0.88 * R)],
                    fill=(210, 30, 30), width=2)
        dr.ellipse([C - 9, CY - 9, C + 9, CY + 9], fill=HAND)
        if p.get("mirrored"):
            im = ImageOps.mirror(im)
        im.save(path, optimize=False)
        return {"size": [SIZE, SIZE], "center": [C, CY], "radius": R}

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        d = p["difficulty"]
        tol = 0 if d <= 3 else (1 if d <= 6 else 2)
        t = fmt_time(p["hour"], p["minute"])
        if p.get("mirrored"):
            pre = "This image shows an analog clock reflected in a mirror. "
            return [
                QA("mirror_time", pre + rng.choice(["What time does the real clock show?",
                                                    "What is the actual time on the clock?"]),
                   t, "time", ["clock_reading", "mirror_reasoning"], tol),
                QA("mirror_minutes", pre + "How many minutes past the hour does the real clock show?",
                   p["minute"], "int", ["clock_reading", "mirror_reasoning"], tol),
            ]
        return [
            QA("read_time", rng.choice(["What time does the clock show?", "What time is it on this clock?",
                                        "Read the time shown on the analog clock."]),
               t, "time", ["clock_reading"], tol),
            QA("minutes_past", rng.choice(["How many minutes past the hour does the clock show?",
                                           "What is the minute value shown on the clock?"]),
               p["minute"], "int", ["clock_reading"], tol),
            QA("hour", rng.choice(["What hour does the clock show (ignore minutes)?",
                                   "Which hour is it according to the clock?"]),
               p["hour"], "int", ["clock_reading"], 0),
        ]

    def ambiguity(self, p: dict, meta: dict, qa: QA) -> Optional[str]:
        ha, ma = self.angles(p)
        diff = abs(ha - ma) % 360
        # near-equal hand lengths at levels 6-7 need a wider separation to stay human-readable
        if min(diff, 360 - diff) < (12 if p["difficulty"] <= 5 else 25):
            return "hour and minute hands overlap"
        if p["difficulty"] >= 6:
            # near-equal hands: reject times whose hand-swapped reading is also a valid clock position
            m2 = ha / 6.0
            h2 = round((ma - m2 * 0.5) / 30.0)
            err = abs((ma - (h2 * 30 + m2 * 0.5)) % 360)
            if min(err, 360 - err) < 6:
                return "hands could be swapped (another valid time)"
        if qa.qtype == "hour" and p["minute"] >= 55:
            return "hour hand almost at next hour"
        return None

    # ---------- pixel path ----------
    @staticmethod
    def _runs(img: np.ndarray, radius: float, C: float, CY: float) -> list[float]:
        angs = np.arange(0, 360, 0.5)
        dark = []
        for a in angs:
            hit = False
            for dr_ in (-3, 0, 3):
                x = C + (radius + dr_) * math.sin(math.radians(a))
                y = CY - (radius + dr_) * math.cos(math.radians(a))
                px = img[int(round(y)), int(round(x))]
                if px.max() < 90:
                    hit = True
                    break
            dark.append(hit)
        dark = np.array(dark)
        if dark.all() or not dark.any():
            return []
        shift = int(np.argmin(dark))  # rotate so we start outside a run
        rolled = np.roll(dark, -shift)
        runs, start = [], None
        for i, v in enumerate(list(rolled) + [False]):
            if v and start is None:
                start = i
            if not v and start is not None:
                mid = (start + i - 1) / 2
                runs.append(((mid + shift) * 0.5) % 360)
                start = None
        return runs

    def read(self, image_path: str, p: dict) -> tuple[int, int]:
        img = load_rgb(image_path)
        if p.get("mirrored"):  # undo the reflection, then read as a normal clock
            img = img[:, ::-1]
        C, CY, R = p["cx"], p["cy"], p["R"]
        outer = (p["hour_len"] + p["minute_len"]) / 2 * R
        mins = self._runs(img, outer, C, CY)
        if len(mins) != 1:
            raise ValueError(f"expected 1 minute-hand run, got {len(mins)}")
        ma = mins[0]
        inner = self._runs(img, 0.30 * R, C, CY)
        others = [a for a in inner if min(abs(a - ma) % 360, 360 - abs(a - ma) % 360) > 6]
        ha = others[0] if others else ma
        minute = int(round(ma / 6)) % 60
        hour = int(round((ha - minute * 0.5) / 30)) % 12
        return (12 if hour == 0 else hour), minute

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        try:
            h, m = self.read(image_path, p)
        except ValueError as e:
            return Verdict(False, None, str(e))
        derived = {"read_time": fmt_time(h, m), "minutes_past": m, "hour": h,
                   "mirror_time": fmt_time(h, m), "mirror_minutes": m}[qa.qtype]
        return Verdict(answers_match(derived, qa.answer, qa.answer_type, qa.tolerance), derived,
                       f"read {fmt_time(h, m)}")
