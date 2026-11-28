import json

from backend import casegen, feedback
from backend.patient import instructions, load_cases


def test_cases_valid():
    cases = load_cases()
    assert len(cases) >= 3
    for c in cases.values():
        assert casegen.validate(c) == [], c["id"]


def test_instructions_hide_examiner_info():
    for c in load_cases().values():
        ins = instructions(c)
        assert c["diagnosis"] not in ins
        assert all(f["lay"] in ins for f in c["facts"])


def test_feedback_finalize_scores():
    c = load_cases()["gerd_brandl"]
    g = feedback.finalize(c, {"facts": [{"id": "smoking", "elicited": True}], "skills": {"empathy": 9}})
    assert g["skills"]["empathy"] == 5
    assert 0 < g["critical_coverage"] < 100
    assert len(g["facts"]) == len(c["facts"])
