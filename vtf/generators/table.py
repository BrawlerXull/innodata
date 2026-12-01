"""Rendered data tables: lookup, ranking, aggregation, filtering.

Independent verification: the answer is recomputed from the exact strings that were drawn
into each cell (captured at render time, parsed back to numbers), and every cell's text
bounding box is checked to lie fully inside its cell (no clipped / overflowing text).
"""
from __future__ import annotations

import random
from typing import Optional

from PIL import Image, ImageDraw

from vtf.generators.base import QA, Generator, Verdict, answers_match
from vtf.util import font

THEMES = {
    "Store inventory": (["Laptop", "Phone", "Tablet", "Camera", "Monitor", "Printer", "Router", "Speaker",
                         "Headset", "Keyboard", "Mouse", "Charger", "Drone", "Watch", "Projector", "Scanner", "Webcam", "Tripod",
                         "Microphone", "Modem", "Earbuds", "Smart TV", "Console", "Kindle", "Power Bank", "SSD"],
                        [("Price", 100, 2000), ("Stock", 0, 300), ("Rating", 10, 50), ("Returns", 0, 40)]),
    "Exam scores": (["Aarav", "Diya", "Kabir", "Meera", "Rohan", "Isha", "Vikram", "Ananya",
                     "Arjun", "Sara", "Nikhil", "Pooja", "Rahul", "Tara", "Yash", "Zoya", "Aditi", "Dev",
                     "Farhan", "Gauri", "Ishaan", "Jiya", "Kunal", "Lavanya", "Manav", "Neha"],
                    [("Math", 20, 100), ("Science", 20, 100), ("English", 20, 100), ("History", 20, 100)]),
    "City stats": (["Lucknow", "Bhopal", "Chennai", "Kolkata", "Nashik", "Vadodara", "Ludhiana", "Madurai",
                    "Raipur", "Kanpur", "Amritsar", "Varanasi", "Guwahati", "Mangalore", "Udaipur", "Ajmer",
                    "Dehradun", "Jodhpur", "Mysuru", "Rajkot", "Siliguri", "Tirupati", "Vellore", "Warangal"],
                   [("Parks", 5, 120), ("Schools", 50, 900), ("Hospitals", 5, 200), ("Bridges", 1, 60)]),
}


