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
