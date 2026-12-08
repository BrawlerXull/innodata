"""Direct tests for each verifier check and ambiguity guard.

Each guard below once had no test that would fail if it were broken: scripts/mutate.py found these gaps by
seeding single-line defects. Now every guard has a test that fails when it is removed or weakened.
"""
import json
import random
import shutil
from collections import Counter

import pytest

from vtf.generators import QA, REGISTRY
from vtf.generators.base import answers_match
from vtf.util import read_jsonl


def test_answers_match_numeric_and_time_are_strict():
    assert answers_match(7, 7.0, "int", 0)
    assert not answers_match(7, 8, "int", 0)
    assert not answers_match(30.0, 31.0, "float", 0.5)
    assert answers_match("3:07", "3:07", "time", 0)
    assert answers_match("12:59", "1:01", "time", 2)  # circular: 2 minutes apart across 1 o'clock
    assert not answers_match("3:07", "4:07", "time", 2)
    assert not answers_match("3:07", "3:12", "time", 2)


def _scene(name, level, seed=0):
    """First scene from `seed` upwards that the generator can lay out (some seeds are rejected at sampling)."""
    gen = REGISTRY[name]
    for s in range(seed, seed + 50):
        rng = random.Random(s)
        try:
            return gen, gen.sample(rng, level), rng
        except ValueError:
            continue
    raise AssertionError("no scene")


def test_bar_length_mismatch_is_detected(tmp_path):
    gen, p, rng = _scene("bar_chart", 3)
    path = str(tmp_path / "b.png")
    meta = gen.render(p, path)
    qa = gen.questions(p, meta, rng)[0]
    assert gen.verify(path, p, meta, qa).detail.startswith("max bar err")
    p2 = dict(p, values=[v * 0.7 for v in p["values"]])  # stored values no longer match the drawn bars
    v = gen.verify(path, p2, meta, qa)
    assert not v.ok and "bar length mismatch" in v.detail


def test_table_overflow_rejects_the_task(tmp_path):
    gen, p, rng = _scene("table", 3)
    path = str(tmp_path / "t.png")
    meta = gen.render(p, path)
    qa = gen.questions(p, meta, rng)[0]
    assert gen.verify(path, p, meta, qa).ok
    v = gen.verify(path, p, dict(meta, overflow_cells=1), qa)
    assert not v.ok and "overflow" in v.detail


def test_crowd_recount_catches_a_missing_object(tmp_path):
    gen, p, rng = _scene("crowd", 4)
    path = str(tmp_path / "c.png")
    meta = gen.render(p, path)
    qa = next(q for q in gen.questions(p, meta, rng) if q.qtype == "count_color")
    assert gen.verify(path, p, meta, qa).ok
    # one more object in the scene record than in the picture: the recount must flag it, even though the
    # colour count asked about may still come out right
    p2 = dict(p, objects=p["objects"] + [dict(p["objects"][0], color="__none__")])
    v = gen.verify(path, p2, meta, qa)
    assert not v.ok and "recounted" in v.detail


def test_hour_question_near_the_next_hour_is_rejected():
    gen = REGISTRY["clock"]
    p = {"hour": 4, "minute": 57, "difficulty": 2}
    qa = QA("hour", "", 4, "int", [])
    assert gen.ambiguity(p, {}, qa)
    assert not gen.ambiguity(dict(p, minute=40), {}, qa)


def test_zero_count_question_is_rejected():
    gen = REGISTRY["crowd"]
    assert gen.ambiguity({}, {}, QA("count_color", "", 0, "int", []))
    assert not gen.ambiguity({}, {}, QA("count_color", "", 3, "int", []))


def _shape(color, shape, x, area):
    return {"color": color, "shape": shape, "x": x, "area": area}


def test_largest_shape_must_be_clearly_largest(monkeypatch):
    gen = REGISTRY["shapes"]
    objs = [_shape("red", "circle", 100, 1000), _shape("blue", "square", 300, 900)]
    monkeypatch.setattr(gen, "_objs", lambda p: objs)
    qa = QA("largest_color", "", "red", "enum", [], meta={"args": {}})
    assert gen.ambiguity({}, {}, qa)  # 1000 vs 900: only 11% bigger
    objs[1]["area"] = 700
    assert not gen.ambiguity({}, {}, qa)


def test_left_of_needs_horizontal_separation(monkeypatch):
    gen = REGISTRY["shapes"]
    objs = [_shape("red", "circle", 100, 500), _shape("blue", "square", 110, 500)]
    monkeypatch.setattr(gen, "_objs", lambda p: objs)
    qa = QA("left_of", "", True, "bool", [], meta={"args": {"c1": "red", "s1": "circle", "c2": "blue", "s2": "square"}})
    assert gen.ambiguity({}, {}, qa)
    objs[1]["x"] = 300
    assert not gen.ambiguity({}, {}, qa)


