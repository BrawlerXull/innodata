import pytest

from vtf.stats import family, mcnemar_exact, wilson


def test_wilson_known_values():
    lo, hi = wilson(8, 10)
    assert lo == pytest.approx(0.490, abs=1e-3) and hi == pytest.approx(0.943, abs=1e-3)


def test_wilson_edges_stay_in_range():
    assert wilson(0, 10)[0] == 0.0 and wilson(0, 10)[1] > 0.2
    assert wilson(10, 10)[1] == 1.0 and wilson(10, 10)[0] < 0.8


def test_mcnemar_exact():
    assert mcnemar_exact(0, 6) == pytest.approx(2 / 64)
    assert mcnemar_exact(3, 3) == 1.0
    assert mcnemar_exact(0, 0) == 1.0


def test_family_routing():
    assert family({"generator": "crowd", "qtype": "total"}) == "dense counting"
    assert family({"generator": "clock", "qtype": "mirror_time"}) == "mirror reasoning"
    assert family({"generator": "bar_chart", "qtype": "argmax"}) == "standard"


def test_fisher_exact_known_value():
    from vtf.stats import fisher_exact

    # 20/20 vs 17/20 -> two-sided p = 0.2308 (R: fisher.test(matrix(c(20,0,17,3),2)))
    assert fisher_exact(20, 20, 17, 20) == pytest.approx(0.2308, abs=1e-3)
    assert fisher_exact(5, 10, 5, 10) == pytest.approx(1.0)


def test_primary_model_ignores_occasional_background_model():
    from vtf.stats import display_name, primary_model

    rows = [{"meta": {"models": ["claude-opus-5-5"]}}] * 5 + [{"meta": {"models": ["claude-haiku-5-5", "claude-opus-5-5"]}}]
    assert primary_model(rows) == "claude-opus-5-5"
    assert display_name("claude-code", rows).startswith("claude-opus-5-5")
