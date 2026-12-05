import json
import random

import pytest

from vtf.factory import generate
from vtf.generators import QA, REGISTRY
from vtf.grading import grade
from vtf.util import read_jsonl


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    out = tmp_path_factory.mktemp("ds")
    generate(str(out), 70, seed=123, quiet=True)
    return out


def test_generation_is_byte_deterministic(dataset, tmp_path):
    generate(str(tmp_path), 70, seed=123, quiet=True)
    a = json.loads((dataset / "manifest.json").read_text())
    b = json.loads((tmp_path / "manifest.json").read_text())
    assert a["tasks_sha256"] == b["tasks_sha256"]
    assert a["images"] == b["images"]


def test_different_seed_gives_different_data(dataset, tmp_path):
    generate(str(tmp_path), 70, seed=124, quiet=True)
    a = json.loads((dataset / "manifest.json").read_text())
    b = json.loads((tmp_path / "manifest.json").read_text())
    assert set(a["images"].values()).isdisjoint(b["images"].values())


def test_every_task_reverifies_from_pixels(dataset):
    for t in read_jsonl(dataset / "tasks.jsonl"):
        gen = REGISTRY[t["generator"]]
        qa = QA(t["qtype"], t["question"], t["answer"], t["answer_type"], t["skills"], t["tolerance"],
                t["choices"], t["qa_meta"])
        assert gen.verify(str(dataset / t["image"]), t["params"], t["render_meta"], qa).ok, t["id"]


def test_no_duplicate_images(dataset):
    tasks = read_jsonl(dataset / "tasks.jsonl")
    assert len({t["image_sha256"] for t in tasks}) == len(tasks)


def test_oracle_answers_grade_correct(dataset):
    for t in read_jsonl(dataset / "tasks.jsonl"):
        assert grade(t, json.dumps({"answer": t["answer"]}))[0], t["id"]


@pytest.mark.parametrize("level", [3, 7])
@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_verifier_catches_wrong_answers(name, level, tmp_path):
    """Corrupt the stored answer: the independent pixel path must disagree."""
    gen = REGISTRY[name]
    caught = checked = 0
    for s in range(15):
        rng = random.Random(s)
        try:
            p = gen.sample(rng, level)
        except ValueError:
            continue
        path = str(tmp_path / f"{s}.png")
        meta = gen.render(p, path)
        for qa in gen.questions(p, meta, rng):
            if gen.ambiguity(p, meta, qa) or not gen.verify(path, p, meta, qa).ok:
                continue
            if qa.answer_type == "bool":
                qa.answer = not qa.answer
            elif qa.answer_type in ("int", "float"):
                qa.answer = qa.answer + max(3, 3 * qa.tolerance)
            elif qa.answer_type == "time":
                h, m = map(int, qa.answer.split(":"))
                qa.answer = f"{h % 12 + 1}:{m:02d}"
            elif qa.answer_type == "enum":
                others = [c for c in (qa.choices or []) if c != qa.answer]
                if not others:
                    continue
                qa.answer = others[0]
            checked += 1
            caught += not gen.verify(path, p, meta, qa).ok
    assert checked > 0 and caught == checked


def test_bar_chart_rejects_indistinguishable_bars():
    gen = REGISTRY["bar_chart"]
    p = {"values": [100, 99, 20], "categories": ["A", "B", "C"]}
    meta = {"px_per_unit": 1.0}
    qa = QA("argmax", "", "A", "enum", [], meta={"args": {}})
    assert gen.ambiguity(p, meta, qa)


def test_clock_rejects_overlapping_hands():
    gen = REGISTRY["clock"]
    p = {"hour": 12, "minute": 1, "difficulty": 3}
    assert gen.ambiguity(p, {}, QA("read_time", "", "12:01", "time", []))


def test_clock_rejects_hand_swappable_times():
    """9:24 and 4:47 put the hands in the same two places; with near-equal hands that is unanswerable."""
    gen = REGISTRY["clock"]
    assert gen.ambiguity({"hour": 9, "minute": 24, "difficulty": 7}, {}, QA("read_time", "", "9:24", "time", []))
    assert not gen.ambiguity({"hour": 9, "minute": 24, "difficulty": 3}, {}, QA("read_time", "", "9:24", "time", []))


def test_export_samples_is_self_contained(dataset, tmp_path):
    from vtf.export import export_samples
    from vtf.util import sha256_file

    out = export_samples(str(dataset), str(tmp_path / "samples"), per_cell=1)
    tasks = read_jsonl(out / "tasks.jsonl")
    assert tasks and all(sha256_file(out / t["image"]) == t["image_sha256"] for t in tasks)
    assert {(t["generator"], t["difficulty"]) for t in tasks} == \
        {(t["generator"], t["difficulty"]) for t in read_jsonl(dataset / "tasks.jsonl")}


