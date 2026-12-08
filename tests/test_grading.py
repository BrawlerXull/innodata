import pytest

from vtf.grading import extract_answer, grade


def T(answer, at, tol=0.0, choices=None):
    return {"answer": answer, "answer_type": at, "tolerance": tol, "choices": choices}


@pytest.mark.parametrize("raw,expected", [
    ('{"answer": 5}', 5),
    ('```json\n{"answer": "Kiwi"}\n```', "Kiwi"),
    ('I think... {"answer": true}', True),
    ("Seven", "Seven"),
])
def test_extract(raw, expected):
    assert extract_answer(raw) == expected


@pytest.mark.parametrize("task,raw,ok", [
    (T(7, "int"), '{"answer": 7}', True),
    (T(7, "int"), '{"answer": "7 shapes"}', True),
    (T(7, "int"), '{"answer": 8}', False),
    (T(120.0, "float", 5.0), '{"answer": 124}', True),
    (T(120.0, "float", 5.0), '{"answer": 126}', False),
    (T(True, "bool"), '{"answer": "Yes"}', True),
    (T(False, "bool"), '{"answer": true}', False),
    (T("3:07", "time"), '{"answer": "03:07 PM"}', True),
    (T("12:00", "time"), '{"answer": "0:00"}', True),
    (T("3:07", "time", 1), '{"answer": "3:08"}', True),
    (T("3:07", "time"), '{"answer": "3:08"}', False),
    (T("11:58", "time", 4), '{"answer": "12:02"}', True),  # 4 minutes apart across 12 o'clock
    (T(False, "bool"), '{"answer": "No, it is not"}', True),
    (T(True, "bool"), '{"answer": "No, it is not"}', False),
    (T("Kiwi", "enum", choices=["Kiwi", "Mango"]), '{"answer": "kiwi."}', True),
    (T("Kiwi", "enum", choices=["Kiwi", "Mango"]), '{"answer": "The Kiwi bar"}', True),
    (T("Kiwi", "enum", choices=["Kiwi", "Mango"]), '{"answer": "Kiwi or Mango"}', False),
    (T(3, "int"), None, False),
])
def test_grade(task, raw, ok):
    assert grade(task, raw)[0] is ok


@pytest.mark.parametrize("raw,expected", [
    ('{"answer": I}', "I"),
    ("{'answer': 'Kiwi'}", "Kiwi"),
    ('{"answer": 3:45}', "3:45"),
])
def test_extract_malformed_json(raw, expected):
    assert extract_answer(raw) == expected


def test_prompt_styles_and_reasoned_reply_grading():
    from vtf.grading import build_prompt
    from vtf.models import make_model, parse_model_spec

    task = {"question": "How many dots?", "answer_type": "int", "answer": 7, "tolerance": 0}
    assert "nothing else" in build_prompt(task) and "running tally" in build_prompt(task, "reason")
    reply = 'Left strip: 3. Middle: 2. Right: 2. Total 7.\n{"answer": 7}'
    assert grade(task, reply)[0]
    # a reasoned reply can quote an early guess: the final answer is the last one
    assert grade(task, 'First guess {"answer": 5}, but recounting each strip gives {"answer": 7}')[0]
    assert parse_model_spec("claude-code:haiku+reason") == ("claude-code", "haiku", "reason")
    assert parse_model_spec("oracle") == ("oracle", None, "direct")
    assert make_model("oracle", None, None, "reason").key == "oracle-reason"
    assert make_model("oracle").key == "oracle"