def test_table_ties_are_rejected():
    gen = REGISTRY["table"]
    p = {"rows": ["A", "B", "C"], "columns": ["x", "y"], "data": [[1, 9], [5, 5], [2, 1]]}
    assert gen.ambiguity(p, {}, QA("argmax_sum", "", "A", "enum", [], meta={"args": {"c1": "x", "c2": "y"}}))
    p["data"][1] = [5, 6]
    assert not gen.ambiguity(p, {}, QA("argmax_sum", "", "B", "enum", [], meta={"args": {"c1": "x", "c2": "y"}}))
    assert gen.ambiguity({"rows": ["A", "B"], "columns": ["x"], "data": [[3], [3]]}, {},
                         QA("argmax", "", "A", "enum", [], meta={"args": {"col": "x"}}))


def test_phantom_edge_is_rejected(tmp_path):
    gen = REGISTRY["graph"]
    # the drawn edge D-E runs straight past A and C, so the pair A-C (not an edge) looks drawn
    p = {"difficulty": 1, "edge_color": [0, 0, 0], "edge_width": 3, "edges": [[2, 3]],
         "labels": ["A", "C", "D", "E"], "pos": [[170.0, 250.0], [330.0, 250.0], [40.0, 250.0], [460.0, 250.0]]}
    path = str(tmp_path / "g.png")
    gen.render(p, path)
    assert gen.scene_ambiguity(path, p, {})
    p2 = dict(p, pos=[[170.0, 250.0], [330.0, 250.0], [40.0, 420.0], [460.0, 420.0]])
    gen.render(p2, path)
    assert gen.scene_ambiguity(path, p2, {}) is None


def test_random_baseline_does_not_peek(tmp_path):
    from vtf.models import make_model

    m = make_model("random")
    hits = 0
    for i in range(60):
        task = {"id": f"t{i}", "answer_type": "enum", "answer": "Z", "choices": ["W", "X", "Y", "Z"]}
        hits += json.loads(m.answer(None, "", task))["answer"] == "Z"
    assert hits < 30  # ~15 expected by chance; peeking would give 60


def test_blind_control_never_sends_the_image():
    from vtf.models import BLIND_NOTE, Blind, Model

    seen = []

    class Spy(Model):
        name = "spy"

        def answer(self, image_path, prompt, task):
            seen.append((image_path, prompt))
            return "{}"

    b = Blind(Spy())
    b.answer("/some/image.png", "Q?", {})
    assert seen == [(None, "Q?" + BLIND_NOTE)]
    assert b.key == "spy-blind"


def test_factory_skips_duplicate_images(tmp_path):
    from vtf.factory import make_task

    gen = REGISTRY["clock"]
    first = make_task(gen, 0, 1, 7, tmp_path, Counter(), Counter(), [])
    rejected = []
    again = make_task(gen, 0, 1, 7, tmp_path, Counter(), Counter(), rejected, seen_images={first["image_sha256"]})
    assert any(r["stage"] == "duplicate" for r in rejected)
    assert again is None or again["image_sha256"] != first["image_sha256"]


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    from vtf.factory import generate

    out = tmp_path_factory.mktemp("small")
    generate(str(out), 14, seed=5, generators=["bar_chart", "table"], quiet=True)
    return out


def test_validate_detects_a_changed_image(small, tmp_path):
    from vtf.validate import validate

    d = tmp_path / "copy"
    shutil.copytree(small, d)
    t = read_jsonl(d / "tasks.jsonl")[0]
    other = read_jsonl(d / "tasks.jsonl")[1]
    shutil.copy(d / other["image"], d / t["image"])
    rep = validate(str(d), 2)
    assert t["id"] in rep["image_hash_mismatches"]


def test_public_tasks_hide_answers(small):
    pub = read_jsonl(small / "public_tasks.jsonl")
    full = read_jsonl(small / "tasks.jsonl")
    assert [p["id"] for p in pub] == [t["id"] for t in full]
    for p in pub:
        assert not {"answer", "params", "render_meta", "verification", "qa_meta"} & set(p)
        assert {"id", "image", "question", "answer_type"} <= set(p)


def test_max_calls_caps_new_model_calls(small):
    from vtf.evaluate import run_eval
    from vtf.models import Model

    calls = []

    class Counting(Model):
        name = "counting"

        def answer(self, image_path, prompt, task):
            calls.append(task["id"])
            return json.dumps({"answer": task["answer"]})

    run_eval(str(small), Counting(), max_calls=3, workers=1)
    assert len(calls) == 3
    run_eval(str(small), Counting(), max_calls=2, workers=1)  # the first 3 are cached now: 2 more new calls
    assert len(calls) == 5


def test_rescore_regrades_stored_replies(small):
    from vtf.evaluate import rescore, run_eval
    from vtf.models import make_model

    run_eval(str(small), make_model("oracle"), workers=1)
    f = small / "results" / "oracle.jsonl"
    rows = read_jsonl(f)
    rows[0]["correct"] = False  # pretend an old grader got this one wrong
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    assert rescore(str(small))["oracle"] == 1
    assert all(r["correct"] for r in read_jsonl(f))