class Table(Generator):
    name = "table"
    verification = "answer recomputed from drawn cell strings + text-overflow check"
    skills = ["table_reading"]
    hard_qtypes = {"sum", "count_gt", "argmax_sum"}

    def sample(self, rng: random.Random, d: int) -> dict:
        title = rng.choice(sorted(THEMES))
        names, cols = THEMES[title]
        nrows = rng.randint(*{1: (3, 4), 2: (5, 6), 3: (7, 9), 4: (10, 12), 5: (13, 16), 6: (17, 21), 7: (21, 24)}[d])
        ncols = {1: 1, 2: 2, 3: rng.randint(2, 3), 4: 3, 5: 4, 6: 4, 7: 4}[d]
        cols = rng.sample(cols, ncols)
        rows = rng.sample(names, nrows)
        data = [[rng.randint(lo, hi) for (_, lo, hi) in cols] for _ in rows]
        return {"title": title, "columns": [c[0] for c in cols], "rows": rows, "data": data,
                "font_size": {1: 20, 2: 18, 3: 17, 4: 15, 5: 13, 6: 12, 7: 11}[d], "zebra": d >= 3, "difficulty": d}

    def render(self, p: dict, path: str) -> dict:
        fs = p["font_size"]
        f, fb = font(fs), font(fs, bold=True)
        rh = int(fs * 1.9)
        cols_text = [["Name"] + p["rows"]] + [[c] + [str(r[k]) for r in p["data"]] for k, c in enumerate(p["columns"])]
        widths = [max(int(fb.getlength(t)) for t in col) + 24 for col in cols_text]
        widths = [max(widths[0], 130)] + [max(w, 90) for w in widths[1:]]
        W = 20 + sum(widths) + 20
        H = 60 + rh * (len(p["rows"]) + 1) + 20
        im = Image.new("RGB", (W, H), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        dr.text((W // 2, 30), p["title"], font=font(fs + 4, bold=True), fill=(20, 20, 20), anchor="mm")
        x0, y0 = 20, 60
        xs = [x0]
        for w in widths:
            xs.append(xs[-1] + w)
        cells = []
        overflow = 0
        header = ["Name"] + p["columns"]
        for r in range(len(p["rows"]) + 1):
            top = y0 + r * rh
            if r == 0:
                dr.rectangle([xs[0], top, xs[-1], top + rh], fill=(225, 232, 245))
            elif p["zebra"] and r % 2 == 0:
                dr.rectangle([xs[0], top, xs[-1], top + rh], fill=(244, 244, 244))
            row_cells = []
            for c in range(len(header)):
                txt = header[c] if r == 0 else (p["rows"][r - 1] if c == 0 else str(p["data"][r - 1][c - 1]))
                fnt = fb if r == 0 else f
                anchor = "lm" if c == 0 else "rm"
                tx = xs[c] + 8 if c == 0 else xs[c + 1] - 8
                ty = top + rh / 2
                dr.text((tx, ty), txt, font=fnt, fill=(20, 20, 20), anchor=anchor)
                bb = dr.textbbox((tx, ty), txt, font=fnt, anchor=anchor)
                if bb[0] < xs[c] + 2 or bb[2] > xs[c + 1] - 2 or bb[1] < top + 1 or bb[3] > top + rh - 1:
                    overflow += 1
                row_cells.append(txt)
            cells.append(row_cells)
        for x in xs:
            dr.line([(x, y0), (x, y0 + rh * (len(p["rows"]) + 1))], fill=(160, 160, 160), width=1)
        for r in range(len(p["rows"]) + 2):
            dr.line([(xs[0], y0 + r * rh), (xs[-1], y0 + r * rh)], fill=(160, 160, 160), width=1)
        im.save(path, optimize=False)
        return {"size": [W, H], "cells": cells, "overflow_cells": overflow}

    @staticmethod
    def _answer(qtype, rows, cols, data, args):
        ci = cols.index(args["col"]) if "col" in args else None
        col = [r[ci] for r in data] if ci is not None else None
        if qtype == "lookup":
            return data[rows.index(args["row"])][ci]
        if qtype == "argmax":
            return rows[max(range(len(rows)), key=lambda i: col[i])]
        if qtype == "argmin":
            return rows[min(range(len(rows)), key=lambda i: col[i])]
        if qtype == "sum":
            return sum(col)
        if qtype == "count_gt":
            return sum(v > args["t"] for v in col)
        if qtype == "compare":
            return data[rows.index(args["a"])][ci] > data[rows.index(args["b"])][ci]
        if qtype == "argmax_sum":
            c1, c2 = cols.index(args["c1"]), cols.index(args["c2"])
            return rows[max(range(len(rows)), key=lambda i: data[i][c1] + data[i][c2])]
        raise KeyError(qtype)

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        rows, cols, data, d = p["rows"], p["columns"], p["data"], p["difficulty"]
        col = rng.choice(cols)
        out = []

        def add(qtype, templates, atype, skills, args):
            out.append(QA(qtype, rng.choice(templates).format(**args),
                          self._answer(qtype, rows, cols, data, args), atype, ["table_reading"] + skills, 0.0,
                          rows if atype == "enum" else None, {"args": args}))

        add("lookup", ["What is the {col} value for {row}?", "According to the table, what is {row}'s {col}?"],
            "int", ["lookup"], {"col": col, "row": rng.choice(rows)})
        add("argmax", ["Which row has the highest {col}?", "Who/what has the largest {col} in the table?"],
            "enum", ["comparison"], {"col": col})
        add("argmin", ["Which row has the lowest {col}?"], "enum", ["comparison"], {"col": col})
        a, b = rng.sample(rows, 2)
        add("compare", ["Is the {col} of {a} greater than that of {b}?"], "bool", ["lookup", "comparison"],
            {"col": col, "a": a, "b": b})
        if d >= 2:
            add("sum", ["What is the total {col} across all rows?", "Add up the {col} column. What is the sum?"],
                "int", ["arithmetic"], {"col": col})
            vals = sorted({r[cols.index(col)] for r in data})
            if len(vals) >= 2:
                k = rng.randrange(len(vals) - 1)
                t = (vals[k] + vals[k + 1]) // 2
                if t not in vals:
                    add("count_gt", ["How many rows have {col} greater than {t}?"], "int",
                        ["filtering", "counting"], {"col": col, "t": t})
        if d >= 4 and len(cols) >= 2:
            c1, c2 = rng.sample(cols, 2)
            add("argmax_sum", ["Which row has the largest combined {c1} + {c2}?"], "enum",
                ["arithmetic", "multi_hop"], {"c1": c1, "c2": c2})
        return out

    def ambiguity(self, p: dict, meta: dict, qa: QA) -> Optional[str]:
        rows, cols, data = p["rows"], p["columns"], p["data"]
        args = qa.meta["args"]
        if qa.qtype in ("argmax", "argmin"):
            col = sorted(r[cols.index(args["col"])] for r in data)
            if (qa.qtype == "argmax" and col[-1] == col[-2]) or (qa.qtype == "argmin" and col[0] == col[1]):
                return "tie in ranked column"
        if qa.qtype == "argmax_sum":
            s = sorted((r[cols.index(args["c1"])] + r[cols.index(args["c2"])] for r in data), reverse=True)
            if s[0] == s[1]:
                return "tie in combined score"
        if qa.qtype == "compare":
            ci = cols.index(args["col"])
            if data[rows.index(args["a"])][ci] == data[rows.index(args["b"])][ci]:
                return "compared values equal"
        return None

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        if meta["overflow_cells"]:
            return Verdict(False, None, f"{meta['overflow_cells']} cells overflow")
        cells = meta["cells"]
        cols = cells[0][1:]
        rows = [r[0] for r in cells[1:]]
        data = [[int(x) for x in r[1:]] for r in cells[1:]]
        derived = self._answer(qa.qtype, rows, cols, data, qa.meta["args"])
        return Verdict(answers_match(derived, qa.answer, qa.answer_type, 0), derived, "recomputed from drawn cells")
