"""Node-link graphs: connectivity, path length, degree.

Independent verification: the adjacency matrix is re-read from the PNG (for every node pair,
sample pixels along the segment between them) and the answer is recomputed with a plain BFS.
Scenes where a non-edge *looks* like an edge (e.g. collinear nodes) are rejected.
"""
from __future__ import annotations

import math
import random
from collections import deque
from typing import Optional

import networkx as nx
from PIL import Image, ImageDraw

from vtf.generators.base import QA, Generator, Verdict, answers_match
from vtf.util import font, load_rgb

SIZE, NR = 512, 18
LABELS = "ABCDEFGHIJKLMNOP"


def _seg_point_dist(px, py, ax, ay, bx, by) -> float:
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class Graph(Generator):
    name = "graph"
    verification = "adjacency re-read from pixels along every node pair -> BFS"
    skills = ["graph_reasoning"]
    hard_qtypes = {"shortest_path", "n_edges", "n_components", "max_degree"}

    def sample(self, rng: random.Random, d: int) -> dict:
        n = rng.randint(*{1: (4, 5), 2: (5, 7), 3: (7, 9), 4: (9, 11), 5: (11, 13), 6: (13, 15), 7: (15, 16)}[d])
        pts = []
        tries = 0
        while len(pts) < n:
            tries += 1
            if tries > 5000:
                raise ValueError("could not place nodes")
            x, y = rng.uniform(40, SIZE - 40), rng.uniform(40, SIZE - 40)
            if all(math.hypot(x - a, y - b) > (80 if d <= 5 else 62) for a, b in pts):
                pts.append([round(x, 1), round(y, 1)])
        clear = []
        for i in range(n):
            for j in range(i + 1, n):
                (ax, ay), (bx, by) = pts[i], pts[j]
                if all(_seg_point_dist(pts[k][0], pts[k][1], ax, ay, bx, by) > NR + 10
                       for k in range(n) if k not in (i, j)):
                    clear.append([i, j])
        p_edge = {1: 0.35, 2: 0.3, 3: 0.28, 4: 0.25, 5: 0.25, 6: 0.3, 7: 0.35}[d]
        edges = [e for e in clear if rng.random() < p_edge]
        if not edges:
            edges = [rng.choice(clear)]
        labels = list(LABELS[:n])
        rng.shuffle(labels)
        return {"labels": labels, "pos": pts, "edges": edges, "difficulty": d,
                "edge_color": [0, 0, 0] if d <= 3 else ([70, 70, 70] if d <= 5 else [125, 125, 125]),
                "edge_width": 3 if d <= 5 else 2}

    def render(self, p: dict, path: str) -> dict:
        im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
        dr = ImageDraw.Draw(im)
        for i, j in p["edges"]:
            dr.line([tuple(p["pos"][i]), tuple(p["pos"][j])], fill=tuple(p["edge_color"]), width=p.get("edge_width", 3))
        f = font(18, bold=True)
        for (x, y), lab in zip(p["pos"], p["labels"]):
            dr.ellipse([x - NR, y - NR, x + NR, y + NR], fill=(198, 222, 255), outline=(30, 60, 140), width=2)
            dr.text((x, y), lab, font=f, fill=(10, 10, 40), anchor="mm")
        im.save(path, optimize=False)
        return {"size": [SIZE, SIZE]}

    @staticmethod
    def _nx(labels, edges):
        g = nx.Graph()
        g.add_nodes_from(labels)
        g.add_edges_from((labels[i], labels[j]) for i, j in edges)
        return g

    def questions(self, p: dict, meta: dict, rng: random.Random) -> list[QA]:
        labels = p["labels"]
        g = self._nx(labels, p["edges"])
        a, b = rng.sample(labels, 2)
        x = rng.choice(labels)
        out = [
            QA("connected", rng.choice(["Is there a path between node {a} and node {b}?",
                                        "Are nodes {a} and {b} connected (directly or indirectly)?"]).format(a=a, b=b),
               nx.has_path(g, a, b), "bool", ["graph_reasoning", "connectivity"], meta={"args": {"a": a, "b": b}}),
            QA("degree", rng.choice(["How many edges are connected to node {x}?",
                                     "What is the degree of node {x}?"]).format(x=x),
               g.degree[x], "int", ["graph_reasoning", "counting"], meta={"args": {"x": x}}),
            QA("n_edges", rng.choice(["How many edges are in the graph?", "Count the lines connecting nodes."]),
               g.number_of_edges(), "int", ["counting"], meta={"args": {}}),
            QA("n_components", "How many separate connected groups of nodes are there (isolated nodes count as a group)?",
               nx.number_connected_components(g), "int", ["graph_reasoning", "connectivity"], meta={"args": {}}),
        ]
        conn = [(u, v) for u in labels for v in labels if u < v and nx.has_path(g, u, v)
                and nx.shortest_path_length(g, u, v) >= 2]
        if conn:
            u, v = rng.choice(conn)
            out.append(QA("shortest_path", f"What is the minimum number of edges on a path from node {u} to node {v}?",
                          nx.shortest_path_length(g, u, v), "int", ["graph_reasoning", "multi_hop"],
                          meta={"args": {"a": u, "b": v}}))
        degs = sorted((g.degree[n] for n in labels), reverse=True)
        if len(degs) > 1 and degs[0] > degs[1]:
            top = max(labels, key=lambda n: g.degree[n])
            out.append(QA("max_degree", "Which node has the most edges?", top, "enum",
                          ["graph_reasoning", "comparison"], choices=sorted(labels), meta={"args": {}}))
        return out

    # ---------- pixel path ----------
    @staticmethod
    def drawable(p: dict, i: int, j: int) -> bool:
        """A pair can carry an edge only if its segment keeps clear of every other node (edges never pass through nodes)."""
        (ax, ay), (bx, by) = p["pos"][i], p["pos"][j]
        return all(_seg_point_dist(qx, qy, ax, ay, bx, by) > NR + 10
                   for k, (qx, qy) in enumerate(p["pos"]) if k not in (i, j))

    def read_adjacency(self, image_path: str, p: dict) -> dict[tuple[int, int], float]:
        """Fraction of 'ink' along every drawable node pair, measured from the PNG."""
        img = load_rgb(image_path)
        col = p["edge_color"]
        n = len(p["pos"])
        frac = {}
        for i in range(n):
            for j in range(i + 1, n):
                if not self.drawable(p, i, j):
                    continue
                (ax, ay), (bx, by) = p["pos"][i], p["pos"][j]
                hits = tot = 0
                for k in range(40):
                    t = (k + 0.5) / 40
                    x, y = ax + t * (bx - ax), ay + t * (by - ay)
                    if any(math.hypot(x - qx, y - qy) < NR + 4 for qx, qy in p["pos"]):
                        continue
                    tot += 1
                    yi, xi = int(round(y)), int(round(x))
                    rad = 1 if p.get("edge_width", 3) >= 3 else 2  # thin PIL lines can sit ~2px off the ideal segment
                    patch = img[max(yi - rad, 0):yi + rad + 1, max(xi - rad, 0):xi + rad + 1]
                    if (abs(patch - col).max(axis=2) < 60).any():
                        hits += 1
                frac[(i, j)] = hits / tot if tot else 0.0
        return frac

    def scene_ambiguity(self, image_path: str, p: dict, meta: dict) -> Optional[str]:
        frac = self.read_adjacency(image_path, p)
        edges = {tuple(e) for e in p["edges"]}
        for pair, f in frac.items():
            if pair not in edges and f >= 0.5:
                return f"non-edge {pair} looks {f:.0%} drawn"
        return None

    @staticmethod
    def _bfs_answer(qtype, labels, adj, args):
        idx = {l: i for i, l in enumerate(labels)}
        nb = {i: set() for i in range(len(labels))}
        for i, j in adj:
            nb[i].add(j)
            nb[j].add(i)

        def dist(s, t):
            seen, dq = {s: 0}, deque([s])
            while dq:
                u = dq.popleft()
                for v in nb[u]:
                    if v not in seen:
                        seen[v] = seen[u] + 1
                        dq.append(v)
            return seen.get(t)

        if qtype == "connected":
            return dist(idx[args["a"]], idx[args["b"]]) is not None
        if qtype == "shortest_path":
            return dist(idx[args["a"]], idx[args["b"]])
        if qtype == "degree":
            return len(nb[idx[args["x"]]])
        if qtype == "n_edges":
            return len(adj)
        if qtype == "max_degree":
            return labels[max(nb, key=lambda i: len(nb[i]))]
        if qtype == "n_components":
            seen, comps = set(), 0
            for s in nb:
                if s in seen:
                    continue
                comps += 1
                stack = [s]
                while stack:
                    u = stack.pop()
                    if u in seen:
                        continue
                    seen.add(u)
                    stack.extend(nb[u])
            return comps
        raise KeyError(qtype)

    def verify(self, image_path: str, p: dict, meta: dict, qa: QA) -> Verdict:
        frac = self.read_adjacency(image_path, p)
        adj = [pair for pair, f in frac.items() if f >= 0.9]
        if set(adj) != {tuple(e) for e in p["edges"]}:
            return Verdict(False, None, "pixel adjacency differs from scene graph")
        derived = self._bfs_answer(qa.qtype, p["labels"], adj, qa.meta["args"])
        return Verdict(answers_match(derived, qa.answer, qa.answer_type, 0), derived,
                       f"{len(adj)} edges re-read from pixels")
