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