def test_diagnose_attributes_failure_modes():
    from vtf.diagnose import classify, poisson_binomial_tail

    clock = {"generator": "clock", "qtype": "read_time", "answer_type": "time", "tolerance": 0,
             "params": {"hour": 3, "minute": 57, "mirrored": False}}
    assert classify(clock, {"pred": "11:19"}) == "hands_swapped"  # minute hand at :57 read as hour 11, hour hand as :19
    assert classify(clock, {"pred": "4:57"}) == "wrong_hour"
    assert classify(clock, {"pred": "3:40"}) == "wrong_minutes"
    mirror = dict(clock, qtype="mirror_time", params={"hour": 2, "minute": 24, "mirrored": True})
    assert classify(mirror, {"pred": "9:36"}) == "mirror_not_undone"
    count = {"generator": "crowd", "qtype": "total", "answer_type": "int", "answer": 10, "params": {}}
    assert classify(count, {"pred": 11.0}) == "off_by_one_over"
    assert classify(count, {"pred": 7.0}) == "undercount"
    assert classify(count, {"pred": None}) == "no_answer"
    bars = {"generator": "bar_chart", "qtype": "argmax", "answer_type": "enum", "answer": "A",
            "params": {"values": [90, 80, 10], "categories": ["A", "B", "C"]}}
    assert classify(bars, {"pred": "B"}) == "runner_up"
    assert classify(bars, {"pred": "C"}) == "wrong_item"
    assert poisson_binomial_tail([0.5, 0.5], 2) == pytest.approx(0.25)
    assert poisson_binomial_tail([1.0, 1.0, 1.0], 3) == pytest.approx(1.0)


def test_wire_crossings_must_not_bunch():
    import numpy as np

    from vtf.generators.wires import XL, XR, H, Wires

    ys = [H / 3, 2 * H / 3, H / 2]
    cx = (XL + XR) / 2

    def poly(pts, n=600):
        pts = np.array(pts, dtype=float)
        seg = np.linspace(0, len(pts) - 1, n)
        i = np.minimum(seg.astype(int), len(pts) - 2)
        f = (seg - i)[:, None]
        return pts[i] * (1 - f) + pts[i + 1] * f

    straight = poly([(XL, H / 2), (XR, H / 2)])
    steep = poly([(XL, H / 3), (cx - 40, H / 3), (cx + 40, 2 * H / 3), (XR, 2 * H / 3)])  # crosses at x = cx
    reason, pts = Wires._conflict(steep, 0, 1, [(straight, 2, 2)], ys, [np.array([cx + 150, H / 2])])
    assert reason is None and len(pts) == 1
    reason, _ = Wires._conflict(steep, 0, 1, [(straight, 2, 2)], ys, [np.array([cx + 10, H / 2])])
    assert reason == "crossings bunched together"


def test_crowd_detector_recovers_colour_and_kind(tmp_path):
    gen, p, _ = _scene("crowd", 7, seed=3)
    path = str(tmp_path / "c.png")
    gen.render(p, path)
    found = sorted((o["color"], o["kind"]) for o in gen.detect(path))
    assert found == sorted((o["color"], o["kind"]) for o in p["objects"])
    assert len({k for _, k in found}) == 3  # dots, squares and stars all present


def test_shapes_detector_recovers_colour_and_shape(tmp_path):
    gen, p, _ = _scene("shapes", 7, seed=3)
    path = str(tmp_path / "s.png")
    gen.render(p, path)
    found = sorted((o["color"], o["shape"]) for o in gen.detect(path))
    assert found == sorted((o["color"], o["shape"]) for o in gen._objs(p))
    assert len({s for _, s in found}) == 3


def test_graph_reads_its_edges_from_pixels(tmp_path):
    gen, p, rng = _scene("graph", 6, seed=3)
    path = str(tmp_path / "g.png")
    meta = gen.render(p, path)
    assert all(gen.verify(path, p, meta, qa).ok for qa in gen.questions(p, meta, rng) if not gen.ambiguity(p, meta, qa))
    frac = gen.read_adjacency(path, p)
    assert {pair for pair, f in frac.items() if f >= 0.9} == {tuple(sorted(e)) for e in p["edges"]}
    assert any(f < 0.9 for f in frac.values())


def test_wire_verifier_rejects_a_wrong_terminal(tmp_path):
    gen, p, rng = _scene("wires", 3, seed=2)
    path = str(tmp_path / "w.png")
    meta = gen.render(p, path)
    qa = next(q for q in gen.questions(p, meta, rng) if q.qtype == "trace")
    assert gen.verify(path, p, meta, qa).ok
    qa.answer = next(c for c in qa.choices if c != qa.answer)
    assert not gen.verify(path, p, meta, qa).ok