def test_wires_reject_bunched_and_kissing_crossings():
    """Regression: scenes where both Claude models mis-traced had junction clusters / near-tangent touches."""
    import numpy as np

    from vtf.generators.wires import XL, XR, H, Wires

    ys = [H / 3, 2 * H / 3]
    straight = np.stack([np.linspace(XL, XR, 400), np.full(400, H / 2)], axis=1)
    # a wire that dips down and just touches the straight one, then turns back up ("kiss")
    xs = np.linspace(XL, XR, 400)
    kiss = np.stack([xs, H / 2 - 4 - 120 * ((xs - (XL + XR) / 2) / ((XR - XL) / 2)) ** 2], axis=1)
    reason, _ = Wires._conflict(kiss, 0, 0, [(straight, 1, 1)], ys + [H / 2], [])
    assert reason is not None


def test_audit_page_and_summary(dataset, tmp_path):
    from vtf.audit import build_audit, summarize_audit

    page = build_audit(str(dataset), n=10, seed=1)
    text = page.read_text()
    assert text.count("class=\"acard\"") == 10 and "{" not in text.split("<script>")[0].split("<style>")[0]
    f = tmp_path / "audit.json"
    f.write_text(json.dumps({"seed": 1, "n": 3, "marks": {"a": {"v": "correct"}, "b": {"v": "wrong", "note": "x"}, "c": {}}}))
    s = summarize_audit(str(f))
    assert s["audited"] == 2 and s["wrong"] == 1 and "b" in s["flagged"]


def test_sweep_overrides_and_forced_qtype(tmp_path):
    from vtf.sweep import run_sweep

    s = run_sweep(str(tmp_path / "crowd"), "crowd", "n", [15, 60], n_per=3, models=[("oracle", None)])
    for p, n in zip(s["points"], (15, 60)):
        tasks = read_jsonl(tmp_path / "crowd" / f"n={n}" / "tasks.jsonl")
        assert tasks and all(len(t["params"]["objects"]) == n for t in tasks)
        assert p["models"]["oracle"]["accuracy"] == 1.0
    s = run_sweep(str(tmp_path / "bar"), "bar_chart", "truncated", [False, True], n_per=3, qtypes=["ratio"],
                  fixed={"high_band": True})
    for v in (False, True):
        tasks = read_jsonl(tmp_path / "bar" / f"truncated={v}" / "tasks.jsonl")
        assert tasks and all(t["qtype"] == "ratio" for t in tasks)
        assert all((t["params"]["axis_min"] > 0) == v for t in tasks)
    assert (tmp_path / "bar" / "sweep.png").exists()


def test_overrides_do_not_leak_into_registry():
    from vtf.generators import REGISTRY

    g = REGISTRY["crowd"].with_overrides(n=99)
    assert g.overrides == {"n": 99} and REGISTRY["crowd"].overrides == {}


def test_boundary_search_brackets_a_synthetic_threshold(tmp_path, monkeypatch):
    """Bisection logic on a fake model whose accuracy is 1.0 below n=70 and 0.0 above."""
    import vtf.sweep as sw

    def fake_eval_point(out_p, base, param, v, *a, **k):
        acc = 1.0 if v < 70 else 0.0
        return {"value": v, "models": {"fake": {"accuracy": acc, "ci95": [acc, acc], "n": 10, "name": "fake",
                                                "label": str(acc)}}}

    monkeypatch.setattr(sw, "eval_point", fake_eval_point)
    r = sw.find_boundary(str(tmp_path), "crowd", "n", 10, 40, ("oracle", None), tol=5, max_value=300)
    assert r["status"] == "bracketed" and r["last_at_or_above"] < 70 <= r["first_below"]
    assert r["first_below"] - r["last_at_or_above"] <= 5


def test_wire_count_override_and_limit():
    import random

    from vtf.generators import REGISTRY
    from vtf.generators.wires import MAX_WIRES

    g = REGISTRY["wires"]
    p = g.with_overrides(n=3).sample(random.Random(0), 7)
    assert len(p["wires"]) == 3
    with pytest.raises(ValueError):
        g.with_overrides(n=MAX_WIRES + 1).sample(random.Random(0), 7)


def test_audit_summary_rejects_bad_file(tmp_path):
    from vtf.audit import summarize_audit

    f = tmp_path / "not_audit.json"
    f.write_text("hello")
    with pytest.raises(SystemExit, match="not an audit.json"):
        summarize_audit(str(f))


