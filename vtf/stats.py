"""Small-sample statistics for accuracy: Wilson intervals and an exact paired (McNemar) test."""
from __future__ import annotations

import math

# question families: weak-spot probes vs. the original "standard" question types
FAMILIES = {
    "dense counting": lambda t: t["generator"] == "crowd",
    "line tracing": lambda t: t["generator"] == "wires",
    "mirror reasoning": lambda t: t["qtype"].startswith("mirror_"),
    "misleading axis": lambda t: t["qtype"] == "ratio",
    "multi-step": lambda t: t["qtype"] in ("above_average", "same_color_as_largest", "argmax_sum", "shortest_path"),
}


def primary_model(rows: list[dict]) -> str | None:
    """The model that answered a run: the one present in the most rows. Claude Code sometimes also reports a
    small background model on a call, so neither the first nor the alphabetically-first entry can be trusted."""
    from collections import Counter

    c = Counter(m for r in rows for m in set((r.get("meta") or {}).get("models") or []))
    return c.most_common(1)[0][0] if c else None


def display_name(key: str, rows: list[dict]) -> str:
    """Human name for a results key, using the model the run actually reported (e.g. claude-opus-5-5)."""
    m = primary_model(rows)
    return f"{m} ({key})" if m else key


def fisher_exact(k1: int, n1: int, k2: int, n2: int) -> float:
    """Two-sided Fisher exact p-value for two independent proportions k1/n1 vs k2/n2."""
    from math import comb

    K, N = k1 + k2, n1 + n2

    def p(a):
        return comb(n1, a) * comb(n2, K - a) / comb(N, K)

    obs = p(k1)
    lo, hi = max(0, K - n2), min(n1, K)
    return min(1.0, sum(p(a) for a in range(lo, hi + 1) if p(a) <= obs * (1 + 1e-9)))


def family(t: dict) -> str:
    for name, pred in FAMILIES.items():
        if pred(t):
            return name
    return "standard"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for k successes out of n (well-behaved near 0% and 100%)."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def fmt_acc(k: int, n: int) -> str:
    if n == 0:
        return "-"
    lo, hi = wilson(k, n)
    return f"{k / n:.0%} [{lo:.0%}–{hi:.0%}] (n={n})"


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact p-value for paired disagreements: b = A right/B wrong, c = A wrong/B right."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * tail)
