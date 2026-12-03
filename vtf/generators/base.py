"""Generator plugin interface.

Every generator follows the same contract so the factory can treat them uniformly:

1. ``sample(rng, difficulty)``  -> JSON-serialisable scene parameters (the ground truth).
2. ``render(params, path)``     -> writes a PNG, returns ``render_meta`` (pixel calibration etc.).
3. ``questions(params, meta, rng)`` -> candidate question/answer pairs computed from params.
4. ``ambiguity(params, meta, qa)``  -> a reason string if a human could not answer unambiguously.
5. ``verify(image_path, params, meta, qa)`` -> re-derives the answer from the *rendered pixels*
   (or rendered structure) through a code path independent of (3).  The task is kept only
   when both paths agree.
"""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class QA:
    qtype: str
    question: str
    answer: Any
    answer_type: str  # int | float | enum | bool | time
    skills: list[str]
    tolerance: float = 0.0
    choices: Optional[list[str]] = None
    meta: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Verdict:
    ok: bool
    derived: Any = None
    detail: str = ""


class Generator:
    name: str = "base"
    verification: str = "none"  # short description of the independent verification path
    skills: list[str] = []
    # question types that stay hard as the scene gets busier; levels >= 6 only ask these
    hard_qtypes: set[str] = set()
    # knob overrides for controlled experiments (vtf sweep); generators read the ones they support
    overrides: dict = {}

    def with_overrides(self, **kw) -> "Generator":
        import copy

        g = copy.copy(self)
        g.overrides = {**self.overrides, **kw}
        return g

    def sample(self, rng: random.Random, difficulty: int) -> dict:
        raise NotImplementedError

    def render(self, params: dict, path: str) -> dict:
        raise NotImplementedError

    def questions(self, params: dict, meta: dict, rng: random.Random) -> list[QA]:
        raise NotImplementedError

    def ambiguity(self, params: dict, meta: dict, qa: QA) -> Optional[str]:
        return None

    def scene_ambiguity(self, image_path: str, params: dict, meta: dict) -> Optional[str]:
        """Whole-scene problems (e.g. an edge that visually looks like it exists but doesn't)."""
        return None

    def verify(self, image_path: str, params: dict, meta: dict, qa: QA) -> Verdict:
        raise NotImplementedError


def answers_match(a: Any, b: Any, answer_type: str, tolerance: float) -> bool:
    """Compare a verifier-derived answer with the stored ground truth."""
    if answer_type in ("int", "float"):
        return abs(float(a) - float(b)) <= tolerance + 1e-9
    if answer_type == "time":
        from vtf.grading import time_to_minutes

        da = abs(time_to_minutes(str(a)) - time_to_minutes(str(b))) % 720
        return min(da, 720 - da) <= tolerance
    return a == b