def test_square_questions_say_tilted_squares_count():
    """Regression: models skipped rotated squares as 'diamonds' (square questions 59% vs 78%, errors 31 under / 3 over)."""
    import random

    from vtf.generators import REGISTRY

    for name in ("crowd", "shapes"):
        g = REGISTRY[name]
        seen = 0
        for s in range(40):
            rng = random.Random(s)
            p = g.sample(rng, 6)
            for qa in g.questions(p, {}, rng):
                if "square" in qa.question and qa.qtype not in ("left_of",):
                    seen += 1
                    assert "including tilted ones" in qa.question, qa.question
        assert seen > 0


def test_docs_generation_replaces_only_marked_sections(dataset, tmp_path):
    from vtf.docsgen import update_docs
    from vtf.evaluate import run_eval
    from vtf.models import make_model

    run_eval(str(dataset), make_model("random"), workers=2)  # baselines are excluded from model tables
    doc = tmp_path / "DOC.md"
    doc.write_text("intro\n<!-- BEGIN:results-families -->\nstale\n<!-- END:results-families -->\noutro\n")
    update_docs(str(dataset), files=(str(doc),))
    text = doc.read_text()
    assert "stale" not in text and text.startswith("intro\n") and text.endswith("outro\n")
    assert "| Question family |" in text


def test_crowd_calls_filled_circles_circles_not_dots():
    """Regression: 'dots' was read by one model as any small mark (answered 8 for 1 orange dot)."""
    import random

    from vtf.generators import REGISTRY

    g = REGISTRY["crowd"]
    qs = [qa.question for s in range(30) for qa in g.questions(g.sample(random.Random(s), 6), {}, random.Random(s))]
    assert not any(" dots" in q for q in qs) and any("circles" in q for q in qs)


def test_find_suspects_flags_tasks_several_models_miss(tmp_path):
    from vtf.audit import find_suspects
    from vtf.util import write_jsonl

    (tmp_path / "results").mkdir()
    write_jsonl(tmp_path / "results" / "claude-code.jsonl",
                [{"id": "a", "correct": False, "pred": 1}, {"id": "b", "correct": True, "pred": 2}])
    write_jsonl(tmp_path / "results" / "claude-code-haiku.jsonl",
                [{"id": "a", "correct": False, "pred": 3}, {"id": "b", "correct": False, "pred": 5}])
    write_jsonl(tmp_path / "results" / "random.jsonl", [{"id": "b", "correct": False, "pred": 9}])  # baseline ignored
    sus = find_suspects(tmp_path)
    assert [s["id"] for s in sus] == ["a"] and sus[0]["distinct_wrong_answers"] == 2


def test_errored_calls_are_excluded_from_accuracy(tmp_path):
    """A rate-limited call is not an answer: it must not count as wrong anywhere."""
    from vtf.docsgen import load_results
    from vtf.evaluate import summarize
    from vtf.util import read_results, write_jsonl

    rows = [{"id": "a", "generator": "crowd", "difficulty": 1, "correct": True, "error": None, "pred": 1, "meta": {}},
            {"id": "b", "generator": "crowd", "difficulty": 1, "correct": False, "error": "RuntimeError: 429", "pred": None, "meta": {}}]
    (tmp_path / "results").mkdir()
    write_jsonl(tmp_path / "results" / "claude-code.jsonl", rows)
    assert [r["id"] for r in read_results(tmp_path / "results" / "claude-code.jsonl")] == ["a"]
    assert load_results(tmp_path)["claude-code"] == [rows[0]]
    s = summarize(rows, "claude-code")
    assert s["n"] == 1 and s["errors"] == 1 and s["accuracy"].startswith("100%")


def test_shapes_clutter_is_grey_and_questions_say_to_ignore_it():
    """Regression: a 4-px red clutter speck read as a red shape ('1 other red shape' for an expected 0).

    Clutter must never share a colour with a real shape, and every question on a cluttered scene must say to ignore it.
    """
    from vtf.generators.shapes import CLUTTER, COLORS, SPECK_NOTE

    g = REGISTRY["shapes"]
    assert not {tuple(c) for c in CLUTTER} & {tuple(c) for c in COLORS.values()}
    assert all(len(set(c)) == 1 for c in CLUTTER)  # neutral grey: r == g == b
    cluttered = 0
    for s in range(20):
        rng = random.Random(s)
        p = g.sample(rng, 7)
        assert p["clutter"], "level 7 scenes have clutter"
        assert all(tuple(c["rgb"]) in {tuple(x) for x in CLUTTER} for c in p["clutter"])
        for qa in g.questions(p, {}, rng):
            assert qa.question.startswith(SPECK_NOTE), qa.question
            cluttered += 1
    assert cluttered > 0
